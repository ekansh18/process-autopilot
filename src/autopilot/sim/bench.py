"""Where rules are tested and put in force. Every test is kept, so they can be compared later."""

import json
import threading
from collections.abc import Sequence
from functools import cached_property
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, TypeAdapter

from autopilot.sim.control import Approval, ApprovalMissing
from autopilot.sim.policy import Policy, PolicyChange
from autopilot.sim.repair import MAX_RULES, Company, Rules, check_rules, rules_id

MAX_TESTS = 30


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
    """The tests on one simulated company, and the rules in force. A person and the repair agent
    share it. With a path, it is kept in that file."""

    def __init__(self, company: Company, path: Path | None = None):
        self.company = company
        self._path = path
        self._lock = threading.Lock()
        self.tests: list[Test] = []
        self.applied: str | None = None
        self._load()

    def _load(self) -> None:
        if self._path is None:
            return
        try:
            saved = json.loads(self._path.read_text())
            tests = TESTS.validate_python(saved["tests"])
            self.tests = [t for t in tests if t.id == rules_id(t.rules)]
            if saved["applied"] in {t.id for t in self.tests}:
                self.applied = saved["applied"]
        except (OSError, ValueError, KeyError, TypeError):
            pass  # nothing saved yet, or it can't be read: start again

    def _save(self) -> None:
        if self._path is None:
            return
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

    def test(self, rules: Sequence[PolicyChange], by: Literal["you", "agent"] = "you") -> Test:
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

    def apply(self, name: str, approval: Approval) -> None:
        """Puts a tested set in force, if the approval is for exactly that set."""
        test = next((t for t in self.tests if t.id == name), None)
        if test is None:
            raise ApprovalMissing("These rules have not been tested.")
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
