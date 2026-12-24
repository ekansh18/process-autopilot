import pandas as pd
import pytest

from autopilot.domain import PROBLEM_KINDS, Vocabulary
from autopilot.mining.cases import build_cases
from autopilot.mining.standout import group_facts, stands_out
from autopilot.domain import PURCHASE_TO_PAY
from autopilot.sim.scenarios import DEV_SCENARIOS

WORDS = Vocabulary({"late": "Too late."}, ("team", "site"))


@pytest.fixture(scope="module", params=DEV_SCENARIOS)
def practice(request):
    scenario = DEV_SCENARIOS[request.param]
    return scenario, build_cases(scenario.simulate())


def test_every_hidden_cause_in_the_practice_logs_is_found_and_nothing_else(practice):
    scenario, cases = practice
    planted = {p.kind: p.cause.as_dict() for p in (scenario.fault, scenario.allowed) if p}
    for problem in PROBLEM_KINDS:
        found = [f["group"] for f in stands_out(cases, problem, PURCHASE_TO_PAY)["found"]]
        assert found == ([planted[problem]] if problem in planted else []), problem


def small(late_in_a, late_elsewhere):
    rows = [{"team": "A" if n < 50 else "B", "site": f"s{n % 2}"} for n in range(500)]
    cases = pd.DataFrame(rows)
    cases["late"] = [n < late_in_a or 50 <= n < 50 + late_elsewhere for n in range(500)]
    return cases


def test_facts_about_a_group():
    facts = group_facts(small(30, 45), "late", {"team": "A"}, WORDS)
    assert (facts["orders"], facts["violations"], facts["others_violations"]) == (50, 30, 45)
    assert (facts["rate"], facts["others_rate"], facts["share_of_violations"]) == (0.6, 0.1, 0.4)
    assert facts["fewer_if_like_others"] == 25 and not facts["could_be_chance"]


@pytest.mark.parametrize(("in_a", "elsewhere"), [(0, 0), (50, 450), (6, 45)])
def test_nothing_stands_out_when_nothing_does(in_a, elsewhere):
    assert stands_out(small(in_a, elsewhere), "late", WORDS)["found"] == []


def test_a_group_that_is_no_worse_than_the_others_is_not_listed():
    """Without team A, team B stands out. Among all cases it doesn't, because A is much worse."""
    rows = [("A", n < 380) for n in range(400)] + [("B", n < 60) for n in range(200)]
    rows += [("C", n < 20) for n in range(400)]
    cases = pd.DataFrame(rows, columns=["team", "late"]).assign(site="s")
    assert [f["group"] for f in stands_out(cases, "late", WORDS)["found"]] == [{"team": "A"}]


def test_unknown_names_are_explained():
    with pytest.raises(ValueError, match="Unknown problem"):
        stands_out(small(1, 1), "early", WORDS)
    with pytest.raises(ValueError, match="Unknown value"):
        group_facts(small(1, 1), "late", {"team": "Z"}, WORDS)
