"""Checks an agent's claims against stored tool answers. Plain code, no language model."""

import re
from collections.abc import Iterable, Iterator, Mapping

from autopilot.agents.schemas import Finding

# A standalone number, optionally with a thousands separator, % or x. Skips IDs like PO-00001.
NUMBER = re.compile(r"(?<![\w.,-])(\d[\d,]*(?:\.\d+)?)\s?(%|x\b)?(?![\w-])")


def check_finding(finding: Finding, evidence: Mapping[str, dict]) -> list[str]:
    """Reasons to reject the finding. An empty list means it holds."""
    problems = []
    cited = {}
    names = _names(evidence)
    for claim in finding.claims:
        unknown = [i for i in claim.evidence_ids if i not in evidence]
        problems += [f"{i} does not exist. Cite an evidence_id you received." for i in unknown]
        answers = {i: evidence[i] for i in claim.evidence_ids if i in evidence}
        cited |= answers
        if answers:
            for match in _unsupported(_without(names, claim.statement), answers.values()):
                where = f"in {claim.statement!r} is not in {', '.join(answers)}"
                problems.append(f"{match.group(0).strip()} {where}. {_hint(match, evidence)}")
    for match in _unsupported(_without(names, finding.summary), cited.values()):
        problems.append(
            f"{match.group(0).strip()} in the summary is not in the evidence you cite. "
            f"{_hint(match, evidence)}"
        )

    comparisons = [a for a in cited.values() if a["tool"] == "compare_groups"]
    if finding.conclusion == "no_single_cause":
        if not comparisons:
            problems.append("Cite at least one compare_groups answer to show nothing stands out.")
    elif not any(_supports(a, finding) for a in comparisons):
        problems.append(
            f"No cited compare_groups answer shows {finding.problem} for exactly the cause "
            f"{finding.cause.as_dict()} with enough orders and beyond chance. Compare those "
            "dimensions and cite it. If luck can explain the group, it is not a cause."
        )
    if finding.conclusion != "no_single_cause":
        problems += _check_group(finding, evidence, cited)
    return problems


def unsupported_numbers(text: str, sources: Iterable[Mapping]) -> list[str]:
    """Numbers in a text that are in none of the sources. A fall of 1.5 days may be written
    without the minus."""
    known = [abs(value) for source in sources for value in _numbers(source)]
    found = [m for m in NUMBER.finditer(text) if not _is_known(m, known)]
    return [m.group(0).strip().rstrip(",") for m in found]


def _check_group(finding: Finding, evidence: Mapping[str, dict], cited: Mapping) -> list[str]:
    """Blaming or excusing a group needs a look inside it and at what people wrote about it."""
    group = {"problem": finding.problem, "where": finding.cause.as_dict()}
    done = [e for e in evidence.values() if e["args"] == group]
    problems = [
        f"Call {tool} with exactly {group} before you conclude."
        for tool in ("narrow_down", "read_notes")
        if not any(e["tool"] == tool for e in done)
    ]
    if finding.conclusion == "allowed" and not any(
        e["tool"] == "read_notes" and e["evidence_id"] in cited and e["data"]["notes"] for e in done
    ):
        problems.append("allowed is only possible if you cite notes of this group that show it.")
    return problems


def _supports(answer: dict, finding: Finding) -> bool:
    args = answer["args"]
    if args["problem"] != finding.problem:
        return False
    return any(
        {**args["where"], **{d: group[d] for d in args["dimensions"]}} == finding.cause.as_dict()
        and group["violations"] > 0
        and not group["small_sample"]
        and not group["could_be_chance"]
        for group in answer["data"]["groups"]
    )


def _names(evidence: Mapping[str, dict]) -> re.Pattern | None:
    """Names from the log that contain digits, such as "project 426" or the year "2018", and the
    limit in a person's own check, such as "14 days". They are not figures anyone calculated."""
    log = next((e["data"] for e in evidence.values() if e["tool"] == "describe_log"), {})
    values = [str(v) for group in log.get("dimensions", {}).values() for v in group]
    names = {n for n in [*values, *log.get("activities", {})] if re.search(r"\d", n)}
    # A long number at the end of a name is often used alone: "unit 65456", then only "65456".
    names |= {end[0] for n in names if (end := re.search(r"(?<![\w.,])\d{4,}$", n))}
    parts = [re.escape(n) for n in sorted(names, key=len, reverse=True)]
    for meaning in log.get("problems", {}).values():
        limits = re.findall(r"(\d+(?:\.\d+)?) (day|time)s?\b", meaning)
        parts += [rf"{re.escape(number)}[ -]{unit}s?" for number, unit in limits]
    return re.compile(rf"(?<![\w.,-])(?:{'|'.join(parts)})(?!\w)", re.I) if parts else None


def _without(names: re.Pattern | None, text: str) -> str:
    return names.sub(lambda m: " " * len(m[0]), text) if names else text


def _unsupported(text: str, answers) -> list[re.Match]:
    known = [value for answer in answers for value in _numbers(answer["data"])]
    return [m for m in NUMBER.finditer(text) if not _is_known(m, known)]


def _hint(match: re.Match, evidence: Mapping[str, dict]) -> str:
    places = [i for i, e in evidence.items() if _is_known(match, list(_numbers(e["data"])))]
    if places:
        return f"It appears in {', '.join(places[:4])}: cite the right one."
    return "It appears nowhere: do not calculate numbers yourself."


def _is_known(match: re.Match, known: list[float]) -> bool:
    digits = match.group(1).rstrip(",").replace(",", "")
    decimals = len(digits.partition(".")[2])
    wanted, percent = float(digits), match.group(2) == "%"
    # Half a unit in the last digit shown, so 64% matches 0.6429 but 65% does not.
    margin = 0.5 * 10**-decimals + 1e-9
    return any(abs(value * (100 if percent else 1) - wanted) <= margin for value in known)


def _numbers(value) -> Iterator[float]:
    if isinstance(value, bool):
        return
    if isinstance(value, Mapping) and isinstance(value.get("note"), str):
        for match in NUMBER.finditer(value["note"]):  # so that notes can be quoted
            yield float(match.group(1).rstrip(",").replace(",", ""))
    if isinstance(value, (int, float)):
        yield float(value)
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _numbers(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _numbers(item)
