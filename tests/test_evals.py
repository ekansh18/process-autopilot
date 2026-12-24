import asyncio
import json

import pytest
from langchain_core.messages import AIMessage

from autopilot.agents.llm import ModelUnavailable, QuotaReached
from autopilot.agents.rules import RulesModel
from autopilot.evals import demo
from autopilot.evals.catalog import catalog
from autopilot.evals.runner import SYSTEMS, load, run_all
from autopilot.evals.scoring import score
from autopilot.evals.table import table
from autopilot.settings import ROOT
from autopilot.sim.control import ErpControl
from autopilot.sim.scenarios import DEV_SCENARIOS, HELD_BACK_SCENARIOS

S01, CLEAN = DEV_SCENARIOS["s01"], DEV_SCENARIOS["s04"]
CAUSE = {"supplier": "Nordwind Metall", "priority": "rush"}


def finding(cause=CAUSE, problem="paid_before_receipt"):
    return {"conclusion": "root_cause", "problem": problem, "cause": cause}


def receipt(scope):
    return {"type": "require_goods_receipt", "scope": scope}


NO_CAUSE = {"conclusion": "no_single_cause", "cause": {}}


def test_exact_cause_and_matching_fix():
    result = score(S01, finding(), receipt(CAUSE))
    assert result == {
        "correct": True, "right_problem": True, "false_alarm": None,
        "fix_works": True, "fix_removed": result["fix_removed"],
    }  # fmt: skip
    assert result["fix_removed"] >= 0.8


@pytest.mark.parametrize(
    "found, right_problem",
    [
        (finding({"supplier": "Nordwind Metall"}), True),
        (finding({**CAUSE, "channel": "email"}), True),
        (finding(problem="late_payment"), False),
        (NO_CAUSE, False),
        (None, False),
    ],
)
def test_anything_but_the_exact_answer_is_wrong(found, right_problem):
    result = score(S01, found, None)
    assert result["correct"] is False
    assert result["right_problem"] is right_problem
    assert result["fix_works"] is False


def test_clean_scenarios():
    assert score(CLEAN, NO_CAUSE, None) == {
        "correct": True, "right_problem": None, "false_alarm": False,
        "fix_works": None, "fix_removed": None,
    }  # fmt: skip
    alarm = score(CLEAN, finding(), receipt(CAUSE))
    assert (alarm["correct"], alarm["false_alarm"]) == (False, True)
    assert score(CLEAN, None, None)["correct"] is False


def test_allowed_patterns():
    s09, s10 = DEV_SCENARIOS["s09"], DEV_SCENARIOS["s10"]
    group = {"problem": s09.allowed.kind, "cause": s09.allowed.cause.as_dict()}
    assert score(s09, {"conclusion": "allowed", **group}, None) == {
        "correct": True, "right_problem": True, "false_alarm": False,
        "fix_works": None, "fix_removed": None,
    }  # fmt: skip
    blamed = score(s09, {"conclusion": "root_cause", **group}, None)
    assert (blamed["correct"], blamed["false_alarm"]) == (False, True)
    assert not score(s09, NO_CAUSE, None)["correct"]

    group = {"problem": s10.allowed.kind, "cause": s10.allowed.cause.as_dict()}
    real = {"problem": s10.fault.kind, "cause": s10.fault.cause.as_dict()}
    assert score(s10, {"conclusion": "root_cause", **real}, None)["correct"]
    assert score(s10, {"conclusion": "root_cause", **real}, None)["false_alarm"] is False
    assert not score(s10, {"conclusion": "allowed", **group}, None)["correct"]
    assert score(s10, {"conclusion": "root_cause", **group}, None)["false_alarm"] is True


def test_fixes_that_miss_the_cause_do_not_work():
    assert not score(S01, finding(), receipt({"supplier": "Orchard Tools"}))["fix_works"]
    wrong_kind = {"type": "enable_duplicate_check", "scope": CAUSE}
    assert not score(S01, finding(), wrong_kind)["fix_works"]


def test_a_fix_that_slows_everyone_down_does_not_count(monkeypatch):
    monkeypatch.setattr("autopilot.evals.scoring.MAX_EXTRA_DAYS", 0.0)
    result = score(S01, finding(), receipt(CAUSE))
    assert result["fix_removed"] >= 0.8 and not result["fix_works"]


class Limited(RulesModel):
    """Works for a while, then runs into a limit."""

    def __init__(self, allowed, error=None):
        super().__init__()
        self.left, self.error = allowed, error or QuotaReached("limit")

    async def ask(self, *args, **kwargs):
        if self.left == 0:
            raise self.error
        self.left -= 1
        return await super().ask(*args, **kwargs)


def go(scenarios, model, path, system="agents"):
    return asyncio.run(run_all(scenarios, system, model, path, at_once=1))


@pytest.mark.parametrize("error", [QuotaReached("limit"), ModelUnavailable("down")])
def test_stops_cleanly_at_a_limit_and_continues_later(tmp_path, error):
    path = tmp_path / "r.jsonl"
    two = [S01, CLEAN]
    stopped = go(two, Limited(8, error), path)  # s01 needs 6 requests, s04 needs 4
    assert "limit" in stopped or "down" in stopped
    assert [r["scenario"] for r in load(path)] == ["s01"]
    before = path.read_text()
    steps = tmp_path / "steps" / "r"
    assert go(two, RulesModel(), path) is None
    assert [r["scenario"] for r in load(path)] == ["s01", "s04"]
    assert path.read_text().startswith(before)  # finished work is never redone
    for scenario in ("s01", "s04"):  # s04 was interrupted, but its steps start fresh
        numbers = [json.loads(x)["seq"] for x in (steps / f"{scenario}.jsonl").open()]
        assert numbers == list(range(1, len(numbers) + 1))


def test_a_result_records_what_the_table_needs(tmp_path):
    path = tmp_path / "r.jsonl"
    go([S01], RulesModel(), path)
    (row,) = load(path)
    assert row["correct"] and row["fix_works"]
    assert row["model"] == "rules (no AI)"
    assert row["requests"] == 6 and row["seconds"] >= 0
    assert row["outcome"] == "proposed" and row["rejected_claims"] == 0


class OneShot:
    name = "one-shot"

    def __init__(self, args):
        self.args, self.asked = args, []

    async def ask(self, messages, tools, must_use=None):
        self.asked.append((messages, tools, must_use))
        call = {"name": "submit_finding", "args": self.args, "id": "1"}
        return AIMessage("", tool_calls=[call])


def test_single_prompt_baseline_gets_no_tools_and_one_correction(tmp_path):
    full = finding() | {
        "summary": "x", "claims": [{"statement": "x", "evidence_ids": ["E1"]}],
    }  # fmt: skip
    model = OneShot(full)
    go([S01], model, tmp_path / "a.jsonl", system="single-prompt")
    (row,) = load(tmp_path / "a.jsonl")
    assert row["correct"] and row["requests"] == 1 and row["fix_works"] is None
    ((messages, tools, must_use),) = model.asked
    assert [t["function"]["name"] for t in tools] == ["submit_finding"] and must_use
    text = messages[-1].content
    for expected in ("Nordwind Metall", "late_payment", "duplicate_payment", "approver"):
        assert expected in text

    go([S01], OneShot({"nonsense": 1}), tmp_path / "b.jsonl", system="single-prompt")
    (row,) = load(tmp_path / "b.jsonl")
    assert row["correct"] is False and row["outcome"] == "inconclusive"
    assert row["requests"] == 2


def test_table_counts_and_shows_unfinished_runs():
    def row(scenario, correct, clean=False, **extra):
        return {
            "scenario": scenario, "correct": correct, "false_alarm": not correct if clean else None,
            "right_problem": None if clean else correct, "fix_works": None if clean else correct,
            "requests": 5, "seconds": 2.0, "rejected_claims": 0, **extra,
        }  # fmt: skip

    text = table({"agents": [row("a", True), row("b", False), row("c", True, clean=True)]}, 4)
    assert "| agents | 2 of 3 | 1 of 2 | 1 of 2 | 0 of 1 | 5.0 |" in text
    assert "3 of 4 scenarios finished" in text


def test_systems():
    assert set(SYSTEMS) == {"agents", "single-prompt", "rules"}
    assert json.dumps(sorted(SYSTEMS))


def test_the_scenario_catalogue_is_up_to_date():
    assert (ROOT / "docs" / "scenarios.md").read_text() == catalog()


def test_the_dashboard_shows_the_published_results():
    shown = json.loads((demo.TARGET / "results.json").read_text())["scenarios"]
    assert [s["id"] for s in shown] == list(HELD_BACK_SCENARIOS)
    for path in demo.RESULTS.glob("*.jsonl"):
        system = path.stem.split("--")[0]
        for row in load(path):
            scenario = next(s for s in shown if s["id"] == row["scenario"])
            assert scenario["systems"][system] == {k: row[k] for k in demo.KEEP}


def test_a_recording_shows_what_the_erp_really_does_after_approval():
    replay = json.loads((demo.TARGET / "runs" / "h01.json").read_text())
    change = replay["events"][-1]["payload"]["change"]
    expected = demo._after_approval(ErpControl(HELD_BACK_SCENARIOS["h01"]), change)
    assert replay["after_approval"] == expected
