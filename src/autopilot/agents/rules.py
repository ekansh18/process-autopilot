"""A stand-in without any AI: fixed rules behind the same interface as a language model.

It lets the whole loop run offline. It is also a baseline: it compares every pair of dimensions
and picks the most unusual group, so a language model has to beat it to be worth using.
"""

import json
import math
import re
from itertools import combinations

from langchain_core.messages import AIMessage, ToolMessage

from autopilot.domain import DIMENSIONS

UNUSUAL = 8.0  # standard deviations above the average rate


class RulesModel:
    name = "rules (no AI)"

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
        listed = [a for a in answers if a.get("tool") == "list_deviations"]
        compared = [a for a in answers if a.get("tool") == "compare_groups"]
        if not listed:
            return _calls(("list_deviations", {}))
        problem = max(listed[0]["data"]["problems"], key=lambda p: p["orders"])["problem"]
        if not compared:
            groupings = [[d] for d in DIMENSIONS] + [list(p) for p in combinations(DIMENSIONS, 2)]
            return _calls(
                *(("compare_groups", {"problem": problem, "dimensions": g}) for g in groupings)
            )
        score, group, answer = max(
            ((_unusual(g, a["data"]["rate"]), g, a) for a in compared for g in a["data"]["groups"]),
            key=lambda item: item[0],
        )
        fact = f"{group['violations']} of {group['orders']} orders in the most unusual group."
        finding = {
            "conclusion": "no_single_cause",
            "summary": "No group of orders stands out.",
            "claims": [{"statement": fact, "evidence_id": answer["evidence_id"]}],
        }
        if score >= UNUSUAL:
            cause = {d: group[d] for d in answer["args"]["dimensions"]}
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
