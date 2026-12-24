"""Every planted problem can be solved by one allowed change (development scenarios)."""

import pytest
from conftest import matching_change

from autopilot.evals.scoring import score
from autopilot.sim.scenarios import DEV_SCENARIOS


@pytest.mark.parametrize("scenario", [s for s in DEV_SCENARIOS.values() if s.fault], ids=lambda s: s.id)
def test_every_problem_can_be_fixed_by_one_change(scenario):
    fault = scenario.fault
    finding = {
        "conclusion": "root_cause", "problem": fault.kind, "cause": fault.cause.as_dict(),
    }  # fmt: skip
    result = score(scenario, finding, matching_change(fault))
    assert result["correct"] and result["fix_works"]
