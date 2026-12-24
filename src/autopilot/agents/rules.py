"""A stand-in without any AI: fixed rules behind the same interface as a language model.

It lets the whole loop run offline. It is also a baseline: it checks all three problems,
compares every pair of dimensions for the most suspicious one, and picks the most unusual group. A
language model has to beat it to be worth using. It can't read notes.
"""

import json
import math
import re
from itertools import combinations

from langchain_core.messages import AIMessage, ToolMessage

from autopilot.domain import PURCHASE_TO_PAY, Vocabulary

UNUSUAL = 8.0  # standard deviations above the average rate


class RulesModel:
    name = "rules (no AI)"

    def __init__(self, words: Vocabulary = PURCHASE_TO_PAY):
        self._problems, self._dimensions = tuple(words.problems), words.dimensions

    async def ask(self, messages, tools, must_use=None) -> AIMessage:
        offered = {t["function"]["name"] for t in tools}
        if "submit_verdict" in offered:
            return _calls(("submit_verdict", {"agrees": True, "reason": "Rules do not judge."}))
        if "require_goods_receipt" in offered:
            return self._design(messages[-1].content)
        return self._investigate(messages)

    def _investigate(self, messages) -> AIMessage:
        answers = [json.loads(m.content) for m in messages if isinstance(m, ToolMessage)
                   and m.content.startswith("{")]  # fmt: skip
        compared = [a for a in answers if a.get("tool") == "compare_groups"]
        single = [a for a in compared if len(a["args"]["dimensions"]) == 1]
        if not single:
            return _calls(*(_compare(p, [d]) for p in self._problems for d in self._dimensions))
        pairs = list(combinations(self._dimensions, 2))
        if len(single) == len(compared) and pairs:
            _, _, best = _most_unusual(single)
            return _calls(*(_compare(best["args"]["problem"], list(p)) for p in pairs))
        score, group, answer = _most_unusual(compared)
        problem = answer["args"]["problem"]
        cause = {d: group[d] for d in answer["args"]["dimensions"]}
        if score >= UNUSUAL and not any(a.get("tool") == "read_notes" for a in answers):
            # Required by the evidence check. These rules can't understand the notes.
            where = {"problem": problem, "where": cause}
            return _calls(("read_notes", where), ("narrow_down", where))
        fact = f"{group['violations']} of {group['orders']} orders in the most unusual group."
        finding = {
            "conclusion": "no_single_cause",
            "summary": "No group of orders stands out.",
            "claims": [{"statement": fact, "evidence_ids": [answer["evidence_id"]]}],
        }
        if score >= UNUSUAL:
            finding |= {
                "conclusion": "root_cause",
                "problem": problem,
                "cause": cause,
                "summary": f"The problem is concentrated in {', '.join(cause.values())}.",
            }
        return _calls(("submit_finding", finding))

    def _design(self, text: str) -> AIMessage:
        finding, policy = _read(text, "finding"), _read(text, "policy")
        cause, reason = finding["cause"], "This targets the group where the problem occurs."
        if finding["problem"] == "paid_before_receipt":
            return _calls(("require_goods_receipt", {"scope": cause, "rationale": reason}))
        if finding["problem"] == "duplicate_payment":
            return _calls(("enable_duplicate_check", {"scope": cause, "rationale": reason}))
        band = cause.get("amount_band", "high")
        others = [a for a in policy["approvers"][band] if a != cause.get("approver")]
        change = {"amount_band": band, "approvers": others, "rationale": reason}
        return _calls(("reassign_approvers", change))


def _compare(problem: str, dimensions: list[str]) -> tuple[str, dict]:
    return "compare_groups", {"problem": problem, "dimensions": dimensions}


def _most_unusual(answers: list[dict]) -> tuple[float, dict, dict]:
    return max(
        ((_unusual(g, a["data"]["rate"]), g, a) for a in answers for g in a["data"]["groups"]),
        key=lambda item: item[0],
    )


def _unusual(group: dict, average: float) -> float:
    if group["small_sample"] or not 0 < average < 1:
        return 0.0
    expected = group["orders"] * average
    return (group["violations"] - expected) / math.sqrt(expected * (1 - average))


def _read(text: str, name: str) -> dict:
    return json.loads(re.search(rf"<{name}>\n(.*?)\n</{name}>", text, re.S).group(1))


def _calls(*calls: tuple[str, dict]) -> AIMessage:
    return AIMessage(
        "", tool_calls=[{"name": n, "args": a, "id": f"call-{i}"} for i, (n, a) in enumerate(calls)]
    )
