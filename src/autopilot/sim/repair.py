"""Testing sets of rules on the simulated company, including what they cost honest orders.

Unlike `ErpControl`, which belongs to the scored agents, rules have side effects here. A set can
be applied only if exactly that set was tested and approved.
"""

import hashlib
import json
from collections.abc import Collection, Sequence
from functools import lru_cache

import pandas as pd
from pydantic import TypeAdapter

from autopilot.domain import DIMENSIONS, PROBLEM_KINDS
from autopilot.mining.cases import build_cases
from autopilot.sim.control import Approval, ApprovalMissing
from autopilot.sim.erp import workload
from autopilot.sim.policy import Policy, PolicyChange, ReassignApprovers
from autopilot.sim.scenarios import Scenario

MAX_RULES = 3
SLOWED = 0.5  # days; an order paid this much later was slowed down

Rules = tuple[PolicyChange, ...]
RULES = TypeAdapter(Rules)


def check_rules(rules: Sequence[PolicyChange], known: dict[str, list[str]]) -> Rules:
    """The set in a fixed order, or an explanation why it makes no sense. `known` lists the
    values each attribute has in the log."""
    if not 1 <= len(rules) <= MAX_RULES:
        raise ValueError(f"A set has between 1 and {MAX_RULES} rules.")
    bands = [r.amount_band for r in rules if isinstance(r, ReassignApprovers)]
    if len(set(bands)) < len(bands):
        raise ValueError("Two rules name approvers for the same amounts. Keep one of them.")
    for rule in rules:
        if isinstance(rule, ReassignApprovers):
            if len(set(rule.approvers)) < len(rule.approvers):
                raise ValueError("An approver is named twice.")
            continue
        for name, value in rule.scope.as_dict().items():
            if value not in known[name]:
                raise ValueError(f"Unknown value for {name}: {value!r}.")
    tidy = [
        r.model_copy(update={"approvers": tuple(sorted(r.approvers))})
        if isinstance(r, ReassignApprovers)
        else r
        for r in rules
    ]
    different = {r.model_dump_json(): r for r in tidy}
    return tuple(different[text] for text in sorted(different))


def rules_id(rules: Rules) -> str:
    """A fingerprint of the set, so an approval can't be used for a different one."""
    text = json.dumps([r.model_dump(mode="json") for r in rules], sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:12]


def with_rules(rules: Rules, policy: Policy | None = None) -> Policy:
    policy = policy or Policy()
    for rule in rules:
        policy = policy.with_change(rule)
    return policy


class Company:
    """The simulated company as someone testing rules sees it. It never tells what is planted."""

    def __init__(self, scenario: Scenario):
        self._scenario = scenario
        # The same rules and period always give the same log, so remembering it is safe.
        self._simulate = lru_cache(maxsize=32)(self._simulate_uncached)

    def _simulate_uncached(self, policy_json: str, period: int) -> tuple[pd.DataFrame, frozenset]:
        policy = Policy.model_validate_json(policy_json)
        ocel = self._scenario.simulate(policy, period, side_effects=True)
        checked = ocel.events.loc[ocel.events["ocel:activity"] == "Check Invoice", "ocel:eid"]
        links = ocel.relations
        held = links[links["ocel:eid"].isin(checked) & (links["ocel:type"] == "order")]
        return build_cases(ocel), frozenset(held["ocel:oid"])

    def known(self) -> dict[str, list[str]]:
        cases = self._cases((), 0)[0]
        return {d: sorted(cases[d].dropna().unique()) for d in DIMENSIONS}

    def _cases(self, rules: Rules, period: int) -> tuple[pd.DataFrame, frozenset]:
        return self._simulate(with_rules(rules).model_dump_json(), period)

    def compare(
        self, rules: Rules, period: int = 0
    ) -> tuple[pd.DataFrame, pd.DataFrame, frozenset]:
        """The cases without the rules, with them, and the orders whose invoice was held."""
        before, _ = self._cases((), period)
        after, held = self._cases(rules, period)
        return before, after, held

    def test(self, rules: Rules, period: int = 0) -> dict:
        """The same six months with and without the rules. Nothing is applied."""
        before, after, held = self.compare(rules, period)
        fine = ~before[list(PROBLEM_KINDS)].any(axis="columns")
        later = after["days_to_pay"] - before["days_to_pay"] > SLOWED
        work = [
            workload(self._scenario.seed, policy, period=period)
            for policy in (Policy(), with_rules(rules))
        ]
        return {
            "orders": len(before),
            "problems": {
                kind: {"before": int(before[kind].sum()), "after": int(after[kind].sum())}
                for kind in PROBLEM_KINDS
            },
            "days_to_pay": {
                "before": round(float(before["days_to_pay"].mean()), 2),
                "after": round(float(after["days_to_pay"].mean()), 2),
            },
            "honest_orders_slowed": int((fine & later).sum()),
            "invoices_held": len(held),
            "work": {
                who: {"before": count, "after": work[1].get(who, 0)}
                for who, count in work[0].items()
            },
        }

    def apply(self, rules: Rules, approval: Approval | None, tested: Collection[str]) -> Policy:
        """Refuses anything but a tested set with an approval for exactly that set."""
        name = rules_id(rules)
        if name not in tested:
            raise ApprovalMissing("Test these rules before they are applied.")
        if approval is None or not approval.approved or approval.change_id != name:
            raise ApprovalMissing("These exact rules have not been approved.")
        return with_rules(rules)
