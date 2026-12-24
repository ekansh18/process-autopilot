"""A small purchase-to-pay ERP that produces an object-centric event log.

Every random draw is tied to (seed, period, order, purpose). Changing a policy therefore
never changes the luck of an unrelated order, so before/after differences come only from
the change itself. For the same reason approvers have no shared queue.

Rules cost nothing here unless `side_effects` is on. Then honest orders feel them too:
- Requiring the goods receipt: some receipts are entered late, and the payment waits for that.
- Checking for duplicates: some honest invoices are held until a person has looked at them.
- Changing approvers: someone who gets more work than they can handle falls behind, a bit more
  every day.
How strong these are is an assumption, not measured in a company.
"""

import random
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import pandas as pd
import simpy
from pm4py.objects.ocel.obj import OCEL

from autopilot.domain import PROBLEM_KINDS, ProblemKind, amount_band
from autopilot.sim.faults import Fault
from autopilot.sim.notes import EVERYDAY, PATTERN_NOTES
from autopilot.sim.policy import Policy

START = datetime(2026, 1, 5, tzinfo=timezone.utc)
PERIOD_DAYS = 180
PAYMENT_TERMS_DAYS = 30

LATE_ENTRY = 0.25  # share of receipts entered late
LATE_ENTRY_DAYS = (2, 8)
HELD = 0.15  # share of honest invoices that look like duplicates
HELD_DAYS = (3, 9)
SPARE = 1.25  # approvers can handle this much more work than they have without any rule

CATEGORIES = ("Raw material", "Packaging", "IT equipment", "Maintenance")
CHANNELS = ("email", "edi", "portal")


@dataclass(frozen=True)
class Supplier:
    name: str
    weight: float
    main_category: str  # 80% of its orders, so category looks guilty when the supplier is
    rush_share: float
    channel_weights: tuple[float, float, float]


SUPPLIERS = (
    Supplier("Nordwind Metall", 0.17, "Raw material", 0.40, (0.4, 0.4, 0.2)),
    Supplier("Kestrel Packaging", 0.16, "Packaging", 0.25, (0.6, 0.2, 0.2)),
    Supplier("Lumen Components", 0.14, "IT equipment", 0.35, (0.5, 0.3, 0.2)),
    Supplier("Alder & Finch", 0.13, "Maintenance", 0.30, (0.5, 0.2, 0.3)),
    Supplier("Brightwater Supply", 0.12, "Packaging", 0.20, (0.3, 0.4, 0.3)),
    Supplier("Tarn Industrial", 0.11, "Raw material", 0.25, (0.3, 0.5, 0.2)),
    Supplier("Orchard Tools", 0.09, "Maintenance", 0.20, (0.4, 0.2, 0.4)),
    Supplier("Pinecrest Systems", 0.08, "IT equipment", 0.15, (0.2, 0.5, 0.3)),
)


@dataclass
class _Recorder:
    events: list[dict] = field(default_factory=list)
    objects: list[dict] = field(default_factory=list)

    def object(self, oid: str, kind: str, **attributes) -> None:
        self.objects.append({"ocel:oid": oid, "ocel:type": kind, **attributes})

    def event(self, when: datetime, activity: str, links: dict[str, str], approver=None) -> None:
        self.events.append(
            {"when": when, "activity": activity, "links": links, "approver": approver}
        )

    def to_ocel(self) -> OCEL:
        self.events.sort(key=lambda e: (e["when"], e["links"]["order"]))  # stable for ties
        events, relations = [], []
        for number, event in enumerate(self.events, start=1):
            base = {
                "ocel:eid": f"EV-{number:06d}",
                "ocel:activity": event["activity"],
                "ocel:timestamp": pd.Timestamp(event["when"]),
            }
            events.append({**base, "approver": event["approver"]})
            relations += [
                {**base, "ocel:oid": oid, "ocel:type": kind, "ocel:qualifier": kind}
                for kind, oid in event["links"].items()
            ]
        return OCEL(
            events=pd.DataFrame(events),
            objects=pd.DataFrame(self.objects),
            relations=pd.DataFrame(relations),
        )


def simulate(
    seed: int,
    policy: Policy | None = None,
    fault: Fault | None = None,
    *,
    allowed: Fault | None = None,
    orders: int = 1500,
    period: int = 0,
    background: float = 0.01,
    noise: dict[ProblemKind, float] | None = None,
    side_effects: bool = False,
) -> OCEL:
    """Run one period.

    `allowed` behaves like a fault, but the notes on those invoices show it was agreed.
    `background` is the chance of each problem happening without a cause; `noise` overrides it for
    single problems.
    """
    policy = policy or Policy()
    env = simpy.Environment()
    log = _Recorder()
    patterns = [p for p in (fault, allowed) if p]
    chances = {kind: background for kind in PROBLEM_KINDS} | (noise or {})
    for supplier in SUPPLIERS:
        log.object(supplier.name, "supplier")
    run = f"{seed}:{period}"
    behind = _falling_behind(run, orders, policy) if side_effects else None
    for number in range(1, orders + 1):
        env.process(_order(env, log, run, period, number, policy, patterns, chances, behind))
    env.run()
    return log.to_ocel()


def workload(seed: int, policy: Policy, orders: int = 1500, period: int = 0) -> dict[str, int]:
    """How many orders each approver gets."""
    run = f"{seed}:{period}"
    given = Counter(_attributes(run, n, policy)[0]["approver"] for n in range(1, orders + 1))
    return dict(sorted(given.items()))


def _falling_behind(run: str, orders: int, policy: Policy) -> dict[str, float]:
    """Days of backlog that each approver gathers per day. 0 for everyone who can keep up."""
    before, now = (
        Counter(_attributes(run, n, p)[0]["approver"] for n in range(1, orders + 1))
        for p in (Policy(), policy)
    )
    return {who: max(0.0, now[who] / (SPARE * max(before[who], 1)) - 1) for who in now}


def _attributes(run: str, number: int, policy: Policy) -> tuple[dict[str, str], float]:
    """What an order is like, and its amount."""

    def rng(purpose: str) -> random.Random:
        return random.Random(f"{run}:{number}:{purpose}")

    supplier = rng("supplier").choices(SUPPLIERS, [s.weight for s in SUPPLIERS])[0]
    off_category = [c for c in CATEGORIES if c != supplier.main_category]
    amount = round(rng("amount").lognormvariate(8.0, 1.4), 2)
    band = amount_band(amount)
    approvers = policy.approvers[band]
    return {
        "supplier": supplier.name,
        "category": supplier.main_category
        if rng("on_category").random() < 0.8
        else rng("category").choice(off_category),
        "amount_band": band,
        "priority": "rush" if rng("priority").random() < supplier.rush_share else "standard",
        "channel": rng("channel").choices(CHANNELS, supplier.channel_weights)[0],
        "approver": approvers[int(rng("approver").random() * len(approvers))],
    }, amount


def _order(env, log, run, period, number, policy, patterns, chances, behind):
    """`behind` is None when rules have no side effects."""

    def rng(purpose: str) -> random.Random:
        return random.Random(f"{run}:{number}:{purpose}")

    def days(purpose: str, low: float, high: float) -> float:
        return rng(purpose).uniform(low, high)

    def now() -> datetime:
        moment = START + timedelta(days=period * PERIOD_DAYS + env.now)
        return moment.replace(microsecond=0)

    key = f"{period}{number:04d}"
    order_id = f"PO-{key}"

    attrs, amount = _attributes(run, number, policy)
    band, supplier = attrs["amount_band"], attrs["supplier"]

    def pattern_for(kind: ProblemKind) -> Fault | None:
        return next((p for p in patterns if p.kind == kind and p.cause.matches(attrs)), None)

    def happens(kind: ProblemKind) -> bool:
        pattern = pattern_for(kind)
        return rng(kind).random() < (pattern.strength if pattern else chances[kind])

    def written_note() -> str | None:
        for kind in PROBLEM_KINDS:
            pattern = pattern_for(kind)
            special = pattern and pattern.notes != "none" and happens(kind)
            if special and rng("has_pattern_note").random() < 0.8:
                return rng("pattern_note").choice(PATTERN_NOTES[pattern.notes][kind])
        return rng("note").choice(EVERYDAY) if rng("has_note").random() < 0.2 else None

    def in_scope(scopes) -> bool:
        return any(scope.matches(attrs) for scope in scopes)

    skips_receipt = happens("paid_before_receipt")
    needs_receipt = in_scope(policy.goods_receipt_required)
    must_wait = not skips_receipt or needs_receipt
    slow_approval = happens("late_payment")
    received = env.event()
    note = written_note()

    def goods(lead: float):
        yield env.timeout(lead)
        receipt_id = f"GR-{key}"
        log.object(receipt_id, "goods_receipt")
        log.event(now(), "Receive Goods", {"order": order_id, "goods_receipt": receipt_id})
        received.succeed()

    def invoice(copy: int, delay: float):
        yield env.timeout(delay)
        invoice_id = f"INV-{key}-{copy}"
        links = {"order": order_id, "invoice": invoice_id}
        log.object(
            invoice_id,
            "invoice",
            amount=amount,
            channel=attrs["channel"],
            reference=f"R-{key}",
            note=note,
            due_date=(now() + timedelta(days=PAYMENT_TERMS_DAYS)).isoformat(),
        )
        log.event(now(), "Receive Invoice", links)
        if copy == 1 and happens("duplicate_payment"):
            env.process(invoice(2, days("resend", 3, 10)))
        if copy > 1 and in_scope(policy.duplicate_check):
            yield env.timeout(days("block", 0.1, 1))
            log.event(now(), "Block Duplicate", links)
            return
        if behind is not None:
            if in_scope(policy.duplicate_check) and rng("held").random() < HELD:
                yield env.timeout(days("held_days", *HELD_DAYS))
                log.event(now(), "Check Invoice", links)
            backlog = behind[attrs["approver"]] * min(env.now, PERIOD_DAYS)
            if backlog:
                yield env.timeout(backlog)
        yield env.timeout(days(f"approve_invoice:{copy}", 1, 5))
        if slow_approval:
            yield env.timeout(days("slow_approval", 30, 50))
        log.event(now(), "Approve Invoice", links, approver=attrs["approver"])
        if must_wait:
            yield received
            if behind is not None and needs_receipt and rng("late_entry").random() < LATE_ENTRY:
                yield env.timeout(days("late_entry_days", *LATE_ENTRY_DAYS))
            yield env.timeout(days(f"pay:{copy}", 1, 6))
        else:
            yield env.timeout(days(f"pay:{copy}", 0.5, 2))
        payment_id = f"PAY-{key}-{copy}"
        log.object(payment_id, "payment", amount=amount)
        log.event(now(), "Pay Invoice", {**links, "payment": payment_id})

    yield env.timeout(days("create", 0, PERIOD_DAYS))
    log.object(
        order_id,
        "order",
        amount=amount,
        amount_band=band,
        category=attrs["category"],
        priority=attrs["priority"],
    )
    log.event(now(), "Create Order", {"order": order_id, "supplier": supplier})
    yield env.timeout(days("approve_order", 0.1, 1.5))
    log.event(now(), "Approve Order", {"order": order_id})
    yield env.timeout(days("send", 0.05, 0.5))
    log.event(now(), "Send Order", {"order": order_id, "supplier": supplier})

    lead = days("lead", 6, 14) if attrs["priority"] == "rush" else days("lead", 10, 24)
    # Billed up front when the receipt step is skipped, otherwise around delivery.
    invoice_delay = days("prebill", 0.5, 1.5) if skips_receipt else lead * days("bill", 0.6, 1.2)
    env.process(goods(lead))
    env.process(invoice(1, invoice_delay))
