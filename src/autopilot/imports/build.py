"""Turns a user's file into a log the agents can investigate."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pm4py
from pm4py.objects.ocel.obj import OCEL
from pydantic import BaseModel

from autopilot.domain import Vocabulary
from autopilot.imports.bpmn import check_against_model
from autopilot.imports.errors import CannotRead, ColumnsNeeded
from autopilot.imports.files import read_log, refuse_unsafe_xml
from autopilot.mining.analysis import MIN_GROUP
from autopilot.mining.logs import ACTIVITY, CASE, TIME, FlatLog, Log, OrderLog

MAX_EVENTS = 500_000
MAX_DIMENSIONS = 7  # more would not fit in the agents' limited number of questions
MAX_VALUES = 50
RARE = "(rare values)"
MIN_COMMON = 0.2  # share of cases that must have a common value, or the attribute is more like an ID
SLOW = 2  # times the median duration

NAMES = {  # usual column names, best first
    "case": (CASE, "case_id", "caseid", "case", "case id", "trace_id", "order_id", "order", "id"),
    "activity": (ACTIVITY, "activity", "event", "step", "task", "action", "event_name", "name"),
    "time": (TIME, "timestamp", "time", "datetime", "date", "start_time", "complete_time",
             "end_time", "completed_at", "created_at"),
}  # fmt: skip
NOTES = ("note", "notes", "comment", "comments")


@dataclass(frozen=True)
class Imported:
    log: Log
    warnings: tuple[str, ...]
    not_used: dict[str, str]  # attribute -> why it can't be compared
    comparable: tuple[str, ...] = ()  # all that could be compared, also beyond the limit
    object_types: tuple[str, ...] = ()


def import_log(
    path: Path,
    name: str,
    *,
    columns: dict[str, str] | None = None,
    object_type: str | None = None,
    model: Path | None = None,
) -> Imported:
    """Raises CannotRead with an explanation, or ColumnsNeeded if a person has to choose."""
    if model:
        refuse_unsafe_xml(model)
    table, object_types, warnings = read_log(path, name), (), []
    if isinstance(table, OCEL):
        if object_type is None and model is None and _is_purchase_to_pay(table):
            log = OrderLog(table)
            return Imported(log, (), {}, log.words.dimensions)
        table, object_types, chosen = _flatten(table, object_type)
        warnings.append(f"Each {chosen!r} object is one case.")
        columns = {"case": CASE, "activity": ACTIVITY, "time": TIME}
    events, dropped = _events(table, columns or {})
    warnings += dropped
    cases, comparable, not_used = _attributes(events)
    dimensions = comparable[:MAX_DIMENSIONS]
    problems, facts = _problems(events, cases, model)
    if not dimensions:
        warnings.append(
            "No attribute can be compared, so agents can't look for a cause. You still get the "
            "process map."
        )
    log = FlatLog(events[[CASE, ACTIVITY, TIME]], cases, Vocabulary(problems, dimensions), facts)
    return Imported(log, tuple(warnings), not_used, comparable, object_types)


# Object-centric logs


def _is_purchase_to_pay(ocel: OCEL) -> bool:
    """Does it have everything the purchase-to-pay checks need, under the same names?"""
    objects, events = ocel.objects, ocel.events
    return (
        {"order", "supplier", "invoice"} <= set(objects["ocel:type"])
        and {"Create Order", "Receive Goods", "Receive Invoice", "Approve Invoice", "Pay Invoice"}
        <= set(events["ocel:activity"])
        and {"amount", "amount_band", "category", "priority", "channel", "reference", "due_date"}
        <= set(objects.columns)
        and "approver" in events.columns
    )


def _flatten(ocel: OCEL, object_type: str | None) -> tuple[pd.DataFrame, tuple[str, ...], str]:
    sizes = ocel.relations.groupby("ocel:type")["ocel:oid"].agg(["size", "nunique"])
    if sizes.empty:
        raise CannotRead("No event in this log is linked to an object.")
    types = tuple(sorted(sizes.index))
    if object_type is not None and object_type not in types:
        raise CannotRead(f"Unknown object type {object_type!r}. Use one of: {', '.join(types)}.")
    # The type that goes through the most steps is usually the one people think of as the case.
    chosen = object_type or str((sizes["size"] / sizes["nunique"]).idxmax())
    flat = pm4py.ocel_flattening(ocel, chosen)
    flat.columns = [str(c).removeprefix("ocel:") if c == "ocel:eid" else c for c in flat.columns]
    own = ocel.objects[ocel.objects["ocel:type"] == chosen].drop(columns="ocel:type")
    own = own.dropna(axis="columns", how="all").set_index("ocel:oid").add_prefix("case:")
    new = [c for c in own.columns if c not in flat.columns]
    return flat.join(own[new], on=CASE), types, chosen


# One row per event


def _events(table: pd.DataFrame, chosen: dict[str, str]) -> tuple[pd.DataFrame, list[str]]:
    table = table.rename(columns=str)
    if table.columns.duplicated().any():
        raise CannotRead("Two columns have the same name.")
    use = _columns(table, chosen)
    if len(table) > MAX_EVENTS:
        raise CannotRead(f"The log has more than {MAX_EVENTS:,} events.")
    time, warnings = _times(table[use["time"]])
    core = {
        CASE: table[use["case"]].map(_text),
        ACTIVITY: table[use["activity"]].map(_text),
        TIME: time,
    }
    rest = table.drop(columns=[c for c in {*use.values(), *core} if c in table])
    events = pd.concat([pd.DataFrame(core), rest], axis="columns")
    complete = events[[CASE, ACTIVITY, TIME]].notna().all(axis="columns")
    if complete.mean() < 0.5:
        raise CannotRead(
            "More than half of the rows have no case, step or readable time. Check the columns."
        )
    if missing := int((~complete).sum()):
        warnings.append(f"{missing:,} rows without a case, step or readable time were left out.")
    # Steps at the same moment keep the order they have in the file.
    return events[complete].sort_values([CASE, TIME], kind="stable", ignore_index=True), warnings


def _columns(table: pd.DataFrame, chosen: dict[str, str]) -> dict[str, str]:
    plain = {c.strip().lower().replace("_", " "): c for c in reversed(table.columns)}
    use = {}
    for role, names in NAMES.items():
        picked = chosen.get(role)
        if picked and picked not in table.columns:
            raise CannotRead(f"There is no column called {picked!r}.")
        known = (plain.get(n.replace("_", " ")) for n in names)
        use[role] = picked or next((c for c in known if c), None)
    if None in use.values() or len(set(use.values())) < 3:
        raise ColumnsNeeded(list(table.columns), use)
    return use


def _text(value) -> str | None:
    if pd.isna(value):
        return None
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip() or None


def _times(column: pd.Series) -> tuple[pd.Series, list[str]]:
    if pd.api.types.is_datetime64_any_dtype(column):
        return pd.to_datetime(column, utc=True), []
    numbers = pd.to_numeric(column, errors="coerce")
    if numbers.notna().mean() > 0.9 and numbers.median() > 1e8:  # seconds since 1970
        unit = "ms" if numbers.median() > 1e11 else "s"
        return pd.to_datetime(numbers, unit=unit, utc=True, errors="coerce"), []
    text = column.astype("string").str.strip()
    iso = pd.to_datetime(text, format="ISO8601", utc=True, errors="coerce")
    if iso.notna().sum() >= 0.9 * text.notna().sum():
        return iso, []
    parts = text.str.extract(r"^(\d{1,2})[./-](\d{1,2})[./-]\d{2,4}").astype(float)
    month_first = bool((parts[1] > 12).any()) and not bool((parts[0] > 12).any())
    times = pd.to_datetime(text, format="mixed", dayfirst=not month_first, utc=True, errors="coerce")
    unclear = parts[0].notna().any() and not (parts > 12).any(axis=None)
    warning = "Dates like 03/04/2026 were read as day/month/year."
    return times, [warning] if unclear else []


# One row per case


def _attributes(events: pd.DataFrame) -> tuple[pd.DataFrame, tuple[str, ...], dict[str, str]]:
    by_case = events.groupby(CASE, sort=False)
    times = by_case[TIME]
    begun = times.min()
    cases = pd.DataFrame({"started": begun, "days": (times.max() - begun) / pd.Timedelta(days=1)})
    cases.index.name = "order"
    comparable, not_used = {}, {}
    cases["note"] = None
    for column in events.columns.drop([CASE, ACTIVITY, TIME]):
        shown = column.removeprefix("case:")
        if events[column].map(lambda v: isinstance(v, (list, dict, set, tuple))).any():
            not_used[shown] = "holds nested data"
            continue
        values = events[column].map(_text)
        per_case = values.groupby(events[CASE], sort=False)
        if shown.lower() in NOTES:
            cases["note"] = per_case.first()
            continue
        if (per_case.nunique() > 1).any():
            not_used[shown] = "changes within a case"
            continue
        first = per_case.first()
        reason, first = _grouped(first)
        if not reason and len(first) >= 5 * MIN_GROUP and _large_groups(first) < 2:
            reason = f"has fewer than two values with at least {MIN_GROUP} cases"
        twin = None if reason else _same_split(first, comparable)
        if twin:
            reason = f"splits the cases the same way as {twin}"
        if reason:
            not_used[shown] = reason
        else:
            comparable[_field_name(shown, comparable)] = first
    years = begun.dt.strftime("%Y")
    if _large_groups(years) > 1 and not _same_split(years, comparable):
        comparable[_field_name("started_year", comparable)] = years
    return cases.assign(**comparable), tuple(comparable), not_used


def _large_groups(values: pd.Series) -> int:
    """Smaller groups are never judged, because they can look bad by chance."""
    return int((values.value_counts() >= MIN_GROUP).sum())


def _same_split(values: pd.Series, taken: dict[str, pd.Series]) -> str | None:
    """An attribute that gives exactly the same groups, perhaps under other names. Comparing by
    both would only repeat every answer."""
    groups = pd.factorize(values)[0]
    return next((n for n, v in taken.items() if (pd.factorize(v)[0] == groups).all()), None)


def _grouped(values: pd.Series) -> tuple[str | None, pd.Series]:
    """Groups to compare, or the reason why there are none."""
    different = values.nunique()
    if different < 2:
        return "has only one value", values
    numbers = pd.to_numeric(values, errors="coerce")
    if different > 12 and numbers.notna().sum() == values.notna().sum():
        if different > 0.95 * len(values) and (numbers % 1 == 0).all() and _is_counter(numbers):
            return "looks like an ID", values
        bands = pd.qcut(numbers, 3, duplicates="drop")
        if len(bands.cat.categories) < 2:
            return "is nearly always the same number", values
        labels = {b: f"{b.left:g} to {b.right:g}" for b in bands.cat.categories}
        labels[bands.cat.categories[0]] = f"up to {bands.cat.categories[0].right:g}"
        labels[bands.cat.categories[-1]] = f"over {bands.cat.categories[-1].left:g}"
        return None, bands.map(labels).astype(object).where(numbers.notna(), "(none)")
    if different > MAX_VALUES or different > max(5, 0.5 * len(values)):
        # Departments or budgets: a few are common, many appear once. IDs have no common value.
        counts = values.value_counts()
        common = counts[counts >= MIN_GROUP].index[: MAX_VALUES - 1]
        if len(common) > 1 and counts[common].sum() >= MIN_COMMON * len(values):
            return None, values.fillna("(none)").where(values.isin(common) | values.isna(), RARE)
        return f"has too many different values ({different:,})", values
    return None, values.fillna("(none)").astype(object)


def _is_counter(numbers: pd.Series) -> bool:
    return numbers.max() - numbers.min() < 1.5 * len(numbers)


def _field_name(column: str, taken) -> str:
    """Agents name attributes in structured answers, so they must be simple, unique words."""
    words = "".join(c if c.isascii() and c.isalnum() else " " for c in column.lower()).split()
    name = "_".join(words)[:40] or "attribute"
    if name[0].isdigit() or hasattr(BaseModel, name) or name in _RESERVED or name.startswith("model_"):
        name = f"a_{name}"
    unique, number = name, 2
    while unique in taken:
        unique, number = f"{name}_{number}", number + 1
    return unique


_RESERVED = {"orders", "violations", "rate", "lift", "expected", "note", "days", "started", "as_dict",
             "could_be_chance", "share_of_violations", "small_sample", "size", "sum",
             "repeated_step", "slow_case", "off_model"}  # fmt: skip


# What can go wrong


def _problems(
    events: pd.DataFrame, cases: pd.DataFrame, model: Path | None
) -> tuple[dict[str, str], dict]:
    problems, facts = {}, {}
    if model:
        check = check_against_model(events, model)
        cases["off_model"] = cases.index.isin(check.off_model)
        problems["off_model"] = "The case did not follow the BPMN model."
        facts["model"] = {
            "cases_that_follow_it": int((~cases["off_model"]).sum()),
            "steps_only_in_the_log": list(check.only_in_log),
            "steps_only_in_the_model": list(check.only_in_model),
        }
    repeated = events.duplicated([CASE, ACTIVITY])
    cases["repeated_step"] = cases.index.isin(events.loc[repeated, CASE])
    problems["repeated_step"] = "The same step happened more than once."
    limit = SLOW * cases["days"].median()
    cases["slow_case"] = cases["days"] > limit if limit > 0 else False
    problems["slow_case"] = f"The case took more than {SLOW} times the median duration."
    return problems, facts
