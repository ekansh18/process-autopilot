"""Testing rules on a purchasing example. Every test is kept, so they can be compared later."""

import json
import threading
from functools import cached_property
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from autopilot.api.workspaces import NotFound, Workspaces
from autopilot.imports.errors import CannotRead
from autopilot.sim.control import Approval
from autopilot.sim.policy import Policy, PolicyChange
from autopilot.sim.repair import MAX_RULES, Company, Rules, check_rules, rules_id
from autopilot.sim.scenarios import DEV_SCENARIOS

MAX_TESTS = 30

router = APIRouter(prefix="/api/logs/{log_id}/rules")


class Test(BaseModel):
    """One set of rules and what it did in the simulator."""

    __test__ = False  # not a test for pytest
    model_config = ConfigDict(extra="forbid")

    id: str
    rules: Rules
    by: Literal["you", "agent"] = "you"
    effects: dict


TESTS = TypeAdapter(list[Test])


class Bench:
    """The tests on one example, and the rules in force. Kept in one file per example."""

    def __init__(self, log_id: str, folder: Path):
        self.company = Company(DEV_SCENARIOS[log_id])
        self._path = folder / f"{log_id}.json"
        self._lock = threading.Lock()
        self.tests: list[Test] = []
        self.applied: str | None = None
        self._load()

    def _load(self) -> None:
        try:
            saved = json.loads(self._path.read_text())
            tests = TESTS.validate_python(saved["tests"])
            self.tests = [t for t in tests if t.id == rules_id(t.rules)]
            if saved["applied"] in {t.id for t in self.tests}:
                self.applied = saved["applied"]
        except (OSError, ValueError, KeyError, TypeError):
            pass  # nothing saved yet, or it can't be read: start again

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        saved = {"tests": TESTS.dump_python(self.tests, mode="json"), "applied": self.applied}
        part = self._path.with_suffix(".part")
        part.write_text(json.dumps(saved))
        part.replace(self._path)  # never leaves half a file

    @cached_property
    def known(self) -> dict[str, list[str]]:
        return self.company.known()

    def state(self) -> dict:
        applied = next((t for t in self.tests if t.id == self.applied), None)
        return {
            "choices": {
                "groups": self.known,
                "approvers": Policy().model_dump(mode="json")["approvers"],
                "most_rules": MAX_RULES,
            },
            "tests": TESTS.dump_python(self.tests, mode="json", exclude_none=True),
            "applied": self.applied,
            "next_period": self.company.test(applied.rules, period=1) if applied else None,
        }

    def test(self, rules: list[PolicyChange], by: Literal["you", "agent"] = "you") -> Test:
        checked = check_rules(rules, self.known)
        name = rules_id(checked)
        done = next((t for t in self.tests if t.id == name), None)
        if done:
            return done  # the same rules always give the same result
        effects = self.company.test(checked)
        with self._lock:
            if len(self.tests) >= MAX_TESTS:
                raise ValueError(f"There are already {MAX_TESTS} tests. Start again to clear them.")
            new = Test(id=name, rules=checked, by=by, effects=effects)
            self.tests = [*self.tests, new]
            self._save()
        return new

    def apply(self, name: str) -> None:
        test = next((t for t in self.tests if t.id == name), None)
        if test is None:
            raise NotFound("These rules have not been tested.")
        approval = Approval(change_id=name, approved=True)
        self.company.apply(test.rules, approval, {t.id for t in self.tests})
        with self._lock:
            self.applied = name
            self._save()

    def undo(self) -> None:
        with self._lock:
            self.applied = None
            self._save()

    def restart(self) -> None:
        with self._lock:
            self.tests, self.applied = [], None
            self._save()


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
                self._open[log_id] = Bench(log_id, self._folder)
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
    bench.apply(chosen.id)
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

