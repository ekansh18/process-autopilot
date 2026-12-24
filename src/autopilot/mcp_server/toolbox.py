"""The questions agents may ask, with every answer stored under an evidence ID."""

import copy
import json

from pm4py.objects.ocel.obj import OCEL

from autopilot.mining import analysis
from autopilot.mining.cases import build_cases
from autopilot.sim.policy import Policy


class Toolbox:
    """One log, one policy, one evidence store. Pass earlier evidence to continue a run."""

    def __init__(self, ocel: OCEL, policy: Policy, evidence: dict[str, dict] | None = None):
        self._ocel = ocel
        self._policy = policy
        self._cases = build_cases(ocel)
        self.evidence: dict[str, dict] = copy.deepcopy(evidence or {})
        self._ids = {_key(e["tool"], e["args"]): i for i, e in self.evidence.items()}

    def describe_log(self) -> dict:
        return self._answer(
            "describe_log", {}, lambda: analysis.describe_log(self._ocel, self._cases)
        )

    def get_policy(self) -> dict:
        return self._answer(
            "get_policy", {}, lambda: self._policy.model_dump(mode="json", exclude_none=True)
        )

    def list_deviations(self, where: dict[str, str] | None = None) -> dict:
        return self._answer(
            "list_deviations",
            {"where": where or {}},
            lambda: analysis.list_deviations(self._cases, where),
        )

    def compare_groups(
        self, problem: str, dimensions: list[str], where: dict[str, str] | None = None
    ) -> dict:
        return self._answer(
            "compare_groups",
            {"problem": problem, "dimensions": dimensions, "where": where or {}},
            lambda: analysis.compare_groups(self._cases, problem, dimensions, where),
        )

    def narrow_down(self, problem: str, where: dict[str, str]) -> dict:
        return self._answer(
            "narrow_down",
            {"problem": problem, "where": where},
            lambda: analysis.narrow_down(self._cases, problem, where),
        )

    def read_notes(self, problem: str, where: dict[str, str] | None = None) -> dict:
        return self._answer(
            "read_notes",
            {"problem": problem, "where": where or {}},
            lambda: analysis.read_notes(self._cases, problem, where),
        )

    def get_process_map(self, where: dict[str, str] | None = None) -> dict:
        return self._answer(
            "get_process_map",
            {"where": where or {}},
            lambda: analysis.process_map(self._ocel, self._cases, where),
        )

    def get_case_timeline(self, order_id: str) -> dict:
        return self._answer(
            "get_case_timeline",
            {"order_id": order_id},
            lambda: analysis.case_timeline(self._ocel, order_id),
        )

    def _answer(self, tool: str, args: dict, compute) -> dict:
        key = _key(tool, args)
        if key not in self._ids:
            data = compute()  # raises on bad input, before an ID is used up
            evidence_id = f"E{len(self.evidence) + 1}"
            self._ids[key] = evidence_id
            self.evidence[evidence_id] = {
                "evidence_id": evidence_id,
                "tool": tool,
                "args": args,
                "data": data,
            }
        return copy.deepcopy(self.evidence[self._ids[key]])


def _key(tool: str, args: dict) -> str:
    return json.dumps([tool, args], sort_keys=True)
