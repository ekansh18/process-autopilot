"""The questions agents may ask, with every answer stored under an evidence ID."""

import copy
import json

from pm4py.objects.ocel.obj import OCEL

from autopilot.mining import analysis
from autopilot.mining.logs import Log, OrderLog
from autopilot.sim.policy import Policy


class Toolbox:
    """One log, one evidence store, and the policy if there is one. Pass earlier evidence to
    continue a run."""

    def __init__(
        self, log: OCEL | Log, policy: Policy | None, evidence: dict[str, dict] | None = None
    ):
        self._log = OrderLog(log) if isinstance(log, OCEL) else log
        self._cases, self.words = self._log.cases, self._log.words
        self.policy = policy
        self.evidence: dict[str, dict] = copy.deepcopy(evidence or {})
        self._ids = {_key(e["tool"], e["args"]): i for i, e in self.evidence.items()}

    def describe_log(self) -> dict:
        return self._answer("describe_log", {}, self._log.describe)

    def get_policy(self) -> dict:
        return self._answer(
            "get_policy", {}, lambda: self.policy.model_dump(mode="json", exclude_none=True)
        )

    def list_deviations(self, where: dict[str, str] | None = None) -> dict:
        return self._answer(
            "list_deviations",
            {"where": where or {}},
            lambda: analysis.list_deviations(self._cases, where, self.words),
        )

    def compare_groups(
        self, problem: str, dimensions: list[str], where: dict[str, str] | None = None
    ) -> dict:
        return self._answer(
            "compare_groups",
            {"problem": problem, "dimensions": dimensions, "where": where or {}},
            lambda: analysis.compare_groups(
                self._cases, problem, dimensions, where, self.words
            ),
        )

    def narrow_down(self, problem: str, where: dict[str, str]) -> dict:
        return self._answer(
            "narrow_down",
            {"problem": problem, "where": where},
            lambda: analysis.narrow_down(self._cases, problem, where, self.words),
        )

    def read_notes(self, problem: str, where: dict[str, str] | None = None) -> dict:
        return self._answer(
            "read_notes",
            {"problem": problem, "where": where or {}},
            lambda: analysis.read_notes(self._cases, problem, where, self.words),
        )

    def get_process_map(self, where: dict[str, str] | None = None) -> dict:
        return self._answer(
            "get_process_map",
            {"where": where or {}},
            lambda: self._log.process_map(where),
        )

    def get_case_timeline(self, order_id: str) -> dict:
        return self._answer(
            "get_case_timeline",
            {"order_id": order_id},
            lambda: self._log.timeline(order_id),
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
