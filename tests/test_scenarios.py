"""The planted cause must be the only right answer, or the evaluation would be unfair."""

import pytest

from autopilot.domain import PROBLEM_KINDS, Scope
from autopilot.mining.cases import build_cases
from autopilot.sim.erp import simulate
from autopilot.sim.scenarios import DEV_SCENARIOS, HELD_BACK_SCENARIOS

ALL = [*DEV_SCENARIOS.values(), *HELD_BACK_SCENARIOS.values()]
FAULTY = [s for s in ALL if s.fault]


def test_twelve_held_back_scenarios_share_nothing_with_development():
    assert len(HELD_BACK_SCENARIOS) == 12
    kinds = [s.fault.kind if s.fault else None for s in HELD_BACK_SCENARIOS.values()]
    assert all(kinds.count(kind) == 3 for kind in (*PROBLEM_KINDS, None))
    assert len({s.seed for s in ALL}) == len(ALL)
    causes = [(s.fault.kind, s.fault.cause) for s in FAULTY]
    assert len(set(causes)) == len(causes)


@pytest.mark.parametrize("scenario", FAULTY, ids=lambda s: s.id)
def test_every_part_of_the_cause_is_needed(scenario):
    cases = build_cases(
        simulate(scenario.seed, fault=scenario.fault, background=scenario.background)
    )
    rows = cases.to_dict("records")
    cause = scenario.fault.cause.as_dict()
    exact = sum(scenario.fault.cause.matches(r) for r in rows)
    assert exact >= 50
    for dimension in cause:
        looser = Scope(**{k: v for k, v in cause.items() if k != dimension})
        # Orders that fit the looser cause but not the true one. They stay healthy, which is
        # the evidence that this dimension matters, so there must be enough of them.
        contrast = sum(looser.matches(r) for r in rows) - exact
        assert contrast >= 50, f"{dimension} is redundant"
