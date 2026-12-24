"""What an analyst takes away: a short report, and the list of affected cases."""

import pandas as pd

from autopilot.api.workspaces import Workspace
from autopilot.mining import analysis
from autopilot.mining.standout import SURE, group_facts, stands_out

NAMES = {
    "paid_before_receipt": "Paid before the goods arrived",
    "duplicate_payment": "Paid twice",
    "late_payment": "Paid late",
    "off_model": "Did not follow the model",
    "repeated_step": "Repeated a step",
    "slow_case": "Took over twice the usual time",
}
FORMULA = ("=", "+", "-", "@", "\t", "\r")


def markdown(space: Workspace, problem: str, where: dict[str, str]) -> str:
    log = space.log
    facts, words = log.describe(), log.words
    found = stands_out(log.cases, problem, words)
    title = space.checks[problem].title() if problem in space.checks else NAMES[problem]
    lines = [
        f"# {_plain(title)}",
        "",
        f"Log: {_plain(space.name)}, {facts['orders']:,} cases, {facts['events']:,} steps, "
        f"{facts['first_event'][:10]} to {facts['last_event'][:10]}.",
        "",
        f"**The problem:** {_plain(words.problems[problem])} "
        f"{found['violations']:,} of {found['orders']:,} cases ({_share(found['violations'], found['orders'])}).",
        "",
    ]
    if where:
        lines += _group(space, problem, where)
    lines += ["## Groups that stand out", ""]
    if found["found"]:
        lines += ["| Group | Affected | Cases | Share | All other cases |", "|---|---:|---:|---:|---:|"]
        lines += [
            f"| {_named(g['group'])} | {g['violations']:,} | {g['orders']:,} | {g['rate']:.1%} "
            f"| {g['others_rate']:.1%} |"
            for g in found["found"]
        ]
    else:
        lines.append("None. The problem is spread across the log, as chance would do it.")
    lines += [
        "",
        "## How this was found",
        "",
        f"- Compared by {', '.join(d.replace('_', ' ') for d in words.dimensions)}, one and two at a "
        f"time: {found['groups_compared']:,} groups with at least {analysis.MIN_GROUP} cases.",
        f"- A group is listed only if chance is very unlikely to explain it (below {SURE:.0%} for all "
        "groups together).",
        "- After one group was found, its cases were set aside and the rest was searched again.",
        "",
        "## Keep in mind",
        "",
        "- This shows where the problem happens, not why. Ask the people who do the work.",
        "- Only attributes in the log can be found. The real reason may not be recorded in it.",
    ]
    if space.kind != "upload":
        lines.append("- The data of this example is made up.")
    return "\n".join(lines) + "\n"


def _group(space: Workspace, problem: str, where: dict[str, str]) -> list[str]:
    log = space.log
    g = group_facts(log.cases, problem, where, log.words)
    lines = [
        f"## {_named(where)}",
        "",
        f"- {g['violations']:,} of {g['orders']:,} cases are affected ({g['rate']:.1%}). "
        f"In all other cases it is {g['others_rate']:.1%}.",
        f"- The group holds {g['share_of_violations']:.0%} of all affected cases.",
    ]
    if g["small_sample"]:
        lines.append("- The group is small, so this can easily be chance.")
    elif g["could_be_chance"]:
        lines.append("- Chance could explain this difference.")
    else:
        lines.append(
            f"- If it were like the other cases, about {g['fewer_if_like_others']:,} fewer cases "
            "would be affected. This is an estimate, not a forecast."
        )
    notes = analysis.read_notes(log.cases, problem, where, log.words)
    if notes["notes"]:
        lines += ["", f"Notes on {notes['orders_with_note']:,} of the affected cases:", ""]
        lines += [f"- {n['orders']}× “{_plain(n['note'])}”" for n in notes["notes"]]
    return [*lines, ""]


def csv(space: Workspace, problem: str, where: dict[str, str]) -> str:
    """The affected cases. Text that a spreadsheet would run as a formula is kept as text."""
    log = space.log
    cases = space.cases(problem, where)
    columns = ["started", "days", *log.words.dimensions]
    if "amount" in cases and "amount" not in columns:
        columns.append("amount")
    table = cases[[*columns, "note"]].rename_axis("case").reset_index()
    table["started"] = table["started"].dt.strftime("%Y-%m-%d %H:%M")
    table["days"] = table["days"].round(2)
    for column in table.columns:
        if not pd.api.types.is_numeric_dtype(table[column]):
            table[column] = table[column].map(_safe)
    return table.rename(columns=_safe).to_csv(index=False)


def _safe(value):
    return f"'{value}" if isinstance(value, str) and value.startswith(FORMULA) else value


def _named(where: dict[str, str]) -> str:
    return ", ".join(f"{_plain(k.replace('_', ' '))}: {_plain(v)}" for k, v in where.items())


def _share(part: int, whole: int) -> str:
    return f"{part / whole:.1%}" if whole else "0%"


def _plain(text: str) -> str:
    """Names from the log, without characters that would change the report's layout."""
    text = " ".join(str(text).split())
    for sign in "\\`*_[]<>|#":
        text = text.replace(sign, f"\\{sign}")
    return text
