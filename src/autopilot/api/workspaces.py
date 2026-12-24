"""Every log the page can open: uploads, the practice logs, and an example of another process."""

import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Literal

import pandas as pd

from autopilot.domain import Vocabulary
from autopilot.imports.build import MAX_DIMENSIONS, Imported, import_log
from autopilot.imports.checks import Check, affected
from autopilot.mining import analysis
from autopilot.mining.logs import FlatLog, Log, OrderLog
from autopilot.settings import ROOT
from autopilot.sim.control import ErpControl
from autopilot.sim.policy import Policy
from autopilot.sim.scenarios import DEV_SCENARIOS

MAX_UPLOADS = 10
MAX_CHECKS = 6
PAGE = 50
CLAIMS = ROOT / "examples" / "claims.csv"
CLAIMS_MODEL = ROOT / "examples" / "claims.bpmn"

Kind = Literal["upload", "purchasing", "claims"]


class NotFound(LookupError):
    pass


@dataclass
class Workspace:
    """One log and what a person has set up on it."""

    id: str
    name: str
    kind: Kind
    imported: Imported
    checks: dict[str, Check] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def __post_init__(self):
        self.log: Log = self.imported.log

    def describe(self) -> dict:
        log = self.log
        found = analysis.list_deviations(log.cases, words=log.words)["problems"]
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "description": log.describe(),
            "problems": [
                p
                | {"meaning": log.words.problems[p["problem"]]}
                | (self._own(p["problem"]) if p["problem"] in self.checks else {})
                for p in found
            ],
            "process_map": log.process_map(),
            "warnings": self.imported.warnings,
            "not_used": self.imported.not_used,
            "object_types": self.imported.object_types,
            "comparable": self.imported.comparable,
            "can_investigate": bool(log.words.dimensions),
            "can_add_checks": isinstance(log, FlatLog),
            "cases_with_note": int(log.cases["note"].notna().sum()),
        }

    def _own(self, problem: str) -> dict:
        return {"title": self.checks[problem].title(), "check": self.checks[problem].model_dump(exclude_none=True)}

    # What counts as a problem

    def preview(self, check: Check) -> dict:
        cases = affected(self._flat().events, check)
        return {"title": check.title(), "orders": len(cases), "of": len(self.log.cases)}

    def add_check(self, check: Check) -> str:
        with self._lock:
            log = self._flat()
            if check in self.checks.values():
                raise ValueError("This check is already in the list.")
            if len(self.checks) >= MAX_CHECKS:
                raise ValueError(f"A log can have at most {MAX_CHECKS} checks of your own.")
            hit = affected(log.events, check)
            name = _free_name(check.title(), log.cases.columns)
            cases = log.cases.assign(**{name: log.cases.index.isin(hit)})
            words = replace(
                log.words, problems={**log.words.problems, name: f"{check.title()}."}
            )
            self.log = replace(log, cases=cases, words=words)
            self.checks = {**self.checks, name: check}
            return name

    def remove_check(self, problem: str) -> None:
        with self._lock:
            if problem not in self.checks:
                raise NotFound("There is no such check.")
            log = self._flat()
            left = {k: v for k, v in log.words.problems.items() if k != problem}
            words = replace(log.words, problems=left)
            self.log = replace(log, cases=log.cases.drop(columns=problem), words=words)
            self.checks = {k: v for k, v in self.checks.items() if k != problem}

    def compare_by(self, attributes: list[str]) -> None:
        """Choose which attributes are compared. More would not fit in the agents' questions."""
        with self._lock:
            log = self._flat()
            known = self.imported.comparable
            if unknown := [a for a in attributes if a not in known]:
                raise ValueError(f"Unknown attribute {unknown[0]!r}.")
            if not 1 <= len(set(attributes)) <= MAX_DIMENSIONS:
                raise ValueError(f"Choose between 1 and {MAX_DIMENSIONS} attributes.")
            chosen = tuple(a for a in known if a in attributes)
            self.log = replace(log, words=replace(log.words, dimensions=chosen))

    def _flat(self) -> FlatLog:
        if not isinstance(self.log, FlatLog):
            raise ValueError("The problems and attributes of a purchasing log are fixed.")
        return self.log

    def about(self, problem: str | None) -> Log:
        """The log as the agents get it: about one problem only, if a person chose one."""
        log = self.log
        if problem is None:
            return log
        if problem not in log.words.problems:
            raise ValueError(f"Unknown problem {problem!r}.")
        if not isinstance(log, FlatLog):
            return log  # purchasing agents always check all three problems, as when scored
        one = Vocabulary({problem: log.words.problems[problem]}, log.words.dimensions)
        return replace(log, words=one)

    # Cases

    def cases(self, problem: str | None = None, where: analysis.Where = None) -> pd.DataFrame:
        """The chosen cases, only affected ones if a problem is given, newest first."""
        log = self.log
        chosen = analysis.select(log.cases, where, log.words)
        if problem is not None:
            if problem not in log.words.problems:
                raise ValueError(f"Unknown problem {problem!r}.")
            chosen = chosen[chosen[problem]]
        chosen = chosen.rename(columns={"created_at": "started", "days_to_pay": "days"})
        return chosen.sort_values("started", ascending=False, kind="stable")

    def case_page(self, problem: str | None, where: analysis.Where, page: int) -> dict:
        log, chosen = self.log, self.cases(problem, where)
        rows = chosen.iloc[page * PAGE : (page + 1) * PAGE]
        amounts = "amount" not in log.words.dimensions and "amount" in rows
        return {
            "total": len(chosen),
            "page": page,
            "pages": max(1, -(-len(chosen) // PAGE)),
            "rows": [
                {
                    "case": str(case),
                    "started": f"{row['started']:%Y-%m-%d}",
                    "days": None if pd.isna(row["days"]) else round(float(row["days"]), 1),
                    "amount": float(row["amount"]) if amounts else None,
                    "attributes": {
                        d: None if pd.isna(row[d]) else str(row[d]) for d in log.words.dimensions
                    },
                    "note": None if pd.isna(row["note"]) else str(row["note"]),
                    "problems": [p for p in log.words.problems if row[p]],
                }
                for case, row in rows.iterrows()
            ],
        }

    def step_page(self, page: int) -> dict:
        steps = self.log.steps()
        rows = steps.iloc[page * PAGE : (page + 1) * PAGE]
        return {
            "total": len(steps),
            "page": page,
            "pages": max(1, -(-len(steps) // PAGE)),
            "rows": [
                {"case": str(case), "activity": str(step), "time": f"{time:%Y-%m-%d %H:%M}"}
                for case, step, time in rows.itertuples(index=False)
            ],
        }


class Workspaces:
    """Uploads stay in memory only. Practice logs are made when someone opens them."""

    def __init__(self):
        self._open: dict[str, Workspace] = {}
        self._uploads: list[str] = []
        self._lock = threading.Lock()

    def all(self) -> list[dict]:
        listed = [
            {"id": i, "name": self._open[i].name, "kind": "upload",
             "cases": len(self._open[i].log.cases)}
            for i in self._uploads
        ]  # fmt: skip
        listed += [
            {"id": i, "name": f"Purchasing example {n}", "kind": "purchasing", "cases": 1500}
            for n, i in enumerate(DEV_SCENARIOS, start=1)
        ]
        return [*listed, {"id": "claims", "name": "Insurance claims", "kind": "claims", "cases": 1200}]

    def get(self, log_id: str) -> Workspace:
        if log_id in self._open:
            return self._open[log_id]
        make = self._maker(log_id)
        with self._lock:  # so that two requests don't build the same one
            if log_id not in self._open:
                self._open[log_id] = make()
            return self._open[log_id]

    def _maker(self, log_id: str) -> Callable[[], Workspace]:
        if log_id == "claims":
            return _claims
        if log_id in DEV_SCENARIOS:
            return lambda: _purchasing(log_id)
        raise NotFound("This log is not loaded.")

    def add(self, name: str, imported: Imported) -> Workspace:
        with self._lock:
            while len(self._uploads) >= MAX_UPLOADS:
                del self._open[self._uploads.pop(0)]
            new = Workspace(f"u{secrets.token_hex(4)}", name, "upload", imported)
            self._open[new.id] = new
            self._uploads.append(new.id)
            return new

    def remove(self, log_id: str) -> None:
        """Forget an upload. For an example, forget only what was set up on it."""
        if log_id not in self._open:
            self._maker(log_id)
            return
        with self._lock:
            del self._open[log_id]
            if log_id in self._uploads:
                self._uploads.remove(log_id)


def _claims() -> Workspace:
    columns = {"case": "claim", "activity": "step", "time": "finished"}
    imported = import_log(CLAIMS, CLAIMS.name, columns=columns, model=CLAIMS_MODEL)
    return Workspace("claims", "Insurance claims", "claims", imported)


def _purchasing(log_id: str) -> Workspace:
    log = OrderLog(ErpControl(DEV_SCENARIOS[log_id]).observe(Policy()))
    number = list(DEV_SCENARIOS).index(log_id) + 1
    imported = Imported(log, (), {}, log.words.dimensions)
    return Workspace(log_id, f"Purchasing example {number}", "purchasing", imported)


def _free_name(title: str, taken) -> str:
    """Agents name problems in structured answers, so they must be simple, unique words."""
    words = "".join(c if c.isascii() and c.isalnum() else " " for c in title.lower()).split()
    base = "check_" + ("_".join(words)[:60].strip("_") or "own")
    name, number = base, 2
    while name in taken:
        name, number = f"{base}_{number}", number + 1
    return name
