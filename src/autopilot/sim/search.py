"""Finds rules by plain search, without a language model.

It lists the sets of rules that should work according to the log alone, best guess first, tests a
few of them, and keeps the best one that is good enough.
"""

from collections.abc import Callable, Iterator
from itertools import combinations, product

import numpy as np
import pandas as pd

from autopilot.domain import DIMENSIONS, Scope
from autopilot.sim.erp import SPARE
from autopilot.sim.limits import ENOUGH_REMOVED, ApproverUnavailable, LeaveAlone, Task, judge
from autopilot.sim.policy import (
    EnableDuplicateCheck,
    Policy,
    PolicyChange,
    ReassignApprovers,
    RequireGoodsReceipt,
)
from autopilot.sim.repair import MAX_RULES, Company, Rules, check_rules

MOST_SCOPES = 60  # groups that are combined with each other; more would only take longer


def obvious(task: Task) -> Rules:
    """The rule that follows directly from the problem and its group."""
    if task.problem == "paid_before_receipt":
        return (RequireGoodsReceipt(scope=task.group),)
    if task.problem == "duplicate_payment":
        return (EnableDuplicateCheck(scope=task.group),)
    band = task.group.amount_band or "high"
    today = Policy().approvers[band]
    others = tuple(a for a in today if a != task.group.approver)
    return (ReassignApprovers(amount_band=band, approvers=others or today),)


def search(
    company: Company,
    task: Task,
    most_tests: int = 8,
    on_test: Callable[[Rules], object] = lambda rules: None,
) -> tuple[Rules | None, int]:
    """The best set that is good enough, or None, and how many tests it took."""
    cases, known = company.compare(())[0], company.known()
    by_approver = task.problem == "late_payment"
    guesses = _approver_sets(cases, task) if by_approver else _scope_sets(cases, task)
    best, tests = None, 0
    for rules in guesses:
        if tests == most_tests:
            break
        rules = check_rules(rules, known)
        on_test(rules)
        result = judge(company, task, rules)
        tests += 1
        merit = (result["problem_in_group"]["removed_share"], -result["added_days_to_pay"])
        if result["good"] and (best is None or merit > best[0]):
            best = (merit, rules)
    return (best[1] if best else None), tests


def _approver_sets(cases: pd.DataFrame, task: Task) -> Iterator[Rules]:
    """Sets that take the group's approver out, those that overload nobody first."""
    band, slow = task.group.amount_band, task.group.approver
    everyone = sorted({a for names in Policy().approvers.values() for a in names})
    away = {li.approver for li in task.limits if isinstance(li, ApproverUnavailable)}
    alone = [li.group.amount_band for li in task.limits if isinstance(li, LeaveAlone)]
    free = [a for a in everyone if a not in away]
    today = cases.groupby(["amount_band", "approver"]).size()
    work = {b: {a: int(today.get((b, a), 0)) for a in everyone} for b in Policy().approvers}

    def choices(b: str) -> list[tuple[str, ...] | None]:
        """None leaves the band as it is."""
        if b in alone:
            return [None]
        names = [a for a in free if a != slow or band not in (b, None)]
        sets = [s for n in range(1, len(names) + 1) for s in combinations(names, n)]
        sets = [s for s in sets if s != Policy().approvers[b]]
        return sets if b == band else [None, *sets]

    ranked = []
    for picked in product(*(choices(b) for b in work)):
        rules = {b: names for b, names in zip(work, picked, strict=True) if names}
        if not rules or (band and band not in rules):
            continue
        after = dict.fromkeys(everyone, 0.0)
        for b, shares in work.items():
            for a in everyone:
                equal = sum(shares.values()) / len(rules[b]) if b in rules else 0
                after[a] += (equal if a in rules[b] else 0) if b in rules else shares[a]
        before = {a: max(1, sum(work[b][a] for b in work)) for a in everyone}
        overload = max(max(0.0, after[a] / (SPARE * before[a]) - 1) for a in everyone)
        ranked.append((round(overload, 2), len(rules), len(ranked), rules))
    for *_, rules in sorted(ranked, key=lambda r: r[:3]):
        yield tuple(ReassignApprovers(amount_band=b, approvers=n) for b, n in rules.items())


def _scope_sets(cases: pd.DataFrame, task: Task) -> Iterator[Rules]:
    """Sets that reach most of the affected cases in the group: few rules first."""
    group = task.group.as_dict()
    kind = type(obvious(task)[0])

    def rows(scope: dict[str, str]) -> np.ndarray:
        found = np.ones(len(cases), dtype=bool)
        for name, value in scope.items():
            found &= (cases[name] == value).to_numpy()
        return found

    alone = [rows(li.group.as_dict()) for li in task.limits if isinstance(li, LeaveAlone)]
    affected = rows(group) & cases[task.problem].to_numpy()
    open_ = [d for d in DIMENSIONS if d not in group and d != "approver"]
    values = {d: sorted(cases[d].dropna().unique()) for d in open_}
    scopes = [group, *({**group, d: v} for d in open_ for v in values[d])]
    scopes += [
        {**group, a: v, b: w}
        for a, b in combinations(open_, 2) for v in values[a] for w in values[b]
    ]  # fmt: skip
    usable = []
    for scope in scopes:
        found = rows(scope)
        if (found & affected).any() and not any((found & a).any() for a in alone):
            usable.append((scope, found & affected))
    usable = sorted(usable, key=lambda s: -s[1].sum())[:MOST_SCOPES]
    for size in range(1, MAX_RULES + 1):
        found = []
        for picked in combinations(usable, size):
            share = np.logical_or.reduce([r for _, r in picked]).sum() / max(affected.sum(), 1)
            if share >= ENOUGH_REMOVED:
                found.append((-share, len(found), [s for s, _ in picked]))
        for *_, chosen in sorted(found, key=lambda f: f[:2]):
            yield _rules(kind, chosen)


def _rules(kind: type[PolicyChange], scopes: list[dict[str, str]]) -> Rules:
    return tuple(kind(scope=Scope(**s)) for s in scopes)
