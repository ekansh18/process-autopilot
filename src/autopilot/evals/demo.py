"""Exports the published results and their recorded runs as files the dashboard can replay without
a server. The approval is left to the visitor; what happens after it is computed here."""

import json
from pathlib import Path

from autopilot.agents.graph import CHANGE
from autopilot.evals.catalog import explain
from autopilot.evals.runner import load
from autopilot.settings import ROOT
from autopilot.sim.control import Approval, ErpControl, change_id
from autopilot.sim.policy import Policy
from autopilot.sim.scenarios import HELD_BACK_SCENARIOS

RESULTS = ROOT / "docs" / "results" / "held-back"
TARGET = ROOT / "frontend" / "public" / "demo"
KEEP = ("correct", "right_problem", "false_alarm", "fix_works", "fix_removed", "seconds", "requests")


def export(recorded: Path, results: Path = RESULTS, target: Path = TARGET) -> int:
    """`recorded` is the folder with the steps of every run. Returns the number of replays."""
    (target / "runs").mkdir(parents=True, exist_ok=True)
    systems = {path.stem.split("--")[0]: load(path) for path in sorted(results.glob("*.jsonl"))}
    scenarios = []
    for scenario in HELD_BACK_SCENARIOS.values():
        rows = {s: next(r for r in rows if r["scenario"] == scenario.id) for s, rows in systems.items()}
        shown = {s: {k: r[k] for k in KEEP} for s, r in rows.items()}
        scenarios.append(explain(scenario) | {"systems": shown})
        replay = {
            "id": scenario.id,
            "model": rows["agents"]["model"],
            "truth": explain(scenario),
            "correct": rows["agents"]["correct"],
            "events": load(recorded / f"{scenario.id}.jsonl"),
        }
        if change := rows["agents"]["change"]:
            replay["after_approval"] = _after_approval(ErpControl(scenario), change)
        _write(target / "runs" / f"{scenario.id}.json", replay)
    _write(target / "results.json", {"model": systems["agents"][0]["model"], "scenarios": scenarios})
    return len(scenarios)


def _after_approval(erp: ErpControl, raw: dict) -> dict:
    """The ERP itself applies the change, and the next period is simulated with it."""
    change = CHANGE.validate_python(raw)
    policy = erp.apply(Policy(), change, Approval(change_id=change_id(change), approved=True))
    return {"this_period": erp.measure(Policy()), "next_period": erp.measure(policy, period=1)}


def _write(path: Path, content: dict) -> None:
    path.write_text(json.dumps(content, separators=(",", ":")) + "\n")
