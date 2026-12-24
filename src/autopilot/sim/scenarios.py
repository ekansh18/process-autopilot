"""Development scenarios with known answers. Hidden from agents, like `faults`.

The 12 held-back scenarios are added in milestone 4 and are not used for tuning.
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

DEV_SCENARIOS: dict[str, Scenario] = {s.id: s for s in _DEV}
