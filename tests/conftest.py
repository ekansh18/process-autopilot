"""A hand-written log of seven orders, small enough to check by eye.

PO-1 normal            PO-2 paid before receipt   PO-3 same invoice paid twice
PO-4 paid late         PO-5 still open            PO-6 paid, goods never received
PO-7 two different invoices, both paid correctly
"""

import pandas as pd
import pytest
from pm4py.objects.ocel.obj import OCEL

from autopilot.mining.cases import build_cases
from autopilot.sim.policy import Policy

ORDERS = {
    # id: supplier, priority, amount, band
    "PO-1": ("Xenia", "standard", 500.0, "low"),
    "PO-2": ("Xenia", "rush", 2_000.0, "mid"),
    "PO-3": ("Yarrow", "standard", 3_000.0, "mid"),
    "PO-4": ("Yarrow", "standard", 20_000.0, "high"),
    "PO-5": ("Xenia", "standard", 800.0, "low"),
    "PO-6": ("Yarrow", "rush", 700.0, "low"),
    "PO-7": ("Xenia", "standard", 900.0, "low"),
}
INVOICES = {
    # id: reference, due day
    "INV-1": ("R-1", 40),
    "INV-2": ("R-2", 40),
    "INV-3a": ("R-3", 40),
    "INV-3b": ("R-3", 45),
    "INV-4": ("R-4", 40),
    "INV-6": ("R-6", 40),
    "INV-7a": ("R-7a", 40),
    "INV-7b": ("R-7b", 50),
}
STEPS = [
    # order, day, activity, invoice
    ("PO-1", 0, "Create Order", None),
    ("PO-1", 8, "Receive Goods", None),
    ("PO-1", 10, "Receive Invoice", "INV-1"),
    ("PO-1", 12, "Approve Invoice", "INV-1"),
    ("PO-1", 14, "Pay Invoice", "INV-1"),
    ("PO-2", 0, "Create Order", None),
    ("PO-2", 1, "Receive Invoice", "INV-2"),
    ("PO-2", 2, "Approve Invoice", "INV-2"),
    ("PO-2", 3, "Pay Invoice", "INV-2"),
    ("PO-2", 9, "Receive Goods", None),
    ("PO-3", 0, "Create Order", None),
    ("PO-3", 8, "Receive Goods", None),
    ("PO-3", 10, "Receive Invoice", "INV-3a"),
    ("PO-3", 11, "Approve Invoice", "INV-3a"),
    ("PO-3", 12, "Pay Invoice", "INV-3a"),
    ("PO-3", 15, "Receive Invoice", "INV-3b"),
    ("PO-3", 16, "Approve Invoice", "INV-3b"),
    ("PO-3", 17, "Pay Invoice", "INV-3b"),
    ("PO-4", 0, "Create Order", None),
    ("PO-4", 8, "Receive Goods", None),
    ("PO-4", 10, "Receive Invoice", "INV-4"),
    ("PO-4", 50, "Approve Invoice", "INV-4"),
    ("PO-4", 52, "Pay Invoice", "INV-4"),
    ("PO-5", 0, "Create Order", None),
    ("PO-6", 0, "Create Order", None),
    ("PO-6", 10, "Receive Invoice", "INV-6"),
    ("PO-6", 11, "Approve Invoice", "INV-6"),
    ("PO-6", 12, "Pay Invoice", "INV-6"),
    ("PO-7", 0, "Create Order", None),
    ("PO-7", 5, "Receive Goods", None),
    ("PO-7", 10, "Receive Invoice", "INV-7a"),
    ("PO-7", 11, "Approve Invoice", "INV-7a"),
    ("PO-7", 12, "Pay Invoice", "INV-7a"),
    ("PO-7", 20, "Receive Invoice", "INV-7b"),
    ("PO-7", 21, "Approve Invoice", "INV-7b"),
    ("PO-7", 22, "Pay Invoice", "INV-7b"),
]


def day(number: float) -> pd.Timestamp:
    return pd.Timestamp("2026-01-01", tz="UTC") + pd.Timedelta(days=number)


@pytest.fixture(scope="session")
def small_ocel() -> OCEL:
    objects = [{"ocel:oid": s, "ocel:type": "supplier"} for s in ("Xenia", "Yarrow")]
    for oid, (_, priority, amount, band) in ORDERS.items():
        objects.append(
            {
                "ocel:oid": oid,
                "ocel:type": "order",
                "amount": amount,
                "amount_band": band,
                "category": "Packaging",
                "priority": priority,
            }
        )
    for oid, (reference, due) in INVOICES.items():
        objects.append(
            {
                "ocel:oid": oid,
                "ocel:type": "invoice",
                "channel": "email",
                "reference": reference,
                "due_date": day(due).isoformat(),
            }
        )
    events, relations = [], []
    for number, (order, when, activity, invoice) in enumerate(sorted(STEPS, key=lambda s: s[1])):
        base = {
            "ocel:eid": f"EV-{number:03d}",
            "ocel:activity": activity,
            "ocel:timestamp": day(when),
        }
        approver = "Approver A" if activity == "Approve Invoice" else None
        events.append({**base, "approver": approver})
        links = {"order": order}
        if activity == "Create Order":
            links["supplier"] = ORDERS[order][0]
        if invoice:
            links["invoice"] = invoice
        relations += [{**base, "ocel:oid": o, "ocel:type": t} for t, o in links.items()]
    return OCEL(pd.DataFrame(events), pd.DataFrame(objects), pd.DataFrame(relations))


@pytest.fixture(scope="session")
def small_cases(small_ocel):
    return build_cases(small_ocel)


def matching_change(fault) -> dict:
    """The change that solves a planted problem."""
    cause = fault.cause.as_dict()
    if fault.kind == "late_payment":
        band = cause["amount_band"]
        others = [a for a in Policy().approvers[band] if a != cause["approver"]]
        return {"type": "reassign_approvers", "amount_band": band, "approvers": others}
    paid_early = fault.kind == "paid_before_receipt"
    rule = "require_goods_receipt" if paid_early else "enable_duplicate_check"
    return {"type": rule, "scope": cause}
