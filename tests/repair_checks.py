"""Shared by the tests of the practice and the held-back repair cases."""

from autopilot.evals.repair_cases import RepairCase
from autopilot.sim.limits import judge
from autopilot.sim.repair import Company, check_rules
from autopilot.sim.search import search


def assert_fair(case: RepairCase) -> None:
    """One known set is good enough in both periods, or a long search finds none."""
    company = Company(case.scenario)
    if case.answer:
        rules = check_rules(case.answer, company.known())
        for period in (0, 1):
            result = judge(company, case.task, rules, period)
            assert result["good"], (case.id, period, result)
    else:
        assert search(company, case.task, most_tests=25)[0] is None
    assert bool(case.words) == bool(case.limits)
