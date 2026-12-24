"""The ERP as the agent loop sees it: observe, try a change on a copy, apply an approved one.

It knows the planted problem but never returns it. It keeps no state: the caller holds the
policy, so an interrupted run can continue after a restart.
"""

import hashlib
from functools import lru_cache

import pandas as pd
from pm4py.objects.ocel.obj import OCEL
from pydantic import BaseModel, ConfigDict

from autopilot.domain import PROBLEM_KINDS
from autopilot.mining.cases import build_cases
from autopilot.sim.erp import simulate
from autopilot.sim.policy import Policy, PolicyChange
from autopilot.sim.scenarios import Scenario


class ApprovalMissing(PermissionError):
    """No approval exists for this exact change."""


class Approval(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    change_id: str
    approved: bool
    comment: str = ""


def change_id(change: PolicyChange) -> str:
    """A fingerprint of the change, so an approval can't be used for a different one."""
    return hashlib.sha256(change.model_dump_json().encode()).hexdigest()[:12]


def measure(cases: pd.DataFrame) -> dict:
    return {
        "orders": len(cases),
        **{kind: int(cases[kind].sum()) for kind in PROBLEM_KINDS},
        "mean_days_to_pay": round(float(cases["days_to_pay"].mean()), 2),
    }


class ErpControl:
    def __init__(self, scenario: Scenario):
        self._scenario = scenario
        # The same policy and period always give the same log, so remembering it is safe.
        self._simulate = lru_cache(maxsize=8)(self._simulate_uncached)

    def _simulate_uncached(self, policy_json: str, period: int) -> tuple[OCEL, dict]:
        s = self._scenario
        policy = Policy.model_validate_json(policy_json)
        ocel = simulate(s.seed, policy, s.fault, period=period, background=s.background)
        return ocel, measure(build_cases(ocel))

    def observe(self, policy: Policy, period: int = 0) -> OCEL:
        return self._simulate(policy.model_dump_json(), period)[0]

    def measure(self, policy: Policy, period: int = 0) -> dict:
        return dict(self._simulate(policy.model_dump_json(), period)[1])

    def trial(self, policy: Policy, change: PolicyChange, period: int = 0) -> dict:
        """The same period with and without the change. Nothing is applied."""
        return {
            "before": self.measure(policy, period),
            "after": self.measure(policy.with_change(change), period),
        }

    def apply(self, policy: Policy, change: PolicyChange, approval: Approval | None) -> Policy:
        if approval is None or not approval.approved or approval.change_id != change_id(change):
            raise ApprovalMissing("This exact change has not been approved.")
        return policy.with_change(change)
