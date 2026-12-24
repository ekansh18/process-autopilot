"""What a repair has to achieve, and the limits a person sets for it. Code checks both."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from autopilot.domain import DIMENSIONS, ProblemKind, Scope
from autopilot.sim.policy import Approver, Policy, PolicyChange, ReassignApprovers, _Frozen
from autopilot.sim.repair import Company, Rules

ENOUGH_REMOVED = 0.8  # share of the problem in the chosen group that has to go
MAX_EXTRA_DAYS = 1.0  # payments may take this much longer on average
# Of 1,500. Waiting for the goods makes a few payments late, even with a rule that fits.
LATE_BY_CHANCE = 5


class ApproverUnavailable(_Frozen):
    """An approver can't take on work, so no rule may name them."""

    type: Literal["approver_unavailable"] = "approver_unavailable"
    approver: Approver


class LeaveAlone(_Frozen):
    """No rule may apply to any order of this group. Fields left empty match anything, so
    {"priority": "rush", "channel": "email"} means only rush orders by email."""

    type: Literal["leave_alone"] = "leave_alone"
    group: Scope

    @model_validator(mode="after")
    def _names_a_group(self) -> "LeaveAlone":
        if not self.group.as_dict():
            raise ValueError("Name the group that has to be left alone.")
        return self


class MostInvoicesHeld(_Frozen):
    """At most this many invoices may be held for a check by hand in six months."""

    type: Literal["most_invoices_held"] = "most_invoices_held"
    invoices: int = Field(ge=0)


class MostAddedDays(_Frozen):
    """Payments in a group may take at most this many days longer on average. Leave the group
    empty for all orders. 0 means not longer than today."""

    type: Literal["most_added_days"] = "most_added_days"
    days: float = Field(ge=0)
    group: Scope = Scope()


Limit = Annotated[
    ApproverUnavailable | LeaveAlone | MostInvoicesHeld | MostAddedDays,
    Field(discriminator="type"),
]


class Task(_Frozen):
    """The problem and group a person wants to repair, and their limits."""

    problem: ProblemKind
    group: Scope
    limits: tuple[Limit, ...] = ()


def judge(company: Company, task: Task, rules: Rules, period: int = 0) -> dict:
    """What a set of rules does for the task: the problem in the group, every limit, and whether
    all of it is good enough."""
    before, after, held = company.compare(rules, period)

    def inside(group: Scope):
        rows = before.index == before.index  # everything
        for name, value in group.as_dict().items():
            rows &= before[name] == value
        return rows

    def added_days(rows) -> float:
        change = after.loc[rows, "days_to_pay"].mean() - before.loc[rows, "days_to_pay"].mean()
        return round(float(change), 2)

    def check(limit: Limit) -> tuple[bool, float]:
        """Whether the limit is kept, and what was found."""
        if isinstance(limit, ApproverUnavailable):
            named = any(
                isinstance(r, ReassignApprovers) and limit.approver in r.approvers for r in rules
            )
            return not named, int(named)
        if isinstance(limit, LeaveAlone):
            rows = inside(limit.group)
            touched = before.index[rows & _touched(rules, inside)]
            return not len(touched), len(touched)
        if isinstance(limit, MostInvoicesHeld):
            return len(held) <= limit.invoices, len(held)
        found = added_days(inside(limit.group))
        return found <= limit.days, found

    group = inside(task.group)
    had = int(before.loc[group, task.problem].sum())
    has = int(after.loc[group, task.problem].sum())
    late = [int(cases["late_payment"].sum()) for cases in (before, after)]
    extra = added_days(before.index == before.index)
    goals = {
        "removes_enough": had > 0 and 1 - has / had >= ENOUGH_REMOVED,
        "payments_not_much_later": extra <= MAX_EXTRA_DAYS,
        "no_more_late_payments": late[1] <= late[0] + LATE_BY_CHANCE,
    }
    limits = [
        {"limit": limit.model_dump(mode="json", exclude_none=True), "kept": kept, "found": found}
        for limit, (kept, found) in ((li, check(li)) for li in task.limits)
    ]
    return {
        "problem_in_group": {
            "before": had,
            "after": has,
            "removed_share": round(1 - has / had, 3) if had else 0.0,
        },
        "added_days_to_pay": extra,
        "late_payments": {"before": late[0], "after": late[1]},
        "goals": goals,
        "limits": limits,
        "good": all(goals.values()) and all(li["kept"] for li in limits),
    }


def situation(company: Company, task: Task) -> dict:
    """What the log says about the group before any rule: where its affected orders are, and how
    much work each approver has."""
    cases = company.compare(())[0]
    group = cases
    for name, value in task.group.as_dict().items():
        group = group[group[name] == value]
    inside = {
        name: {
            value: {"orders": len(part), "affected": int(part[task.problem].sum())}
            for value, part in group.groupby(name)
        }
        for name in DIMENSIONS
        if name not in task.group.as_dict()
    }
    work = cases.groupby(["amount_band", "approver"]).size()
    return {
        "orders": len(cases),
        "group": {"orders": len(group), "affected": int(group[task.problem].sum())},
        "inside_the_group": inside,
        "approvers_today": Policy().model_dump(mode="json")["approvers"],
        "orders_per_approver": {
            band: {who: int(n) for (b, who), n in work.items() if b == band}
            for band in Policy().approvers
        },
    }


def _touched(rules: Rules, inside):
    """Orders that any of the rules applies to."""
    parts = [inside(_scope(rule)) for rule in rules]
    result = parts[0]
    for part in parts[1:]:
        result = result | part
    return result


def _scope(rule: PolicyChange) -> Scope:
    if isinstance(rule, ReassignApprovers):
        return Scope(amount_band=rule.amount_band)
    return rule.scope
