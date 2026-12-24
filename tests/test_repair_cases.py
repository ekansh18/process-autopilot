"""Limits a person sets, plain search, and that the practice cases are fair."""

import pytest
from pydantic import ValidationError
from repair_checks import assert_fair

from autopilot.domain import Scope
from autopilot.evals.repair_cases import PRACTICE
from autopilot.sim.limits import (
    ApproverUnavailable,
    LeaveAlone,
    MostAddedDays,
    MostInvoicesHeld,
    Task,
    judge,
)
from autopilot.sim.policy import (
    EnableDuplicateCheck,
    Policy,
    ReassignApprovers,
    RequireGoodsReceipt,
)
from autopilot.sim.repair import Company
from autopilot.sim.scenarios import DEV_SCENARIOS
from autopilot.sim.search import obvious, search


@pytest.fixture(scope="module")
def company():
    return Company(DEV_SCENARIOS["s01"])


def paid_early(*limits):
    group = Scope(supplier="Nordwind Metall", priority="rush")
    return Task(problem="paid_before_receipt", group=group, limits=limits)


def receipt(**scope):
    return (RequireGoodsReceipt(scope=Scope(**scope)),)


@pytest.mark.parametrize("case", PRACTICE.values(), ids=PRACTICE)
def test_practice_case_has_a_right_answer(case):
    assert_fair(case)


def test_a_fitting_rule_is_good_and_one_for_everything_costs_too_much(company):
    fitting = judge(company, paid_early(), receipt(supplier="Nordwind Metall", priority="rush"))
    assert fitting["good"] and fitting["problem_in_group"]["after"] == 0
    everything = judge(company, paid_early(), receipt())
    assert everything["problem_in_group"]["after"] == 0
    assert not everything["goals"]["payments_not_much_later"] and not everything["good"]
    useless = judge(company, paid_early(), receipt(supplier="Orchard Tools"))
    assert not useless["goals"]["removes_enough"]


def test_a_group_is_left_alone_only_if_no_rule_reaches_it(company):
    limit = LeaveAlone(group=Scope(priority="rush", channel="portal"))
    kept = lambda rules: judge(company, paid_early(limit), rules)["limits"][0]["kept"]  # noqa: E731
    assert not kept(receipt(supplier="Nordwind Metall", priority="rush"))
    assert kept(receipt(supplier="Nordwind Metall", priority="standard"))
    assert kept(receipt(supplier="Nordwind Metall", channel="edi"))
    assert not kept((*receipt(channel="edi"), *receipt(priority="rush")))
    approvers = ReassignApprovers(amount_band="high", approvers=("Approver C",))
    assert not kept((approvers,))


def test_other_limits_are_measured(company):
    rules = receipt(supplier="Nordwind Metall", priority="rush")
    limits = (
        MostAddedDays(days=0, group=Scope(priority="rush")),
        MostAddedDays(days=1),
        ApproverUnavailable(approver="Approver D"),
        MostInvoicesHeld(invoices=0),
    )
    result = judge(company, paid_early(*limits), rules)
    assert [li["kept"] for li in result["limits"]] == [False, True, True, True]
    assert result["limits"][0]["found"] > 1 and not result["good"]
    named = (ReassignApprovers(amount_band="low", approvers=("Approver D",)),)
    held = (EnableDuplicateCheck(scope=Scope()),)
    result = judge(company, paid_early(*limits), named + held)
    assert [li["kept"] for li in result["limits"][2:]] == [False, False]


def test_a_limit_about_nobody_is_refused():
    with pytest.raises(ValidationError):
        LeaveAlone(group=Scope())
    with pytest.raises(ValidationError):
        ApproverUnavailable(approver="Approver X")


def test_plain_search_respects_limits_and_the_number_of_tests():
    case = PRACTICE["p08"]
    company = Company(case.scenario)
    rules, tests = search(company, case.task)
    assert tests <= 8 and judge(company, case.task, rules)["good"]
    assert search(company, case.task, most_tests=0) == (None, 0)
    assert obvious(case.task) != rules


@pytest.mark.parametrize("group", [{"approver": "Approver B"}, {"supplier": "Orchard Tools"}])
def test_plain_search_never_names_the_approvers_of_today(group):
    company = Company(PRACTICE["p01"].scenario)
    tried = []
    search(company, Task(problem="late_payment", group=Scope(**group)), 6, on_test=tried.append)
    today = {b: tuple(a) for b, a in Policy().approvers.items()}
    assert len(tried) == 6 == len(set(tried))
    assert not any(r.approvers == today[r.amount_band] for rules in tried for r in rules)
