"""Checks an agent's claims against stored tool answers. Plain code, no language model."""

import re
from collections.abc import Iterator, Mapping

from autopilot.agents.schemas import Finding

# A standalone number, optionally with a thousands separator, % or x. Skips IDs like PO-00001.
NUMBER = re.compile(r"(?<![\w.,-])(\d[\d,]*(?:\.\d+)?)\s?(%|x\b)?(?![\w-])")


def check_finding(finding: Finding, evidence: Mapping[str, dict]) -> list[str]:
    """Reasons to reject the finding. An empty list means it holds."""
    problems = []
    cited = {}
    for claim in finding.claims:
        answer = evidence.get(claim.evidence_id)
        if answer is None:
            problems.append(f"{claim.evidence_id} does not exist. Cite an evidence_id you received.")
            continue
        cited[claim.evidence_id] = answer
        for number in _unsupported(claim.statement, [answer]):
            problems.append(f"{number} in {claim.statement!r} is not in {claim.evidence_id}.")
    for number in _unsupported(finding.summary, cited.values()):
        problems.append(f"{number} in the summary is not in the evidence you cite.")

    comparisons = [a for a in cited.values() if a["tool"] == "compare_groups"]
    if finding.conclusion == "no_single_cause":
        if not comparisons:
            problems.append("Cite at least one compare_groups answer to show nothing stands out.")
    elif not any(_supports(a, finding) for a in comparisons):
        problems.append(
            f"No cited compare_groups answer shows {finding.problem} for exactly the cause "
            f"{finding.cause.as_dict()} with enough orders. Compare those dimensions and cite it."
        )
    if finding.conclusion != "no_single_cause":
        problems += _check_notes(finding, evidence, cited)
    return problems


def _check_notes(finding: Finding, evidence: Mapping[str, dict], cited: Mapping) -> list[str]:
    """Blaming or excusing a group both need a look at what people wrote about it."""
    group = {"problem": finding.problem, "where": finding.cause.as_dict()}
    read = [e for e in evidence.values() if e["tool"] == "read_notes" and e["args"] == group]
    if not read:
        return [f"Call read_notes with exactly {group} before you conclude."]
    if finding.conclusion == "allowed":
        if not any(e["evidence_id"] in cited and e["data"]["notes"] for e in read):
            return ["allowed is only possible if you cite notes of this group that show it."]
    return []


def _supports(answer: dict, finding: Finding) -> bool:
    args = answer["args"]
    if args["problem"] != finding.problem:
        return False
    return any(
        {**args["where"], **{d: group[d] for d in args["dimensions"]}} == finding.cause.as_dict()
        and group["violations"] > 0
        and not group["small_sample"]
        for group in answer["data"]["groups"]
    )


def _unsupported(text: str, answers) -> list[str]:
    known = [value for answer in answers for value in _numbers(answer["data"])]
    return [m.group(0).strip() for m in NUMBER.finditer(text) if not _is_known(m, known)]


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
