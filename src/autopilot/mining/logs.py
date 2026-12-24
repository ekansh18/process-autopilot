"""The two kinds of log the tools can answer questions about, behind one interface."""

from dataclasses import dataclass, field
from typing import Protocol

import pandas as pd
import pm4py
from pm4py.objects.ocel.obj import OCEL

from autopilot.domain import PURCHASE_TO_PAY, Vocabulary
from autopilot.mining import analysis
from autopilot.mining.cases import build_cases

CASE, ACTIVITY, TIME = "case:concept:name", "concept:name", "time:timestamp"
MAX_TIMELINE = 100


class Log(Protocol):
    cases: pd.DataFrame
    words: Vocabulary

    def describe(self) -> dict: ...
    def process_map(self, where: analysis.Where = None) -> dict: ...
    def steps(self) -> pd.DataFrame: ...
    def timeline(self, case_id: str) -> dict: ...


class OrderLog:
    """A purchase-to-pay log with orders, invoices, receipts and payments."""

    words = PURCHASE_TO_PAY

    def __init__(self, ocel: OCEL):
        self._ocel = ocel
        self.cases = build_cases(ocel)

    def describe(self) -> dict:
        return analysis.describe_log(self._ocel, self.cases)

    def process_map(self, where: analysis.Where = None) -> dict:
        return analysis.process_map(self._ocel, self.cases, where)

    def steps(self) -> pd.DataFrame:
        """One row per step of an order, in the order they happened."""
        flat = pm4py.ocel_flattening(self._ocel, "order")[[CASE, ACTIVITY, TIME]]
        return flat.sort_values(TIME, kind="stable", ignore_index=True)

    def save(self, path: str) -> None:
        pm4py.write_ocel2_json(self._ocel, path)

    def timeline(self, case_id: str) -> dict:
        return analysis.case_timeline(self._ocel, case_id)


@dataclass(frozen=True)
class FlatLog:
    """Any other process: a list of steps, each with a case, an activity and a time.

    `cases` has one row per case: its attributes, a note, and one yes/no column per problem.
    """

    events: pd.DataFrame
    cases: pd.DataFrame
    words: Vocabulary
    facts: dict = field(default_factory=dict)

    def describe(self) -> dict:
        times = self.events[TIME]
        return {
            "orders": len(self.cases),
            "events": len(self.events),
            "first_event": f"{times.min():%Y-%m-%d %H:%M}",
            "last_event": f"{times.max():%Y-%m-%d %H:%M}",
            "activities": analysis.counts(self.events[ACTIVITY]),
            "dimensions": {d: analysis.values(self.cases, d) for d in self.words.dimensions},
            "problems": dict(self.words.problems),
            **self.facts,
        }

    def steps(self) -> pd.DataFrame:
        return self.events

    def process_map(self, where: analysis.Where = None) -> dict:
        chosen = analysis.select(self.cases, where, self.words)
        if chosen.empty:
            return {"orders": 0, "activities": [], "flows": [], "flows_not_shown": 0}
        return analysis.flow_map(self.events[self.events[CASE].isin(chosen.index)], len(chosen))

    def timeline(self, case_id: str) -> dict:
        steps = self.events[self.events[CASE] == case_id]
        if steps.empty:
            raise ValueError(f"Unknown case {case_id!r}.")
        shown = steps.head(MAX_TIMELINE)
        return {
            "order": case_id,
            "events": [
                {"time": f"{time:%Y-%m-%d %H:%M}", "activity": activity}
                for time, activity in zip(shown[TIME], shown[ACTIVITY], strict=True)
            ],
            "events_not_shown": len(steps) - len(shown),
        }
