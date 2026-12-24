"""Turn an object-centric log into one row per order, with a flag for each problem."""

import pandas as pd
from pm4py.objects.ocel.obj import OCEL

from autopilot.domain import DIMENSIONS, PROBLEM_KINDS


def build_cases(ocel: OCEL) -> pd.DataFrame:
    """One row per order. Problems are judged only on payments that have happened."""
    links, objects = ocel.relations, ocel.objects

    def linked(kind: str) -> pd.Series:
        rows = links[links["ocel:type"] == kind]
        return rows.set_index("ocel:eid")["ocel:oid"]

    events = ocel.events.set_index("ocel:eid")[["ocel:activity", "ocel:timestamp", "approver"]]
    events.columns = ["activity", "time", "approver"]
    for kind in ("order", "supplier", "invoice"):
        events[kind] = linked(kind)
    events = events.sort_values("time", kind="stable")

    def first(activity: str, column: str) -> pd.Series:
        rows = events[events["activity"] == activity]
        return rows.groupby("order")[column].first()

    invoices = objects[objects["ocel:type"] == "invoice"].set_index("ocel:oid")
    events["channel"] = events["invoice"].map(invoices["channel"])
    events["reference"] = events["invoice"].map(invoices["reference"]).fillna(events["invoice"])
    events["note"] = events["invoice"].map(invoices["note"]) if "note" in invoices else None
    events["due"] = events["invoice"].map(pd.to_datetime(invoices["due_date"], utc=True))

    orders = objects[objects["ocel:type"] == "order"].set_index("ocel:oid")
    cases = orders[["amount", "amount_band", "category", "priority"]].copy()
    cases.index.name = "order"
    cases["amount"] = cases["amount"].astype(float)
    cases["supplier"] = first("Create Order", "supplier")
    cases["channel"] = first("Receive Invoice", "channel")
    cases["approver"] = first("Approve Invoice", "approver")
    cases["note"] = first("Receive Invoice", "note")
    cases["created_at"] = first("Create Order", "time")
    cases["received_at"] = first("Receive Goods", "time")
    cases["paid_at"] = first("Pay Invoice", "time")
    cases["due_at"] = first("Receive Invoice", "due")
    cases["days_to_pay"] = (cases["paid_at"] - cases["created_at"]) / pd.Timedelta(days=1)

    payments = events[events["activity"] == "Pay Invoice"]
    per_reference = payments.groupby(["order", "reference"]).agg(
        times_paid=("time", "size"), paid=("time", "first"), due=("due", "first")
    )
    twice = per_reference[per_reference["times_paid"] > 1]
    late = per_reference[per_reference["paid"] > per_reference["due"]]

    paid = cases["paid_at"].notna()
    received_in_time = cases["received_at"] <= cases["paid_at"]  # False when never received
    cases["paid_before_receipt"] = paid & ~received_in_time
    cases["duplicate_payment"] = cases.index.isin(twice.index.get_level_values("order"))
    cases["late_payment"] = cases.index.isin(late.index.get_level_values("order"))

    dates = ["created_at", "received_at", "paid_at", "due_at", "days_to_pay"]
    return cases[[*DIMENSIONS, "amount", *dates, "note", *PROBLEM_KINDS]]
