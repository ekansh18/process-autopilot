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
                 "rate": 0.6429, "lift": 12.05, "small_sample": False},
                {"approver": "Approver D", "amount_band": "high", "orders": 5, "violations": 4,
                 "rate": 0.8, "lift": 15.0, "small_sample": True},
                {"approver": "Approver A", "amount_band": "low", "orders": 90, "violations": 0,
                 "rate": 0.0, "lift": 0.0, "small_sample": False},
            ],
        },
    },
    "E3": {
        "evidence_id": "E3",
        "tool": "compare_groups",
        "args": {"problem": "late_payment", "dimensions": ["approver"],
                 "where": {"amount_band": "high"}},
        "data": {"groups": [{"approver": "Approver B", "orders": 112, "violations": 72,
                             "rate": 0.6429, "lift": 3.0, "small_sample": False}]},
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


EVIDENCE["E4"] = notes("E4", CAUSE)


def finding(statement="64% of these orders are late", evidence="E2", **changes):
    return Finding(
        **{
            "conclusion": "root_cause",
            "problem": "late_payment",
            "cause": CAUSE,
            "summary": "Approver B is slow on high-value orders.",
            "claims": [{"statement": statement, "evidence_id": evidence}],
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


def allowed(*claims):
    return finding(conclusion="allowed", claims=[
        {"statement": s, "evidence_id": e} for s, e in claims])  # fmt: skip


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
