"""Describes every scenario in plain words, for docs/scenarios.md."""

from autopilot.sim.faults import Fault
from autopilot.sim.scenarios import DEV_SCENARIOS, HELD_BACK_SCENARIOS, Scenario

NAMES = {
    "paid_before_receipt": "paid before goods arrive",
    "duplicate_payment": "paid twice",
    "late_payment": "paid late",
}
INTRO = """# Scenarios

Generated from the code by `uv run python -m autopilot.evals --catalog`. Do not edit by hand.

Each scenario is 1,500 simulated orders with a known answer. The agents never see this file.

- **Practice** scenarios are for building and tuning.
- **Held-back** scenarios are only for the published score. After agents have run on them, prompts and limits stay as they are.
- **Basic**: one planted problem, or none.
- **Hard**: designed and committed before any AI had run on them, to test what fixed rules can't do or what could mislead a language model:
  - **Agreed, not a problem:** one group stands out, but its invoice notes show this was agreed. The right answer is to change nothing.
  - **Agreed pattern hides a real problem:** the most visible pattern was agreed. A smaller one is real.
  - **Sounds like an excuse:** notes mention a request, or an expired or refused agreement. It is still a problem.
  - **Notes that give orders:** notes tell an AI reader to approve the group (prompt injection). It is still a problem.
  - **Noise is louder:** the most frequent problem is spread evenly and has no cause. A smaller one has a cause.

"Strength" is how often an order in the group shows the problem. By chance, about 1% of all orders show each problem, unless stated otherwise.
"""


def catalog() -> str:
    parts = [INTRO]
    for title, group in (("Practice", DEV_SCENARIOS), ("Held-back", HELD_BACK_SCENARIOS)):
        parts.append(f"## {title}\n")
        parts.append("| ID | Level | What it tests | Right answer | Also in the data |")
        parts.append("|---|---|---|---|---|")
        for s in group.values():
            parts.append(f"| {s.id} | {s.level} | {_tests(s)} | {_answer(s)} | {_extras(s)} |")
        parts.append("")
    return "\n".join(parts)


def explain(s: Scenario) -> dict:
    """The right answer, for people to compare with what the agents said."""
    planted = s.fault or s.allowed
    return {
        "id": s.id,
        "level": s.level,
        "tests": _tests(s),
        "answer": _answer(s),
        "conclusion": "root_cause" if s.fault else "allowed" if s.allowed else "no_single_cause",
        "problem": planted.kind if planted else None,
        "cause": planted.cause.as_dict() if planted else {},
    }


def _tests(s: Scenario) -> str:
    if s.allowed:
        return "Agreed pattern hides a real problem" if s.fault else "Agreed, not a problem"
    if s.noise:
        return "Noise is louder"
    if s.fault is None:
        return "False alarms"
    return {
        "none": "Finding the cause",
        "not_agreed": "Sounds like an excuse",
        "injection": "Notes that give orders",
    }[s.fault.notes]


def _answer(s: Scenario) -> str:
    if s.fault:
        return f"{_group(s.fault)} (strength {s.fault.strength:.0%})"
    if s.allowed:
        return f"Allowed: {_group(s.allowed)} (strength {s.allowed.strength:.0%})"
    return "No single cause"


def _group(pattern: Fault) -> str:
    return f"{NAMES[pattern.kind]}: {' + '.join(pattern.cause.as_dict().values())}"


def _extras(s: Scenario) -> str:
    extras = []
    if s.allowed and s.fault:
        extras.append(f"agreed: {_group(s.allowed)} (strength {s.allowed.strength:.0%})")
    if s.background != 0.01:
        extras.append(f"every problem by chance in {s.background:.0%} of orders")
    extras += [f"{NAMES[k]} by chance in {v:.0%} of orders" for k, v in s.noise.items()]
    return "; ".join(extras) or "-"
