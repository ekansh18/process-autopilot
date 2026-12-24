import pandas as pd
import pm4py
import pytest
from conftest import day

from autopilot.domain import DIMENSIONS, PROBLEM_KINDS
from autopilot.mining.cases import build_cases
from autopilot.sim.erp import simulate


@pytest.mark.parametrize(
    "order, expected",
    [
        ("PO-1", set()),
        ("PO-2", {"paid_before_receipt"}),
        ("PO-3", {"duplicate_payment"}),
        ("PO-4", {"late_payment"}),
        ("PO-5", set()),
        ("PO-6", {"paid_before_receipt"}),
        ("PO-7", set()),
    ],
)
def test_each_order_has_exactly_the_expected_flags(small_cases, order, expected):
    assert {k for k in PROBLEM_KINDS if small_cases.at[order, k]} == expected


def test_normal_order_details(small_cases):
    row = small_cases.loc["PO-1"]
    assert {d: row[d] for d in DIMENSIONS} == {
        "supplier": "Xenia",
        "category": "Packaging",
        "amount_band": "low",
        "priority": "standard",
        "channel": "email",
        "approver": "Approver A",
    }
    assert row["amount"] == 500
    assert (row["created_at"], row["received_at"], row["paid_at"]) == (day(0), day(8), day(14))
    assert row["due_at"] == day(40)
    assert row["days_to_pay"] == 14


def test_open_order_has_no_payment_details(small_cases):
    row = small_cases.loc["PO-5"]
    assert pd.isna(row["paid_at"]) and pd.isna(row["days_to_pay"]) and pd.isna(row["approver"])


def test_log_of_only_open_orders(small_ocel):
    only = small_ocel.relations["ocel:activity"] == "Create Order"
    small = type(small_ocel)(
        small_ocel.events[small_ocel.events["ocel:activity"] == "Create Order"],
        small_ocel.objects,
        small_ocel.relations[only],
    )
    cases = build_cases(small)
    assert len(cases) == 7
    assert not cases[list(PROBLEM_KINDS)].any().any()


def test_same_table_after_saving_and_loading(tmp_path):
    ocel = simulate(3, orders=60)
    path = str(tmp_path / "log.json")
    pm4py.write_ocel2_json(ocel, path)
    loaded = build_cases(pm4py.read_ocel2_json(path))
    pd.testing.assert_frame_equal(
        build_cases(ocel).sort_index(), loaded.sort_index(), check_dtype=False
    )
