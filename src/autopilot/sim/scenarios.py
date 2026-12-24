"""Scenarios with known answers. Hidden from agents, like `faults`.

DEV_SCENARIOS are for building and tuning. HELD_BACK_SCENARIOS are only for the published score:
do not look at how the agents do on them and then change prompts, limits or scenarios.
"""

from pydantic import BaseModel, ConfigDict

from autopilot.domain import Scope
from autopilot.sim.faults import Fault


class Scenario(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    seed: int
    fault: Fault | None = None
    background: float = 0.01


def _fault(kind, strength, **cause) -> Fault:
    return Fault(kind=kind, cause=Scope(**cause), strength=strength)


_DEV = (
    Scenario(
        id="s01",
        seed=101,
        fault=_fault("paid_before_receipt", 0.7, supplier="Nordwind Metall", priority="rush"),
    ),
    Scenario(
        id="s02",
        seed=102,
        fault=_fault("duplicate_payment", 0.5, supplier="Kestrel Packaging", channel="email"),
    ),
    Scenario(
        id="s03",
        seed=103,
        fault=_fault("late_payment", 0.6, approver="Approver B", amount_band="high"),
    ),
    Scenario(id="s04", seed=104),
    Scenario(
        id="s05",
        seed=105,
        fault=_fault("paid_before_receipt", 0.6, supplier="Alder & Finch", channel="email"),
    ),
    Scenario(
        id="s06",
        seed=106,
        fault=_fault("duplicate_payment", 0.5, supplier="Lumen Components", channel="email"),
    ),
    Scenario(
        id="s07",
        seed=107,
        fault=_fault("late_payment", 0.5, approver="Approver C", amount_band="mid"),
    ),
    # Raised everywhere with no cause: the right answer is "no single root cause".
    Scenario(id="s08", seed=108, background=0.03),
)

_HELD_BACK = (
    Scenario(
        id="h01",
        seed=201,
        fault=_fault("paid_before_receipt", 0.6, supplier="Lumen Components", priority="rush"),
    ),
    Scenario(
        id="h02",
        seed=202,
        fault=_fault("paid_before_receipt", 0.5, category="Maintenance", channel="portal"),
    ),
    Scenario(
        id="h03",
        seed=203,
        fault=_fault("paid_before_receipt", 0.4, supplier="Brightwater Supply"),
    ),
    Scenario(
        id="h04",
        seed=204,
        fault=_fault("duplicate_payment", 0.5, supplier="Alder & Finch", channel="portal"),
    ),
    Scenario(
        id="h05",
        seed=205,
        fault=_fault("duplicate_payment", 0.4, channel="edi", amount_band="high"),
    ),
    Scenario(
        id="h06",
        seed=206,
        fault=_fault("duplicate_payment", 0.35, supplier="Tarn Industrial"),
    ),
    Scenario(
        id="h07",
        seed=207,
        fault=_fault("late_payment", 0.5, approver="Approver A", amount_band="low"),
    ),
    Scenario(
        id="h08",
        seed=208,
        fault=_fault("late_payment", 0.6, approver="Approver C", amount_band="high"),
    ),
    Scenario(
        id="h09",
        seed=209,
        fault=_fault("late_payment", 0.45, approver="Approver B", amount_band="mid"),
    ),
    Scenario(id="h10", seed=210),
    Scenario(id="h11", seed=211, background=0.03),
    Scenario(id="h12", seed=212, background=0.02),
)

DEV_SCENARIOS: dict[str, Scenario] = {s.id: s for s in _DEV}
HELD_BACK_SCENARIOS: dict[str, Scenario] = {s.id: s for s in _HELD_BACK}
