import pytest
from pydantic import ValidationError

from autopilot.agents.evidence import check_finding
from autopilot.agents.schemas import Finding

EVIDENCE = {
    "E1": {
        "evidence_id": "E1",
        "tool": "list_deviations",
        "args": {"where": {}},
        "data": {"orders": 1500, "problems": [{"problem": "late_payment", "orders": 80}]},
    },
    "E2": {
        "evidence_id": "E2",
        "tool": "compare_groups",
        "args": {"problem": "late_payment", "dimensions": ["approver", "amount_band"], "where": {}},
        "data": {
            "violations": 80,
            "groups": [
                {"approver": "Approver B", "amount_band": "high", "orders": 112, "violations": 72,
                 "rate": 0.6429, "lift": 12.05, "small_sample": False, "could_be_chance": False},
                {"approver": "Approver D", "amount_band": "high", "orders": 5, "violations": 4,
                 "rate": 0.8, "lift": 15.0, "small_sample": True, "could_be_chance": False},
                {"approver": "Approver C", "amount_band": "mid", "orders": 124, "violations": 6,
                 "rate": 0.0484, "lift": 2.07, "small_sample": False, "could_be_chance": True},
                {"approver": "Approver A", "amount_band": "low", "orders": 90, "violations": 0,
                 "rate": 0.0, "lift": 0.0, "small_sample": False, "could_be_chance": False},
            ],
        },
    },
    "E3": {
        "evidence_id": "E3",
        "tool": "compare_groups",
        "args": {"problem": "late_payment", "dimensions": ["approver"],
                 "where": {"amount_band": "high"}},
        "data": {"groups": [{"approver": "Approver B", "orders": 112, "violations": 72,
                             "rate": 0.6429, "lift": 3.0, "small_sample": False, "could_be_chance": False}]},
    },
}  # fmt: skip
CAUSE = {"approver": "Approver B", "amount_band": "high"}


def notes(evidence_id, where, texts=("Later date confirmed, 45 days.",)):
    return {
        "evidence_id": evidence_id, "tool": "read_notes",
        "args": {"problem": "late_payment", "where": where},
        "data": {"orders": 72, "orders_with_note": len(texts),
                 "notes": [{"note": t, "orders": 1} for t in texts]},
    }  # fmt: skip


def narrowed(evidence_id, where):
    return {
        "evidence_id": evidence_id, "tool": "narrow_down",
        "args": {"problem": "late_payment", "where": where}, "data": {"within_group": {}},
    }  # fmt: skip


EVIDENCE["E4"] = notes("E4", CAUSE)
EVIDENCE["E6"] = narrowed("E6", CAUSE)


def finding(statement="64% of these orders are late", evidence="E2", **changes):
    return Finding(
        **{
            "conclusion": "root_cause",
            "problem": "late_payment",
            "cause": CAUSE,
            "summary": "Approver B is slow on high-value orders.",
            "claims": [{"statement": statement, "evidence_ids": [evidence]}],
            **changes,
        }
    )


@pytest.mark.parametrize(
    "statement",
    [
        "72 of 112 orders are late",
        "64% are late",
        "64.3% are late",
        "A rate of 0.64",
        "12x the average",
        "12.1 times the average",
        "Approver B stands out",
        "See PO-00001 and E2",
    ],
)
def test_true_statements_pass(statement):
    assert check_finding(finding(statement), EVIDENCE) == []


@pytest.mark.parametrize("statement", ["73 of 112 are late", "65% are late", "17x more", "1,500 orders"])
def test_numbers_not_in_the_cited_evidence_are_rejected(statement):
    (problem,) = check_finding(finding(statement), EVIDENCE)
    assert "E2" in problem


def test_thousands_separator_is_understood():
    result = finding("1,500 orders in total", "E1")
    result.claims.append(finding().claims[0])
    assert check_finding(result, EVIDENCE) == []


def test_unknown_evidence_is_rejected():
    assert any("E9" in p for p in check_finding(finding(evidence="E9"), EVIDENCE))


def test_numbers_in_the_summary_are_checked_too():
    assert any("99" in p for p in check_finding(finding(summary="99% late"), EVIDENCE))


def test_cause_can_be_supported_through_a_filter():
    assert check_finding(finding(evidence="E3"), EVIDENCE) == []


@pytest.mark.parametrize(
    "cause",
    [
        {"approver": "Approver B"},  # never compared on its own
        {"approver": "Approver D", "amount_band": "high"},  # too few orders
        {"approver": "Approver A", "amount_band": "low"},  # nothing went wrong there
        {"approver": "Approver C", "amount_band": "mid"},  # luck explains it
    ],
)
def test_cause_needs_a_matching_group_in_cited_evidence(cause):
    problems = check_finding(finding("Something is wrong here", cause=cause), EVIDENCE)
    assert any("cause" in p for p in problems)


def test_evidence_about_another_problem_does_not_count():
    problems = check_finding(finding("It is so", problem="duplicate_payment"), EVIDENCE)
    assert any("cause" in p for p in problems)


def test_the_notes_of_exactly_that_group_must_have_been_read():
    unread = {k: v for k, v in EVIDENCE.items() if k != "E4"}
    assert any("read_notes" in p for p in check_finding(finding(), unread))
    elsewhere = unread | {"E5": notes("E5", {"approver": "Approver B"})}
    assert any("read_notes" in p for p in check_finding(finding(), elsewhere))


def test_narrower_groups_must_have_been_looked_for():
    unchecked = {k: v for k, v in EVIDENCE.items() if k != "E6"}
    assert any("narrow_down" in p for p in check_finding(finding(), unchecked))
    elsewhere = unchecked | {"E7": narrowed("E7", {"approver": "Approver B"})}
    assert any("narrow_down" in p for p in check_finding(finding(), elsewhere))


def test_a_claim_may_cite_several_answers():
    both = finding("72 of 112 orders, out of 1,500")
    both.claims[0].evidence_ids = ["E2", "E1"]
    assert check_finding(both, EVIDENCE) == []


def test_a_wrong_citation_is_told_where_the_number_is():
    (problem,) = check_finding(finding("1,500 orders"), EVIDENCE)
    assert "E1" in problem
    (problem,) = check_finding(finding("99,999 orders"), EVIDENCE)
    assert "nowhere" in problem


def allowed(*claims):
    return finding(conclusion="allowed", claims=[
        {"statement": s, "evidence_ids": [e]} for s, e in claims])  # fmt: skip


def test_allowed_must_cite_the_notes():
    group = ("64% are late", "E2")
    assert check_finding(allowed(group, ("45 days were agreed", "E4")), EVIDENCE) == []
    assert any("notes" in p for p in check_finding(allowed(group), EVIDENCE))


def test_allowed_is_impossible_without_any_note():
    silent = EVIDENCE | {"E4": notes("E4", CAUSE, texts=())}
    result = allowed(("64% are late", "E2"), ("It was agreed", "E4"))
    assert any("notes" in p for p in check_finding(result, silent))


def test_no_single_cause_needs_a_comparison():
    base = {"conclusion": "no_single_cause", "problem": None, "cause": {}}
    assert check_finding(finding("Rates differ little", **base), EVIDENCE) == []
    problems = check_finding(finding("80 late orders", "E1", **base), EVIDENCE)
    assert any("compare_groups" in p for p in problems)


@pytest.mark.parametrize(
    "changes",
    [
        {"cause": {}},
        {"problem": None},
        {"claims": []},
        {"cause": {"colour": "red"}},
        {"conclusion": "no_single_cause"},  # but a cause is still given
        {"conclusion": "allowed", "cause": {}},
    ],
)
def test_contradictory_findings_are_invalid(changes):
    with pytest.raises(ValidationError):
        finding(**changes)


# Names with digits, as in real logs

REAL = EVIDENCE | {
    "E0": {
        "evidence_id": "E0", "tool": "describe_log", "args": {},
        "data": {
            "dimensions": {"project": ["project 426", "project 42"], "unit": ["unit 65456"],
                           "year": ["2017", "2018"], "amount": ["up to 293.379"]},
            "activities": {"Check 2": 10},
            "problems": {"late": "More than 14 days from “Ask” to “Pay”."},
        },
    }
}  # fmt: skip


@pytest.mark.parametrize(
    "statement",
    [
        "Project 426 has 72 violations in 2018, with amounts up to 293.379",
        "Unit 65456 (112 orders) and 65456 again take more than 14 days",
        "After Check 2, 64% are late",
    ],
)
def test_names_with_digits_are_not_figures(statement):
    assert check_finding(finding(statement), REAL) == []


@pytest.mark.parametrize(
    ("statement", "wrong"),
    [("Project 426 has 73 violations", "73"), ("426 orders are late", "426"),
     ("It takes 14 orders", "14"), ("Project 427 is late", "427"), ("In 2019 it was worse", "2019")],
)  # fmt: skip
def test_other_figures_are_still_refused(statement, wrong):
    (problem,) = check_finding(finding(statement), REAL)
    assert problem.startswith(f"{wrong} in")
