import json

import pytest

from autopilot.domain import Scope
from autopilot.mining import analysis
from autopilot.mining.cases import build_cases
from autopilot.sim.erp import simulate
from autopilot.sim.faults import Fault
from autopilot.sim.notes import PATTERN_NOTES
from autopilot.sim.scenarios import DEV_SCENARIOS


def flow(result, source, target):
    return next((f for f in result["flows"] if (f["from"], f["to"]) == (source, target)), None)


def test_describe_log(small_ocel, small_cases):
    result = analysis.describe_log(small_ocel, small_cases)
    assert result["orders"] == 7
    assert result["events"] == 36
    assert result["objects"] == {"invoice": 8, "order": 7, "supplier": 2}
    assert result["dimensions"]["supplier"] == ["Xenia", "Yarrow"]
    assert set(result["problems"]) == {"paid_before_receipt", "duplicate_payment", "late_payment"}


def test_list_deviations(small_cases):
    result = analysis.list_deviations(small_cases)
    found = {p["problem"]: p for p in result["problems"]}
    assert found["paid_before_receipt"] == {
        "problem": "paid_before_receipt",
        "orders": 2,
        "rate": round(2 / 7, 4),
        "amount": 2_700.0,
        "examples": ["PO-2", "PO-6"],
    }
    assert found["late_payment"]["examples"] == ["PO-4"]


def test_compare_groups_counts(small_cases):
    result = analysis.compare_groups(small_cases, "paid_before_receipt", ["priority"])
    groups = {g["priority"]: g for g in result["groups"]}
    assert (groups["rush"]["orders"], groups["rush"]["violations"]) == (2, 2)
    assert groups["rush"]["rate"] == 1.0
    assert groups["rush"]["lift"] == 3.5
    assert groups["rush"]["share_of_violations"] == 1.0
    assert groups["standard"]["violations"] == 0


def test_small_groups_are_marked_and_ranked_last(small_cases):
    assert all(
        g["small_sample"]
        for g in analysis.compare_groups(small_cases, "late_payment", ["supplier"])["groups"]
    )
    cases = build_cases(simulate(1, orders=150))
    marks = [
        g["small_sample"]
        for g in analysis.compare_groups(cases, "late_payment", ["supplier"])["groups"]
    ]
    assert marks == sorted(marks) and len(set(marks)) == 2


def test_filter_limits_orders(small_cases):
    result = analysis.list_deviations(small_cases, {"priority": "rush", "supplier": "Yarrow"})
    assert result["orders"] == 1
    assert result["problems"][0]["examples"] == ["PO-6"]


def test_filter_matching_no_orders_gives_zeros(small_ocel, small_cases):
    where = {"priority": "rush", "amount_band": "high"}
    listed = analysis.list_deviations(small_cases, where)
    assert listed["orders"] == 0
    assert all(p["orders"] == 0 and p["rate"] == 0 for p in listed["problems"])
    assert analysis.compare_groups(small_cases, "late_payment", ["supplier"], where)["groups"] == []
    assert analysis.process_map(small_ocel, small_cases, where)["flows"] == []


@pytest.mark.parametrize(
    "where, hint",
    [({"colour": "red"}, "supplier"), ({"priority": "urgent"}, "rush")],
)
def test_unknown_filter_names_the_allowed_options(small_cases, where, hint):
    with pytest.raises(ValueError, match=hint):
        analysis.list_deviations(small_cases, where)


def test_unknown_problem_or_dimension_names_the_allowed_options(small_cases):
    with pytest.raises(ValueError, match="late_payment"):
        analysis.compare_groups(small_cases, "stolen_goods", ["supplier"])
    with pytest.raises(ValueError, match="supplier"):
        analysis.compare_groups(small_cases, "late_payment", ["colour"])
    for dimensions in ([], ["supplier", "supplier"], ["supplier", "priority", "channel"]):
        with pytest.raises(ValueError, match="one or two"):
            analysis.compare_groups(small_cases, "late_payment", dimensions)


def test_process_map_counts_and_waiting_times(small_ocel, small_cases):
    result = analysis.process_map(small_ocel, small_cases)
    counts = {a["activity"]: a["count"] for a in result["activities"]}
    assert counts["Create Order"] == 7
    assert counts["Pay Invoice"] == 8
    assert flow(result, "Pay Invoice", "Receive Goods")["count"] == 1  # only PO-2
    assert flow(result, "Receive Invoice", "Approve Invoice")["count"] == 8
    assert flow(result, "Receive Invoice", "Approve Invoice")["median_days"] == 1.0


def test_process_map_can_be_filtered(small_ocel, small_cases):
    result = analysis.process_map(small_ocel, small_cases, {"priority": "rush"})
    assert result["orders"] == 2
    assert flow(result, "Receive Goods", "Receive Invoice") is None


def test_case_timeline(small_ocel):
    result = analysis.case_timeline(small_ocel, "PO-3")
    assert [e["activity"] for e in result["events"]].count("Pay Invoice") == 2
    assert result["events"][0]["time"] == "2026-01-01 00:00"
    assert {i["reference"] for i in result["invoices"]} == {"R-3"}


@pytest.mark.parametrize("wrong", ["PO-99", "INV-1", "Xenia"])
def test_timeline_of_something_that_is_not_an_order(small_ocel, wrong):
    with pytest.raises(ValueError, match=wrong):
        analysis.case_timeline(small_ocel, wrong)


@pytest.mark.parametrize("scenario", [s for s in DEV_SCENARIOS.values() if s.fault], ids=lambda s: s.id)
def test_true_cause_ranks_first_among_its_dimensions(scenario):
    cases = build_cases(
        simulate(scenario.seed, fault=scenario.fault, background=scenario.background)
    )
    cause = scenario.fault.cause.as_dict()
    result = analysis.compare_groups(cases, scenario.fault.kind, list(cause))
    top, runner_up = result["groups"][:2]
    assert {d: top[d] for d in cause} == cause
    assert top["rate"] > 3 * runner_up["rate"]


def test_groups_that_luck_can_explain_are_marked():
    """6 of 124 at an average of 2.3% is luck; 72 of 112 at 5% is not."""
    assert analysis.chance(6, 124, 0.0233) > 0.01
    assert analysis.chance(72, 112, 0.0533) < 1e-9
    assert analysis.chance(0, 50, 0.01) == 1.0
    cases = build_cases(DEV_SCENARIOS["s08"].simulate())  # noise everywhere, no cause
    for problem in ("paid_before_receipt", "duplicate_payment", "late_payment"):
        for dimension in ("supplier", "category", "channel", "approver"):
            groups = analysis.compare_groups(cases, problem, [dimension])["groups"]
            assert all(g["could_be_chance"] for g in groups)


def test_narrow_down_covers_every_other_dimension():
    scenario = DEV_SCENARIOS["s12"]
    cases = build_cases(scenario.simulate())
    cause = scenario.fault.cause.as_dict()
    broad = analysis.narrow_down(cases, scenario.fault.kind, {"supplier": cause["supplier"]})
    assert set(broad["within_group"]) == {
        "category", "amount_band", "priority", "channel", "approver",
    }  # fmt: skip
    rush, standard = broad["within_group"]["priority"]
    assert rush["value"] == "rush" and rush["rate"] > 5 * standard["rate"]
    assert not rush["could_be_chance"]
    exact = analysis.narrow_down(cases, scenario.fault.kind, cause)
    assert exact["violations"] == broad["within_group"]["priority"][0]["violations"]
    assert all(v["could_be_chance"] for g in exact["within_group"].values() for v in g)
    with pytest.raises(ValueError, match="group"):
        analysis.narrow_down(cases, scenario.fault.kind, {})


def test_read_notes():
    fault = Fault(kind="late_payment", cause=Scope(approver="Approver B", amount_band="high"),
                  strength=0.6, notes="not_agreed")  # fmt: skip
    cases = build_cases(simulate(5, fault=fault))
    where = fault.cause.as_dict()
    result = analysis.read_notes(cases, "late_payment", where)
    affected = analysis.select(cases, where).query("late_payment")
    assert result["orders"] == len(affected)
    assert result["orders_with_note"] == affected["note"].notna().sum()
    assert sum(n["orders"] for n in result["notes"]) == result["orders_with_note"]
    texts = {n["note"] for n in result["notes"][:3]}
    assert texts == set(PATTERN_NOTES["not_agreed"]["late_payment"])


def test_read_notes_without_any(small_cases):
    result = analysis.read_notes(small_cases, "late_payment")
    assert (result["orders"], result["orders_with_note"], result["notes"]) == (1, 0, [])
    with pytest.raises(ValueError, match="late_payment"):
        analysis.read_notes(small_cases, "theft")


def test_results_are_plain_json(small_ocel, small_cases):
    for result in (
        analysis.describe_log(small_ocel, small_cases),
        analysis.list_deviations(small_cases),
        analysis.compare_groups(small_cases, "late_payment", ["supplier", "approver"]),
        analysis.process_map(small_ocel, small_cases),
        analysis.case_timeline(small_ocel, "PO-3"),
    ):
        assert json.loads(json.dumps(result)) == result
