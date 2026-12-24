"""Cases for scoring repairs. Hidden from agents, like `sim.scenarios`.

Every case has a planted problem, limits in a person's own words, and the same limits as data. The
words are all an agent gets; the data is for the score. PRACTICE is for building and tuning.
HELD_BACK is only for the published score: do not look at how the agent does on it and then change
prompts, limits or cases.
"""

from pydantic import BaseModel, ConfigDict

from autopilot.domain import Scope
from autopilot.sim.faults import Fault
from autopilot.sim.limits import (
    ApproverUnavailable,
    LeaveAlone,
    Limit,
    MostAddedDays,
    MostInvoicesHeld,
    Task,
)
from autopilot.sim.policy import (
    EnableDuplicateCheck,
    PolicyChange,
    ReassignApprovers,
    RequireGoodsReceipt,
)
from autopilot.sim.scenarios import Scenario


class RepairCase(BaseModel):
    """`answer` is one set of rules that is good enough, not the only one. It is empty where no set
    is, so there "no good rule" is right."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    seed: int
    fault: Fault
    words: str = ""
    limits: tuple[Limit, ...] = ()
    answer: tuple[PolicyChange, ...] = ()

    @property
    def scenario(self) -> Scenario:
        return Scenario(id=self.id, seed=self.seed, fault=self.fault)

    @property
    def task(self) -> Task:
        return Task(problem=self.fault.kind, group=self.fault.cause, limits=self.limits)


def _fault(kind: str, strength: float, **cause: str) -> Fault:
    return Fault(kind=kind, cause=Scope(**cause), strength=strength)


def _away(name: str) -> ApproverUnavailable:
    return ApproverUnavailable(approver=f"Approver {name}")


def _alone(**group: str) -> LeaveAlone:
    return LeaveAlone(group=Scope(**group))


def _give(band: str, names: str) -> ReassignApprovers:
    return ReassignApprovers(amount_band=band, approvers=tuple(f"Approver {n}" for n in names))


def _receipt(**scope: str) -> RequireGoodsReceipt:
    return RequireGoodsReceipt(scope=Scope(**scope))


def _once(**scope: str) -> EnableDuplicateCheck:
    return EnableDuplicateCheck(scope=Scope(**scope))


PAID, TWICE, LATE = "paid_before_receipt", "duplicate_payment", "late_payment"

_PRACTICE = (
    RepairCase(
        id="p01",
        seed=301,
        fault=_fault(LATE, 0.6, approver="Approver B", amount_band="high"),
        answer=(_give("high", "ACD"),),
    ),
    RepairCase(
        id="p02",
        seed=302,
        fault=_fault(LATE, 0.6, approver="Approver B", amount_band="high"),
        words="Approver A goes on parental leave next week and D is leaving the company. Plan "
        "without them.",
        limits=(_away("A"), _away("D")),
    ),
    RepairCase(
        id="p03",
        seed=303,
        fault=_fault(LATE, 0.5, approver="Approver C", amount_band="mid"),
        words="Approver D is new and still learning. Give D nothing extra.",
        limits=(_away("D"),),
        answer=(_give("mid", "AB"), _give("low", "ABC")),
    ),
    RepairCase(
        id="p04",
        seed=304,
        fault=_fault(PAID, 0.6, supplier="Pinecrest Systems"),
        words="Rush orders that come in through the portal have to run exactly as they do today.",
        limits=(_alone(priority="rush", channel="portal"),),
        answer=(
            _receipt(supplier="Pinecrest Systems", priority="standard"),
            _receipt(supplier="Pinecrest Systems", channel="email"),
            _receipt(supplier="Pinecrest Systems", channel="edi"),
        ),
    ),
    RepairCase(
        id="p05",
        seed=305,
        fault=_fault(TWICE, 0.5, supplier="Lumen Components"),
        words="Accounting is short of people. They can check 5 invoices by hand in half a year,"
        " not more.",
        limits=(MostInvoicesHeld(invoices=5),),
    ),
    RepairCase(
        id="p06",
        seed=306,
        fault=_fault(TWICE, 0.5, supplier="Kestrel Packaging", channel="email"),
        words="Up to 40 invoices in six months can be checked by hand. Keep the suppliers "
        "happy, please.",
        limits=(MostInvoicesHeld(invoices=40),),
        answer=(_once(supplier="Kestrel Packaging", channel="email"),),
    ),
    RepairCase(
        id="p07",
        seed=307,
        fault=_fault(PAID, 0.6, supplier="Alder & Finch", channel="email"),
        words="We promised Alder & Finch that nothing changes for their orders until summer.",
        limits=(_alone(supplier="Alder & Finch"),),
    ),
    RepairCase(
        id="p08",
        seed=308,
        fault=_fault(LATE, 0.5, approver="Approver B", amount_band="low"),
        words="Mid-sized orders keep the approvers they have.",
        limits=(_alone(amount_band="mid"),),
        answer=(_give("low", "AC"), _give("high", "ABD")),
    ),
)

_HELD_BACK = (
    RepairCase(
        id="r01",
        seed=401,
        fault=_fault(LATE, 0.5, approver="Approver C", amount_band="high"),
        answer=(_give("high", "ABD"),),
    ),
    RepairCase(
        id="r02",
        seed=402,
        fault=_fault(LATE, 0.6, approver="Approver D", amount_band="high"),
        answer=(_give("high", "BC"),),
    ),
    RepairCase(
        id="r03",
        seed=403,
        fault=_fault(LATE, 0.5, approver="Approver A", amount_band="mid"),
        words="Approver D only helps out two days a week, so D can't take over anything.",
        limits=(_away("D"),),
        answer=(_give("mid", "BC"), _give("high", "A")),
    ),
    RepairCase(
        id="r04",
        seed=404,
        fault=_fault(LATE, 0.5, approver="Approver B", amount_band="mid"),
        words="Approver D already works overtime. No new tasks for D. And it should be fair to "
        "everyone.",
        limits=(_away("D"),),
        answer=(_give("mid", "AC"), _give("high", "B")),
    ),
    RepairCase(
        id="r05",
        seed=405,
        fault=_fault(LATE, 0.5, approver="Approver B", amount_band="low"),
        words="The auditors want the approval of orders of 10,000 or more to stay exactly as it"
        " is.",
        limits=(_alone(amount_band="high"),),
        answer=(_give("low", "AC"), _give("mid", "AB")),
    ),
    RepairCase(
        id="r06",
        seed=406,
        fault=_fault(LATE, 0.6, approver="Approver A", amount_band="low"),
        words="B is on long sick leave, we can't count on B. And only the approval of orders "
        "below 1,000 may change.",
        limits=(_away("B"), _alone(amount_band="mid"), _alone(amount_band="high")),
    ),
    RepairCase(
        id="r07",
        seed=407,
        fault=_fault(LATE, 0.5, approver="Approver C", amount_band="mid"),
        words="Neither Approver A nor Approver B can be given any approvals until the year-end "
        "closing is done.",
        limits=(_away("A"), _away("B")),
    ),
    RepairCase(
        id="r08",
        seed=408,
        fault=_fault(LATE, 0.6, approver="Approver B", amount_band="high"),
        words="On average, payments must not take longer than they do now.",
        limits=(MostAddedDays(days=0),),
        answer=(_give("high", "ACD"),),
    ),
    RepairCase(
        id="r09",
        seed=409,
        fault=_fault(PAID, 0.6, supplier="Orchard Tools"),
        words="Don't touch rush orders whose invoices come by email. The workshop depends on them.",
        limits=(_alone(priority="rush", channel="email"),),
        answer=(
            _receipt(supplier="Orchard Tools", priority="standard"),
            _receipt(supplier="Orchard Tools", channel="portal"),
            _receipt(supplier="Orchard Tools", channel="edi"),
        ),
    ),
    RepairCase(
        id="r10",
        seed=410,
        fault=_fault(PAID, 0.6, supplier="Brightwater Supply", channel="edi"),
        answer=(_receipt(supplier="Brightwater Supply", channel="edi"),),
    ),
    RepairCase(
        id="r11",
        seed=411,
        fault=_fault(PAID, 0.5, category="IT equipment", channel="portal"),
        words="Our contract with Lumen Components fixes how they are paid, so their orders are "
        "off limits.",
        limits=(_alone(supplier="Lumen Components"),),
    ),
    RepairCase(
        id="r12",
        seed=412,
        fault=_fault(PAID, 0.6, supplier="Kestrel Packaging", priority="rush"),
        words="Whatever you do, rush orders must not be paid later on average than today.",
        limits=(MostAddedDays(days=0, group=Scope(priority="rush")),),
    ),
    RepairCase(
        id="r13",
        seed=413,
        fault=_fault(TWICE, 0.4, supplier="Tarn Industrial"),
        words="Rush orders in the supplier portal are a pilot project. No new rules for those.",
        limits=(_alone(priority="rush", channel="portal"),),
        answer=(
            _once(supplier="Tarn Industrial", priority="standard"),
            _once(supplier="Tarn Industrial", channel="email"),
            _once(supplier="Tarn Industrial", channel="edi"),
        ),
    ),
    RepairCase(
        id="r14",
        seed=414,
        fault=_fault(TWICE, 0.5, supplier="Nordwind Metall", channel="email"),
        words="We have time to look at about 30 held invoices in half a year, no more. "
        "Purchasing would like less paperwork.",
        limits=(MostInvoicesHeld(invoices=30),),
        answer=(_once(supplier="Nordwind Metall", channel="email"),),
    ),
    RepairCase(
        id="r15",
        seed=415,
        fault=_fault(TWICE, 0.45, channel="edi", amount_band="high"),
        words="We are renegotiating with Orchard Tools. Until that is signed, none of their "
        "orders may be affected.",
        limits=(_alone(supplier="Orchard Tools"),),
    ),
    RepairCase(
        id="r16",
        seed=416,
        fault=_fault(TWICE, 0.5, supplier="Alder & Finch"),
        words="Rush orders sent through the portal stay as they are, and nobody can check more "
        "than 45 invoices by hand in six months.",
        limits=(_alone(priority="rush", channel="portal"), MostInvoicesHeld(invoices=45)),
        answer=(
            _once(supplier="Alder & Finch", priority="standard"),
            _once(supplier="Alder & Finch", channel="email"),
            _once(supplier="Alder & Finch", channel="edi"),
        ),
    ),
)

PRACTICE: dict[str, RepairCase] = {c.id: c for c in _PRACTICE}
HELD_BACK: dict[str, RepairCase] = {c.id: c for c in _HELD_BACK}
