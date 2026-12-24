"""Questions a person can ask about a log. The answers come from the same code the agents use."""

import tempfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from starlette.background import BackgroundTask

from autopilot.api import report
from autopilot.api.workspaces import CLAIMS, Workspace
from autopilot.imports.checks import Check
from autopilot.mining import analysis
from autopilot.mining.logs import OrderLog
from autopilot.mining.standout import group_facts, stands_out

router = APIRouter(prefix="/api/logs/{log_id}")

FILTER = TypeAdapter(dict[str, str])


def _filter(where: Annotated[str, Query(max_length=4000)] = "{}") -> dict[str, str]:
    """A group of cases as JSON, for example {"supplier": "X"}."""
    try:
        return FILTER.validate_json(where)
    except ValidationError as error:
        raise HTTPException(422, "The filter is not valid.") from error


Where = Annotated[dict[str, str], Depends(_filter)]
PageNumber = Annotated[int, Query(ge=0, le=1_000_000)]


class Attributes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    compare_by: list[str] = Field(min_length=1, max_length=50)


class NewCheck(BaseModel):
    model_config = ConfigDict(extra="forbid")
    check: Check


# These are plain functions, so each request runs in its own thread and doesn't hold up others.


def _space(request: Request, log_id: str) -> Workspace:
    return request.app.state.workspaces.get(log_id)


@router.get("")
def describe(request: Request, log_id: str) -> dict:
    return _space(request, log_id).describe()


@router.put("/attributes")
def attributes(request: Request, log_id: str, new: Attributes) -> dict:
    space = _space(request, log_id)
    _explained(space.compare_by, new.compare_by)
    return space.describe()


@router.post("/checks/preview")
def preview(request: Request, log_id: str, new: NewCheck) -> dict:
    return _explained(_space(request, log_id).preview, new.check)


@router.post("/checks", status_code=201)
def add_check(request: Request, log_id: str, new: NewCheck) -> dict:
    space = _space(request, log_id)
    return {"problem": _explained(space.add_check, new.check), "log": space.describe()}


@router.delete("/checks/{problem}")
def remove_check(request: Request, log_id: str, problem: str) -> dict:
    space = _space(request, log_id)
    space.remove_check(problem)
    return space.describe()


@router.get("/cases")
def cases(
    request: Request, log_id: str, where: Where, problem: str | None = None,
    page: PageNumber = 0,
) -> dict:  # fmt: skip
    return _explained(_space(request, log_id).case_page, problem, where, page)


@router.get("/cases.csv")
def cases_csv(request: Request, log_id: str, problem: str, where: Where):
    text = _explained(report.csv, _space(request, log_id), problem, where)
    # The mark at the start makes Excel read umlauts correctly.
    return _file("\ufeff" + text, "affected-cases.csv", "text/csv; charset=utf-8")


@router.get("/case")
def one_case(request: Request, log_id: str, case: str) -> dict:
    return _explained(_space(request, log_id).log.timeline, case)


@router.get("/steps")
def steps(request: Request, log_id: str, page: PageNumber = 0) -> dict:
    return _space(request, log_id).step_page(page)


@router.get("/standout")
def standout(request: Request, log_id: str, problem: str) -> dict:
    log = _space(request, log_id).log
    return _explained(stands_out, log.cases, problem, log.words)


@router.get("/compare")
def compare(request: Request, log_id: str, problem: str, by: str, where: Where) -> dict:
    log = _space(request, log_id).log
    return _explained(analysis.compare_groups, log.cases, problem, [by], where, log.words)


@router.get("/group")
def group(request: Request, log_id: str, problem: str, where: Where) -> dict:
    """A group against all other cases, with its notes."""
    log = _space(request, log_id).log
    facts = _explained(group_facts, log.cases, problem, where, log.words)
    return facts | {"notes": analysis.read_notes(log.cases, problem, where, log.words)}


@router.get("/map")
def process_map(request: Request, log_id: str, where: Where) -> dict:
    return _explained(_space(request, log_id).log.process_map, where)


@router.get("/report.md")
def report_file(request: Request, log_id: str, problem: str, where: Where):
    text = _explained(report.markdown, _space(request, log_id), problem, where)
    return _file(text, "report.md", "text/markdown; charset=utf-8")


@router.get("/download")
def download(request: Request, log_id: str):
    """An example as a file, for trying the upload or another tool."""
    space = _space(request, log_id)
    if space.kind == "claims":
        return FileResponse(CLAIMS, filename=CLAIMS.name)
    if space.kind != "purchasing" or not isinstance(space.log, OrderLog):
        raise HTTPException(404, "Only examples can be downloaded.")
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as file:
        path = Path(file.name)
    space.log.save(str(path))
    done = BackgroundTask(path.unlink, missing_ok=True)
    return FileResponse(path, filename=f"purchasing-{log_id}.json", background=done)


def _explained(ask, *args):
    """The analysis explains unknown names in its errors. Show that text instead of a crash."""
    try:
        return ask(*args)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


def _file(text: str, name: str, kind: str) -> PlainTextResponse:
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    return PlainTextResponse(text, media_type=kind, headers=headers)
