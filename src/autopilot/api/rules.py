"""Testing rules on a purchasing example."""

import threading
from pathlib import Path

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from autopilot.api.workspaces import NotFound, Workspaces
from autopilot.imports.errors import CannotRead
from autopilot.sim.bench import Bench
from autopilot.sim.control import Approval
from autopilot.sim.policy import PolicyChange
from autopilot.sim.repair import MAX_RULES, Company
from autopilot.sim.scenarios import DEV_SCENARIOS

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

