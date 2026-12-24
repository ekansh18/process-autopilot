"""The planted cause must be the only right answer, or the evaluation would be unfair."""

import pytest

from autopilot.domain import Scope
from autopilot.mining.cases import build_cases
from autopilot.sim.erp import simulate
from autopilot.sim.scenarios import DEV_SCENARIOS

FAULTY = [s for s in DEV_SCENARIOS.values() if s.fault]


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
