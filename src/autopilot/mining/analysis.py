"""Questions agents can ask about the process. Every function returns plain JSON-ready data."""

from collections.abc import Mapping, Sequence

import pandas as pd
import pm4py
from pm4py.objects.ocel.obj import OCEL
from scipy.stats import binom

from autopilot.domain import PURCHASE_TO_PAY, Vocabulary

MIN_GROUP = 20  # below this, a high rate is likely to be chance
LUCK = 0.001  # strict, because an investigation looks at many groups
MAX_GROUPS = 12
MAX_FLOWS = 20
MAX_NOTES = 12
EXAMPLES = 5

Where = Mapping[str, str] | None


def select(
    cases: pd.DataFrame, where: Where = None, words: Vocabulary = PURCHASE_TO_PAY
) -> pd.DataFrame:
    """Orders matching every condition, e.g. {"supplier": "X", "priority": "rush"}."""
    chosen = pd.Series(True, index=cases.index)
    for dimension, value in (where or {}).items():
        _check(dimension, words.dimensions, "dimension")
        _check(value, values(cases, dimension), f"value for {dimension}")
        chosen &= cases[dimension] == value
    return cases[chosen]


def describe_log(ocel: OCEL, cases: pd.DataFrame) -> dict:
    times = ocel.events["ocel:timestamp"]
    return {
        "orders": len(cases),
        "events": len(ocel.events),
        "first_event": _time(times.min()),
        "last_event": _time(times.max()),
        "objects": counts(ocel.objects["ocel:type"]),
        "activities": counts(ocel.events["ocel:activity"]),
        "dimensions": {d: values(cases, d) for d in PURCHASE_TO_PAY.dimensions},
        "problems": dict(PURCHASE_TO_PAY.problems),
    }


def list_deviations(
    cases: pd.DataFrame, where: Where = None, words: Vocabulary = PURCHASE_TO_PAY
) -> dict:
    chosen = select(cases, where, words)
    has_amounts = "amount" in cases and pd.api.types.is_numeric_dtype(cases["amount"])
    problems = []
    for problem in words.problems:
        affected = chosen[chosen[problem]]
        problems.append(
            {
                "problem": problem,
                "orders": len(affected),
                "rate": _ratio(len(affected), len(chosen)),
                **({"amount": round(float(affected["amount"].sum()), 2)} if has_amounts else {}),
                "examples": sorted(affected.index)[:EXAMPLES],
            }
        )
    return {"orders": len(chosen), "problems": problems}


def compare_groups(
    cases: pd.DataFrame,
    problem: str,
    dimensions: Sequence[str],
    where: Where = None,
    words: Vocabulary = PURCHASE_TO_PAY,
) -> dict:
    """How often a problem happens per group. Lift 3.0 means three times the average rate.

    `expected` is the number of violations the group would have at the average rate.
    """
    _check(problem, tuple(words.problems), "problem")
    if len(dimensions) not in (1, 2) or len(set(dimensions)) != len(dimensions):
        raise ValueError("Give one or two different dimensions.")
    for dimension in dimensions:
        _check(dimension, words.dimensions, "dimension")

    chosen = select(cases, where, words)
    total = int(chosen[problem].sum())
    overall = total / len(chosen) if len(chosen) else 0
    grouped = chosen.groupby(list(dimensions))[problem].agg(["size", "sum"]).reset_index()
    groups = []
    for row in grouped.to_dict("records"):
        orders, violations = int(row["size"]), int(row["sum"])
        groups.append(
            {
                **{d: row[d] for d in dimensions},
                "orders": orders,
                "violations": violations,
                "rate": _ratio(violations, orders),
                "lift": round(violations / orders / overall, 2) if overall else 0,
                "expected": round(orders * overall, 1),
                "could_be_chance": chance(violations, orders, overall) > LUCK,
                "share_of_violations": _ratio(violations, total),
                "small_sample": orders < MIN_GROUP,
            }
        )
    groups.sort(key=lambda g: (g["small_sample"], -g["rate"], -g["orders"]))
    return {
        "problem": problem,
        "orders": len(chosen),
        "violations": total,
        "rate": _ratio(total, len(chosen)),
        "groups": groups[:MAX_GROUPS],
        "groups_not_shown": max(0, len(groups) - MAX_GROUPS),
    }


def chance(violations: int, orders: int, average: float) -> float:
    """How likely at least this many violations are if the group is just average."""
    return float(binom.sf(violations - 1, orders, average))


def narrow_down(
    cases: pd.DataFrame, problem: str, where: Where, words: Vocabulary = PURCHASE_TO_PAY
) -> dict:
    """Within one group, compare every dimension not used yet, all at once."""
    _check(problem, tuple(words.problems), "problem")
    if not where:
        raise ValueError("Give the group to look into, for example a supplier.")
    chosen = select(cases, where, words)
    violations = int(chosen[problem].sum())
    within = {}
    for dimension in words.dimensions:
        if dimension in where:
            continue
        groups = compare_groups(cases, problem, [dimension], where, words)["groups"]
        within[dimension] = [
            {"value": g[dimension]}
            | {k: g[k] for k in ("orders", "violations", "rate", "could_be_chance", "small_sample")}
            for g in groups
        ]
    return {
        "problem": problem,
        "orders": len(chosen),
        "violations": violations,
        "rate": _ratio(violations, len(chosen)),
        "within_group": within,
    }


def read_notes(
    cases: pd.DataFrame,
    problem: str,
    where: Where = None,
    words: Vocabulary = PURCHASE_TO_PAY,
) -> dict:
    """What people wrote on the invoices of orders showing this problem, most frequent first."""
    _check(problem, tuple(words.problems), "problem")
    chosen = select(cases, where, words)
    affected = chosen[chosen[problem]]
    found = sorted(counts(affected["note"].dropna()).items(), key=lambda item: -item[1])
    return {
        "problem": problem,
        "orders": len(affected),
        "orders_with_note": sum(count for _, count in found),
        "notes": [{"note": note, "orders": count} for note, count in found[:MAX_NOTES]],
        "notes_not_shown": max(0, len(found) - MAX_NOTES),
    }


def process_map(ocel: OCEL, cases: pd.DataFrame, where: Where = None) -> dict:
    """Which activity directly follows which, per order, with counts and median waiting time."""
    chosen = select(cases, where)
    if chosen.empty:
        return {"orders": 0, "activities": [], "flows": [], "flows_not_shown": 0}
    flat = pm4py.ocel_flattening(ocel, "order")
    return flow_map(flat[flat["case:concept:name"].isin(chosen.index)], len(chosen))


def flow_map(flat: pd.DataFrame, orders: int) -> dict:
    followed, _, _ = pm4py.discover_dfg(flat)
    waits, _, _ = pm4py.discover_performance_dfg(flat, perf_aggregation_key="median")
    flows = [
        {
            "from": source,
            "to": target,
            "count": int(count),
            "median_days": round(float(_median(waits[source, target])) / 86_400, 1),
        }
        for (source, target), count in followed.items()
    ]
    flows.sort(key=lambda f: (-f["count"], f["from"], f["to"]))
    return {
        "orders": orders,
        "activities": [
            {"activity": a, "count": c} for a, c in counts(flat["concept:name"]).items()
        ],
        "flows": flows[:MAX_FLOWS],
        "flows_not_shown": max(0, len(flows) - MAX_FLOWS),
    }


def case_timeline(ocel: OCEL, order_id: str) -> dict:
    links = ocel.relations
    is_order = (links["ocel:type"] == "order") & (links["ocel:oid"] == order_id)
    event_ids = links.loc[is_order, "ocel:eid"]
    if event_ids.empty:
        raise ValueError(f"Unknown order {order_id!r}. Order IDs look like PO-00001.")
    related = links[links["ocel:eid"].isin(event_ids)]
    events = ocel.events[ocel.events["ocel:eid"].isin(event_ids)]
    events = events.sort_values("ocel:timestamp", kind="stable")
    invoices = ocel.objects[
        ocel.objects["ocel:oid"].isin(related.loc[related["ocel:type"] == "invoice", "ocel:oid"])
    ]
    return {
        "order": order_id,
        "events": [
            {
                "time": _time(event["ocel:timestamp"]),
                "activity": event["ocel:activity"],
                "objects": sorted(
                    set(related.loc[related["ocel:eid"] == event["ocel:eid"], "ocel:oid"])
                    - {order_id}
                ),
                **({"approver": event["approver"]} if pd.notna(event["approver"]) else {}),
            }
            for event in events.to_dict("records")
        ],
        "invoices": [
            {
                "invoice": invoice["ocel:oid"],
                "reference": invoice["reference"],
                "due": _time(pd.Timestamp(invoice["due_date"])),
                **({"note": invoice["note"]} if pd.notna(invoice.get("note")) else {}),
            }
            for invoice in invoices.to_dict("records")
        ],
    }


def _check(value: str, allowed: Sequence[str], what: str) -> None:
    if value not in allowed:
        raise ValueError(f"Unknown {what} {value!r}. Allowed: {', '.join(allowed)}.")


def values(cases: pd.DataFrame, dimension: str) -> list[str]:
    return sorted(cases[dimension].dropna().unique().tolist())


def counts(column: pd.Series) -> dict[str, int]:
    return {str(k): int(v) for k, v in column.value_counts().sort_index().items()}


def _ratio(part: int, whole: int) -> float:
    return round(part / whole, 4) if whole else 0.0


def _median(value) -> float:
    return value["median"] if isinstance(value, dict) else value


def _time(moment: pd.Timestamp) -> str:
    return moment.strftime("%Y-%m-%d %H:%M")
