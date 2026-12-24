"""Which groups a problem is concentrated in, found by comparing all of them. No AI."""

from itertools import combinations

import numpy as np
import pandas as pd
from scipy.stats import binom

from autopilot.domain import Vocabulary
from autopilot.mining import analysis

SURE = 0.01  # chance of even one false alarm among all groups compared
MIN_LIFT = 1.25  # in a large log tiny differences are certain, but not worth anyone's time
MAX_FOUND = 3


def stands_out(cases: pd.DataFrame, problem: str, words: Vocabulary) -> dict:
    """Up to three groups that explain the problem, each defined by one or two attributes.

    After finding one, its cases are set aside and the rest is searched again. A group that only
    looked bad because it overlaps with the first one is then no longer unusual.
    """
    if problem not in words.problems:
        raise ValueError(f"Unknown problem {problem!r}.")
    rest, found, compared = cases, [], 0
    for _ in range(MAX_FOUND):
        best, count = _most_unusual(rest, problem, words.dimensions)
        compared = compared or count
        if best is None:
            break
        facts = group_facts(cases, problem, best, words)
        # It is shown against all other cases, so it has to be worse than them too.
        if facts["rate"] >= MIN_LIFT * facts["others_rate"]:
            found.append(facts)
        rest = rest[~_inside(rest, best)]
    return {
        "problem": problem,
        "orders": len(cases),
        "violations": int(cases[problem].sum()),
        "groups_compared": compared,
        "found": found,
    }


def group_facts(cases: pd.DataFrame, problem: str, where: dict[str, str], words: Vocabulary) -> dict:
    """One group against all other cases."""
    if problem not in words.problems:
        raise ValueError(f"Unknown problem {problem!r}.")
    group = analysis.select(cases, where, words)
    others = cases.drop(group.index)
    violations, elsewhere = int(group[problem].sum()), int(others[problem].sum())
    total = violations + elsewhere
    others_rate = elsewhere / len(others) if len(others) else 0.0
    average = total / len(cases) if len(cases) else 0.0
    return {
        "group": dict(where),
        "orders": len(group),
        "violations": violations,
        "rate": round(violations / len(group), 4) if len(group) else 0.0,
        "others": len(others),
        "others_violations": elsewhere,
        "others_rate": round(others_rate, 4),
        "share_of_violations": round(violations / total, 4) if total else 0.0,
        "could_be_chance": analysis.chance(violations, len(group), average) > analysis.LUCK,
        "small_sample": len(group) < analysis.MIN_GROUP,
        "fewer_if_like_others": max(0, round(violations - len(group) * others_rate)),
    }


def _inside(cases: pd.DataFrame, where: dict[str, str]) -> pd.Series:
    chosen = pd.Series(True, index=cases.index)
    for dimension, value in where.items():
        chosen &= cases[dimension] == value
    return chosen


def _most_unusual(
    cases: pd.DataFrame, problem: str, dimensions: tuple[str, ...]
) -> tuple[dict[str, str] | None, int]:
    average = cases[problem].mean() if len(cases) else 0.0
    if not 0 < average < 1:
        return None, 0
    tables = []
    for names in [*((d,) for d in dimensions), *combinations(dimensions, 2)]:
        counts = cases.groupby(list(names), observed=True)[problem].agg(["size", "sum"])
        counts = counts[counts["size"] >= analysis.MIN_GROUP]
        values = [key if isinstance(key, tuple) else (key,) for key in counts.index]
        groups = [dict(zip(names, value, strict=True)) for value in values]
        tables.append(counts.reset_index(drop=True).assign(group=groups))
    groups = pd.concat(tables, ignore_index=True) if tables else pd.DataFrame()
    if groups.empty:
        return None, 0
    size, bad = groups["size"].to_numpy(float), groups["sum"].to_numpy(float)
    luck = binom.sf(bad - 1, size, average)
    enough = (luck < SURE / len(groups)) & (bad / size >= MIN_LIFT * average)
    if not enough.any():
        return None, len(groups)
    unusual = (bad - size * average) / np.sqrt(size * average * (1 - average))
    return groups["group"][int(np.argmax(np.where(enough, unusual, -np.inf)))], len(groups)
