"""Compare an answer with the planted truth."""

from pydantic import TypeAdapter

from autopilot.mining.cases import build_cases
from autopilot.sim.policy import Policy, PolicyChange
from autopilot.sim.scenarios import Scenario

ENOUGH_REMOVED = 0.8  # share of the planted problem's violations a working fix must remove
MAX_EXTRA_DAYS = 1.0  # and it may not slow payment by more than this on average


def score(scenario: Scenario, finding: dict | None, change: dict | None) -> dict:
    """A score is None where it does not apply: no problem to find, nothing to fix, or nothing
    harmless that could be blamed."""
    fault, allowed = scenario.fault, scenario.allowed
    conclusion = finding["conclusion"] if finding else None
    target = fault or allowed
    if target is None:
        expected = "no_single_cause"
    else:
        expected = "root_cause" if fault else "allowed"
    right_problem = conclusion == expected and (not target or finding["problem"] == target.kind)
    correct = right_problem and (not target or finding["cause"] == target.cause.as_dict())

    false_alarm = None
    if fault is None:
        false_alarm = conclusion == "root_cause"
    elif allowed:
        false_alarm = conclusion == "root_cause" and finding["problem"] == allowed.kind

    result = {
        "correct": correct,
        "right_problem": right_problem if target else None,
        "false_alarm": false_alarm,
        "fix_works": None,
        "fix_removed": None,
    }
    if fault is None:
        return result
    removed, extra_days = _effect(scenario, change) if change else (0.0, 0.0)
    return result | {
        "fix_works": removed >= ENOUGH_REMOVED and extra_days <= MAX_EXTRA_DAYS,
        "fix_removed": round(removed, 3),
    }


def _effect(scenario: Scenario, change: dict) -> tuple[float, float]:
    """Share of violations removed among orders with the true cause, and added days to pay."""
    fixed = Policy().with_change(TypeAdapter(PolicyChange).validate_python(change))
    before, after = (build_cases(scenario.simulate(policy)) for policy in (Policy(), fixed))
    kind = scenario.fault.kind
    affected = [o for o, row in before.iterrows() if scenario.fault.cause.matches(row)]
    had, has = before.loc[affected, kind].sum(), after.loc[affected, kind].sum()
    return float(1 - has / had), float(after["days_to_pay"].mean() - before["days_to_pay"].mean())
