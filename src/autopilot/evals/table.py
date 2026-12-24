"""Results as a Markdown table. Counts, not percentages: the numbers are small."""

COLUMNS = (
    "System", "Correct diagnosis", "Right problem", "Fix works",
    "False alarms", "Requests per run", "Seconds per run", "Claims sent back",
)  # fmt: skip


def table(results: dict[str, list[dict]], expected: int) -> str:
    lines = [f"| {' | '.join(COLUMNS)} |", "|" + "---|" * len(COLUMNS)]
    notes = []
    for name, rows in results.items():
        if not rows:
            continue
        clean = [r for r in rows if r["right_problem"] is None]
        cells = (
            name,
            _count(rows, "correct"),
            _count(rows, "right_problem"),
            _count(rows, "fix_works"),
            f"{sum(r['false_alarm'] for r in clean)} of {len(clean)}",
            f"{sum(r['requests'] for r in rows) / len(rows):.1f}",
            f"{sum(r['seconds'] for r in rows) / len(rows):.0f}",
            str(sum(r["rejected_claims"] for r in rows)),
        )
        lines.append(f"| {' | '.join(cells)} |")
        if len(rows) < expected:
            notes.append(f"{name}: {len(rows)} of {expected} scenarios finished.")
    return "\n".join([*lines, *([""] + notes if notes else [])])


def _count(rows: list[dict], key: str) -> str:
    judged = [r[key] for r in rows if r[key] is not None]
    return f"{sum(judged)} of {len(judged)}" if judged else "n/a"
