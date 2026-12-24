"""Compare an answer with the planted truth."""

from pydantic import TypeAdapter

from autopilot.mining.cases import build_cases
from autopilot.sim.erp import simulate
from autopilot.sim.policy import Policy, PolicyChange
from autopilot.sim.scenarios import Scenario

ENOUGH_REMOVED = 0.8  # share of the planted problem's violations a working fix must remove
MAX_EXTRA_DAYS = 1.0  # and it may not slow payment by more than this on average


def score(scenario: Scenario, finding: dict | None, change: dict | None) -> dict:
    """`right_problem` and the fix scores are None where there was nothing to find."""
    fault = scenario.fault
    named_cause = bool(finding) and finding["conclusion"] == "root_cause"
    if fault is None:
        return {
            "correct": bool(finding) and not named_cause,
            "right_problem": None,
            "false_alarm": named_cause,
            "fix_works": None,
            "fix_removed": None,
        }
    right_problem = named_cause and finding["problem"] == fault.kind
    removed, extra_days = _effect(scenario, change) if change else (0.0, 0.0)
    return {
        "correct": right_problem and finding["cause"] == fault.cause.as_dict(),
        "right_problem": right_problem,
        "false_alarm": False,
        "fix_works": removed >= ENOUGH_REMOVED and extra_days <= MAX_EXTRA_DAYS,
        "fix_removed": round(removed, 3),
    }


def _effect(scenario: Scenario, change: dict) -> tuple[float, float]:
    """Share of violations removed among orders with the true cause, and added days to pay."""
    fixed = Policy().with_change(TypeAdapter(PolicyChange).validate_python(change))
    before, after = (
        build_cases(
            simulate(scenario.seed, policy, scenario.fault, background=scenario.background)
        )
        for policy in (Policy(), fixed)
    )
    kind = scenario.fault.kind
    affected = [o for o, row in before.iterrows() if scenario.fault.cause.matches(row)]
    had, has = before.loc[affected, kind].sum(), after.loc[affected, kind].sum()
    return float(1 - has / had), float(after["days_to_pay"].mean() - before["days_to_pay"].mean())
