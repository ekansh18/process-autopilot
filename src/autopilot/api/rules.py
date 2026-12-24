"""Testing rules on a purchasing example."""

import asyncio
import threading
from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from autopilot.agents.llm import ModelUnavailable
from autopilot.agents.repair import NOT_UNDERSTOOD, WORDS_LIMIT, read_words
from autopilot.api.workspaces import NotFound, Workspaces
from autopilot.domain import ProblemKind, Scope
from autopilot.imports.errors import CannotRead
from autopilot.sim.bench import Bench
from autopilot.sim.control import Approval
from autopilot.sim.limits import Task
from autopilot.sim.policy import PolicyChange
from autopilot.sim.repair import MAX_RULES, Company, rules_id
from autopilot.sim.scenarios import DEV_SCENARIOS
from autopilot.sim.search import search

router = APIRouter(prefix="/api/logs/{log_id}/rules")


class Benches:
    def __init__(self, folder: Path, workspaces: Workspaces):
        self._folder, self._workspaces = folder, workspaces
        self._open: dict[str, Bench] = {}
        self._lock = threading.Lock()

    def get(self, log_id: str) -> Bench:
        if log_id not in DEV_SCENARIOS:
            self._workspaces.get(log_id)  # explains if there is no such log at all
            raise NotFound("A file has no system behind it that a rule could be tested on.")
        with self._lock:
            if log_id not in self._open:
                self._open[log_id] = Bench(
                    Company(DEV_SCENARIOS[log_id]), self._folder / f"{log_id}.json"
                )
            return self._open[log_id]


class NewTest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rules: list[PolicyChange] = Field(min_length=1, max_length=MAX_RULES)


class Chosen(BaseModel):
    """The person confirms exactly this set."""

    model_config = ConfigDict(extra="forbid")
    id: str


class NewRepair(BaseModel):
    """The problem and group to repair, and the person's limits in their own words."""

    model_config = ConfigDict(extra="forbid")
    problem: ProblemKind
    group: Scope
    limits: str = Field("", max_length=WORDS_LIMIT)


# Plain functions, so that a simulation runs in its own thread and doesn't hold up others.


def _bench(request: Request, log_id: str) -> Bench:
    return request.app.state.benches.get(log_id)


@router.get("")
def state(request: Request, log_id: str) -> dict:
    return _bench(request, log_id).state()


@router.post("/tests", status_code=201)
def new_test(request: Request, log_id: str, new: NewTest) -> dict:
    bench = _bench(request, log_id)
    try:
        test = bench.test(new.rules)
    except (ValueError, ValidationError) as error:
        raise CannotRead(str(error)) from error
    return {"id": test.id} | bench.state()


@router.post("/apply")
def apply(request: Request, log_id: str, chosen: Chosen) -> dict:
    bench = _bench(request, log_id)
    if chosen.id not in {t.id for t in bench.tests}:
        raise NotFound("These rules have not been tested.")
    bench.apply(chosen.id, Approval(change_id=chosen.id, approved=True))
    return bench.state()


@router.post("/undo")
def undo(request: Request, log_id: str) -> dict:
    bench = _bench(request, log_id)
    bench.undo()
    return bench.state()


@router.post("/restart")
def restart(request: Request, log_id: str) -> dict:
    bench = _bench(request, log_id)
    bench.restart()
    return bench.state()



async def _open(request: Request, log_id: str, new: NewRepair) -> tuple[Bench, Task]:
    bench = await asyncio.to_thread(_bench, request, log_id)
    known = await asyncio.to_thread(lambda: bench.known)
    if not new.group.as_dict():
        raise CannotRead("Choose a group first, in \"Find the cause\".")
    if any(value not in known[name] for name, value in new.group.as_dict().items()):
        raise CannotRead("There is no such group in this log.")
    return bench, Task(problem=new.problem, group=new.group)


@router.post("/repair", status_code=201)
async def repair(request: Request, log_id: str, new: NewRepair) -> dict:
    """Asks the repair agent. It runs like any other run: follow its events, then decide."""
    _, task = await _open(request, log_id, new)
    try:
        return request.app.state.runs.repair(log_id, task, new.limits).summary()
    except ValidationError as error:  # settings that are not allowed; no values in there
        raise ModelUnavailable("The settings in .env are not valid.") from error


@router.post("/search")
async def plain_search(request: Request, log_id: str, new: NewRepair) -> dict:
    """Code searches for rules. A model is asked only to read limits, if there are any."""
    bench, task = await _open(request, log_id, new)
    understood: list[dict] = []
    if new.limits.strip():
        try:
            model = request.app.state.connect()
        except ValidationError as error:
            raise ModelUnavailable("The settings in .env are not valid.") from error
        understood, _ = await read_words(model, new.limits.strip(), bench.known)
        if understood is None:
            raise CannotRead(NOT_UNDERSTOOD)
        limits = tuple(u["limit"] for u in understood if u["limit"])
        task = Task(problem=task.problem, group=task.group, limits=limits)
    try:
        found, tests = await asyncio.to_thread(
            search, bench.company, task, on_test=lambda rules: bench.test(rules, by="search")
        )
    except ValueError as error:  # too many tests already
        raise CannotRead(str(error)) from error
    answer = {"understood": understood, "found": found and rules_id(found), "tested": tests}
    return answer | await asyncio.to_thread(bench.state)
