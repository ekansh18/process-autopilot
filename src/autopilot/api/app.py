"""The HTTP side. All work happens in `runs` and `imports`."""

import asyncio
import tempfile
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Form, Header, Request, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sse_starlette import EventSourceResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from autopilot.agents.graph import COMMENT_LIMIT
from autopilot.agents.llm import ChatModel, Model, ModelUnavailable
from autopilot.api import explore, rules
from autopilot.api.runs import Busy, Runs
from autopilot.api.workspaces import NotFound, Workspaces
from autopilot.evals import catalog
from autopilot.imports.build import import_log
from autopilot.imports.errors import CannotRead, ColumnsNeeded
from autopilot.imports.files import MAX_BYTES
from autopilot.settings import ROOT, Settings
from autopilot.sim.control import ApprovalMissing
from autopilot.sim.scenarios import DEV_SCENARIOS

RUNS = ROOT / "data" / "runs"
FRONTEND = ROOT / "frontend" / "dist"
LOCAL = ["localhost", "127.0.0.1", "testserver"]
MAX_REQUEST = 2 * MAX_BYTES + 1024 * 1024  # a log and a model


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NewRun(_Body):
    source: str
    engine: Literal["ai", "rules"] = "rules"
    problem: str | None = None


class Decision(_Body):
    change_id: str
    approved: bool
    comment: str = Field("", max_length=COMMENT_LIMIT)


def create_app(
    folder: Path = RUNS, connect: Callable[[], Model] = lambda: ChatModel(Settings())
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        folder.mkdir(parents=True, exist_ok=True)
        async with AsyncSqliteSaver.from_conn_string(str(folder / "paused.sqlite")) as saver:
            app.state.connect = connect
            app.state.workspaces = Workspaces()
            app.state.benches = rules.Benches(folder / "rules", app.state.workspaces)
            app.state.runs = Runs(
                folder, saver, connect, app.state.workspaces, app.state.benches
            )
            yield
            await app.state.runs.close()

    app = FastAPI(title="Process Autopilot", lifespan=lifespan)

    # It has no login, because it only serves the person at this computer. These two checks stop
    # other websites open in the same browser from using it.
    @app.middleware("http")
    async def only_from_here(request: Request, call_next):
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).hostname not in LOCAL:
            return _error(403, "Requests from other websites are not allowed.")
        size = request.headers.get("content-length", "0")
        if not size.isdigit() or int(size) > MAX_REQUEST:
            return _error(413, f"Files can be at most {MAX_BYTES // 1024**2} MB.")
        return await call_next(request)

    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL)

    for kind, status in {
        NotFound: 404,
        ApprovalMissing: 409,
        Busy: 429,
        ModelUnavailable: 503,
        CannotRead: 422,
    }.items():
        app.add_exception_handler(kind, _handler(status))

    def runs() -> Runs:
        return app.state.runs

    def workspaces() -> Workspaces:
        return app.state.workspaces

    @app.get("/api/status")
    async def status() -> dict:
        """Is a language model set up? Never contains the key."""
        try:
            found = Settings().status()
        except ValidationError as error:
            reason = "; ".join(e["msg"].removeprefix("Value error, ") for e in error.errors())
            return {"ai": False, "model": None, "service": None, "reason": reason}
        missing = [name for name, value in found.items() if value == "missing"]
        reason = f"Missing in .env: {', '.join(missing)}." if missing else None
        service = None if missing else urlsplit(found["address"]).hostname  # who gets the data
        return {"ai": not missing, "model": found["model"], "service": service, "reason": reason}

    @app.get("/api/scenarios")
    async def scenarios() -> list[dict]:
        return [{"id": s.id, "level": s.level} for s in DEV_SCENARIOS.values()]

    @app.get("/api/scenarios/{scenario_id}/answer")
    async def answer(scenario_id: str) -> dict:
        """What was planted. The page asks for it only after a run has ended."""
        if scenario_id not in DEV_SCENARIOS:
            raise NotFound("There is no such scenario.")
        return catalog.explain(DEV_SCENARIOS[scenario_id])

    @app.get("/api/logs")
    async def logs() -> list[dict]:
        """Uploads first, then the examples. Says nothing about what is hidden in them."""
        return workspaces().all()

    @app.post("/api/logs", status_code=201)
    async def upload(
        file: Annotated[UploadFile, File()],
        model: Annotated[UploadFile | None, File()] = None,
        case: Annotated[str | None, Form()] = None,
        activity: Annotated[str | None, Form()] = None,
        time: Annotated[str | None, Form()] = None,
        object_type: Annotated[str | None, Form()] = None,
    ):
        chosen = {"case": case, "activity": activity, "time": time}
        name = Path((file.filename or "log").replace("\\", "/")).name[:100]
        if model and not (model.filename or "").lower().endswith((".bpmn", ".xml")):
            raise CannotRead("The process model must be a .bpmn file.")
        with tempfile.TemporaryDirectory() as temporary:  # deleted right after reading
            path = Path(temporary) / "log"
            await _save(file, path)
            model_path = None
            if model:
                model_path = Path(temporary) / "model"
                await _save(model, model_path)
            try:
                imported = await asyncio.to_thread(
                    import_log,
                    path,
                    name,
                    columns={k: v for k, v in chosen.items() if v},
                    object_type=object_type or None,
                    model=model_path,
                )
            except ColumnsNeeded as needed:
                return JSONResponse(
                    {"detail": str(needed), "columns": needed.columns, "guess": needed.guess}, 422
                )
        return await asyncio.to_thread(workspaces().add(name, imported).describe)

    @app.delete("/api/logs/{log_id}", status_code=204)
    async def forget(log_id: str) -> None:
        workspaces().remove(log_id)
        if log_id not in DEV_SCENARIOS:
            runs().forget(log_id)

    app.include_router(explore.router)
    app.include_router(rules.router)

    @app.get("/api/runs")
    async def all_runs() -> list[dict]:
        return runs().all()

    @app.post("/api/runs", status_code=201)
    async def start(new: NewRun) -> dict:
        try:
            # Opening an example can take a moment, so do that part in a thread.
            await asyncio.to_thread(_open, workspaces(), new)
            return runs().start(new.source, new.engine, new.problem).summary()
        except ValidationError as error:  # settings that are not allowed; no values in there
            raise ModelUnavailable("The settings in .env are not valid.") from error

    @app.get("/api/runs/{run_id}")
    async def one_run(run_id: str) -> dict:
        run = runs().get(run_id)
        return run.summary() | {"events": [e.model_dump() for e in run.log.events]}

    @app.get("/api/runs/{run_id}/events")
    async def events(run_id: str, last_event_id: Annotated[str | None, Header()] = None):
        """Live events. A browser that reconnects continues where it stopped."""
        runs().get(run_id)  # so that an unknown run is a 404 and not an empty stream
        after = int(last_event_id) if last_event_id and last_event_id.isdecimal() else 0

        async def stream():
            async for event in runs().follow(run_id, after):
                yield {"id": str(event.seq), "data": event.model_dump_json()}
            yield {"event": "over", "data": "{}"}

        return EventSourceResponse(stream(), ping=15)

    @app.post("/api/runs/{run_id}/decision", status_code=202)
    async def decide(run_id: str, answer: Decision) -> dict:
        run = await runs().decide(run_id, answer.change_id, answer.approved, answer.comment)
        return run.summary()

    if FRONTEND.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND, html=True))
    return app


def _open(workspaces: Workspaces, new: NewRun) -> None:
    """Refuse a run that can't work, with the reason."""
    if new.source in DEV_SCENARIOS:
        return
    space = workspaces.get(new.source)
    if not space.log.words.dimensions:
        raise CannotRead("This log has no attribute that cases can be compared by.")
    try:
        space.about(new.problem)
    except ValueError as error:
        raise CannotRead(str(error)) from error


def _handler(status: int):
    async def handle(request: Request, error: Exception) -> JSONResponse:
        return _error(status, str(error))

    return handle


def _error(status: int, text: str) -> JSONResponse:
    return JSONResponse({"detail": text}, status)


async def _save(upload: UploadFile, path: Path) -> None:
    size = 0
    with path.open("wb") as file:
        while part := await upload.read(1024 * 1024):
            size += len(part)
            if size > MAX_BYTES:
                raise CannotRead(f"The file is larger than {MAX_BYTES // 1024**2} MB.")
            file.write(part)
