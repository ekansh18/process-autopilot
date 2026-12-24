import pandas as pd
import pm4py
import pytest

from autopilot.domain import DIMENSIONS, PROBLEM_KINDS, Scope
from autopilot.sim.erp import simulate
from autopilot.sim.faults import Fault
from autopilot.sim.policy import (
    EnableDuplicateCheck,
    Policy,
    ReassignApprovers,
    RequireGoodsReceipt,
)
from autopilot.sim.scenarios import DEV_SCENARIOS

CASES = {
    "paid_before_receipt": (
        Fault(
            kind="paid_before_receipt",
            cause=Scope(supplier="Nordwind Metall", priority="rush"),
            strength=0.7,
        ),
        RequireGoodsReceipt(scope=Scope(supplier="Nordwind Metall", priority="rush")),
    ),
    "duplicate_payment": (
        Fault(
            kind="duplicate_payment",
            cause=Scope(supplier="Kestrel Packaging", channel="email"),
            strength=0.5,
        ),
        EnableDuplicateCheck(scope=Scope(supplier="Kestrel Packaging", channel="email")),
    ),
    "late_payment": (
        Fault(
            kind="late_payment",
            cause=Scope(approver="Approver D", amount_band="high"),
            strength=0.6,
        ),
        ReassignApprovers(amount_band="high", approvers=("Approver B", "Approver C")),
    ),
}


def violations(ocel):
    """Independent count, on purpose not using autopilot.mining."""
    objects = ocel.objects.set_index("ocel:oid")
    links = ocel.relations
    order_of = links[links["ocel:type"] == "order"].set_index("ocel:eid")["ocel:oid"]
    rows = {
        oid: {"attrs": {k: row[k] for k in ("amount_band", "category", "priority")}, "pay": []}
        for oid, row in objects[objects["ocel:type"] == "order"].iterrows()
    }
    linked = {}
    for eid, oid, kind in zip(links["ocel:eid"], links["ocel:oid"], links["ocel:type"]):
        linked.setdefault(eid, {})[kind] = oid
    for event in ocel.events.to_dict("records"):
        row = rows[order_of[event["ocel:eid"]]]
        link = linked[event["ocel:eid"]]
        when, activity = event["ocel:timestamp"], event["ocel:activity"]
        if activity == "Create Order":
            row["attrs"]["supplier"] = link["supplier"]
        elif activity == "Receive Goods":
            row["received"] = when
        elif activity == "Receive Invoice":
            row["attrs"].setdefault("channel", objects.at[link["invoice"], "channel"])
        elif activity == "Approve Invoice":
            row["attrs"].setdefault("approver", event["approver"])
        elif activity == "Pay Invoice":
            invoice = objects.loc[link["invoice"]]
            row["pay"].append((when, invoice["reference"], pd.Timestamp(invoice["due_date"])))
    out = {}
    for oid, row in rows.items():
        first = min(row["pay"])
        references = [p[1] for p in row["pay"]]
        out[oid] = (
            row["attrs"],
            {
                "paid_before_receipt": first[0] < row["received"],
                "duplicate_payment": len(references) > len(set(references)),
                "late_payment": first[0] > first[2],
            },
        )
    return out


def rate(result, kind, scope, inside=True):
    flags = [v[kind] for attrs, v in result.values() if scope.matches(attrs) == inside]
    return sum(flags) / len(flags)


def tables(ocel):
    return ocel.events, ocel.objects, ocel.relations


def test_same_inputs_give_identical_logs():
    for a, b in zip(tables(simulate(3, orders=200)), tables(simulate(3, orders=200))):
        pd.testing.assert_frame_equal(a, b)


@pytest.mark.parametrize("other", [{"seed": 4}, {"seed": 3, "period": 1}])
def test_other_seed_or_period_gives_another_log(other):
    base = simulate(3, orders=200).events
    assert not base.equals(simulate(**other, orders=200).events)


def test_periods_do_not_overlap_in_order_dates():
    created = [
        e[e["ocel:activity"] == "Create Order"]["ocel:timestamp"]
        for e in (simulate(3, orders=200, period=p).events for p in (0, 1))
    ]
    assert created[0].max() < created[1].min()


def test_log_columns_reveal_nothing_about_the_fault():
    fault, _ = CASES["paid_before_receipt"]
    ocel = simulate(3, fault=fault, orders=200)
    assert set(ocel.events) == {"ocel:eid", "ocel:activity", "ocel:timestamp", "approver"}
    assert set(ocel.objects) == {
        "ocel:oid", "ocel:type", "amount", "amount_band", "category", "priority",
        "channel", "reference", "due_date", "note",
    }  # fmt: skip
    assert set(ocel.relations["ocel:type"]) == {
        "order", "supplier", "goods_receipt", "invoice", "payment",
    }  # fmt: skip


def test_without_fault_every_problem_stays_near_background():
    result = violations(simulate(5))
    for kind in PROBLEM_KINDS:
        assert rate(result, kind, Scope()) < 0.02


@pytest.mark.parametrize("kind", PROBLEM_KINDS)
def test_fault_raises_only_its_own_problem_in_its_own_scope(kind):
    fault, _ = CASES[kind]
    result = violations(simulate(5, fault=fault))
    inside, outside = rate(result, kind, fault.cause), rate(result, kind, fault.cause, inside=False)
    assert inside > 0.3
    assert inside >= 5 * outside
    for other in set(PROBLEM_KINDS) - {kind}:
        assert rate(result, other, Scope()) < 0.02


@pytest.mark.parametrize("kind", PROBLEM_KINDS)
def test_matching_fix_removes_most_violations(kind):
    fault, fix = CASES[kind]
    before = violations(simulate(5, fault=fault))
    after = violations(simulate(5, fault=fault, policy=Policy().with_change(fix)))

    def in_scope(result):
        # Same orders in both runs, even when the fix changes who approves them.
        ids = [oid for oid, (attrs, _) in before.items() if fault.cause.matches(attrs)]
        return sum(result[oid][1][kind] for oid in ids)

    assert in_scope(after) <= 0.2 * in_scope(before)


@pytest.mark.parametrize("kind", PROBLEM_KINDS)
def test_fix_leaves_orders_outside_its_scope_unchanged(kind):
    fault, fix = CASES[kind]
    scope = getattr(fix, "scope", None) or Scope(amount_band=fix.amount_band)
    runs = [simulate(5, fault=fault, policy=p) for p in (Policy(), Policy().with_change(fix))]
    outside = [oid for oid, (a, _) in violations(runs[0]).items() if not scope.matches(a)]
    assert len(outside) > 700

    def history(ocel):
        links = ocel.relations
        links = links[links["ocel:oid"].isin(outside)]
        merged = links.merge(ocel.events[["ocel:eid", "approver"]], on="ocel:eid")
        columns = ["ocel:oid", "ocel:activity", "ocel:timestamp", "approver"]
        return merged[columns].sort_values(columns).reset_index(drop=True)

    pd.testing.assert_frame_equal(*(history(r) for r in runs))


def test_log_survives_saving_as_ocel(tmp_path):
    ocel = simulate(3, orders=50)
    path = str(tmp_path / "log.json")
    pm4py.write_ocel2_json(ocel, path)
    loaded = pm4py.read_ocel2_json(path)
    assert len(loaded.events) == len(ocel.events)
    assert violations(loaded) == violations(ocel)


def test_an_allowed_pattern_looks_like_a_fault_but_has_other_notes():
    fault, _ = CASES["paid_before_receipt"]
    agreed = fault.model_copy(update={"notes": "agreed"})
    a, b = simulate(5, fault=fault), simulate(5, allowed=agreed)
    pd.testing.assert_frame_equal(a.events, b.events)
    assert not a.objects["note"].equals(b.objects["note"])


def test_noise_can_differ_by_problem():
    result = violations(simulate(5, noise={"late_payment": 0.06}))
    assert rate(result, "late_payment", Scope()) > 0.04
    assert rate(result, "duplicate_payment", Scope()) < 0.02


def test_basic_dev_scenarios_cover_every_kind_twice_plus_two_clean():
    basic = [s for s in DEV_SCENARIOS.values() if s.level == "basic"]
    assert len(basic) == 8
    kinds = [s.fault.kind if s.fault else None for s in basic]
    assert all(kinds.count(kind) == 2 for kind in (*PROBLEM_KINDS, None))
    for name, scenario in DEV_SCENARIOS.items():
        assert name == scenario.id
        assert not any(kind.split("_")[0] in name for kind in PROBLEM_KINDS)
        assert scenario.fault is None or set(scenario.fault.cause.as_dict()) <= set(DIMENSIONS)
