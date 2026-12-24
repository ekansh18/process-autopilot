"""A hand-written log, small enough to check by eye."""

import pandas as pd
import pytest
from pydantic import TypeAdapter, ValidationError

from autopilot.imports.checks import Check, affected
from autopilot.mining.logs import ACTIVITY, CASE, TIME

CHECK = TypeAdapter(Check)
CASES = {  # each step with its day
    "normal": [("Ask", 0), ("Approve", 1), ("Pay", 3)],
    "never approved": [("Ask", 0), ("Pay", 2)],
    "approved after": [("Ask", 0), ("Pay", 2), ("Approve", 5)],
    "asked twice": [("Ask", 0), ("Ask", 4), ("Approve", 20), ("Pay", 21)],
    "same moment": [("Ask", 0), ("Approve", 2), ("Pay", 2)],
    "one step": [("Ask", 0)],
    "paid again": [("Ask", 0), ("Approve", 1), ("Pay", 2), ("Pay", 30)],
}


@pytest.fixture(scope="module")
def events():
    start = pd.Timestamp("2026-01-01", tz="UTC")
    rows = [
        {CASE: case, ACTIVITY: step, TIME: start + pd.Timedelta(days=day)}
        for case, steps in sorted(CASES.items())
        for step, day in steps
    ]
    return pd.DataFrame(rows)


@pytest.mark.parametrize(
    ("check", "expected"),
    [
        ({"kind": "missing", "step": "Approve"}, {"never approved", "one step"}),
        ({"kind": "present", "step": "Approve"}, set(CASES) - {"never approved", "one step"}),
        ({"kind": "repeated", "step": "Pay"}, {"paid again"}),
        ({"kind": "skipped", "step": "Pay", "needs": "Approve"}, {"never approved", "approved after"}),
        ({"kind": "skipped", "step": "Pay", "needs": "Approve", "or_needs": "Ask"}, set()),
        # From the first Ask to the first Approve after it. Exactly 20 days is not more than 20.
        ({"kind": "slow", "start": "Ask", "end": "Approve", "days": 4.9}, {"approved after", "asked twice"}),
        ({"kind": "slow", "start": "Ask", "end": "Approve", "days": 20}, set()),
        # Approve came after Pay, so there is nothing to wait for.
        ({"kind": "slow", "start": "Approve", "end": "Pay", "days": 0.5}, {"normal", "asked twice", "paid again"}),
    ],
)
def test_each_kind_of_check(events, check, expected):
    assert affected(events, CHECK.validate_python(check)) == expected


@pytest.mark.parametrize(
    "check",
    [
        {"kind": "missing", "step": "Fly"},
        {"kind": "skipped", "step": "Pay", "needs": "Pay"},
        {"kind": "skipped", "step": "Pay", "needs": "Approve", "or_needs": "Approve"},
        {"kind": "skipped", "step": "Pay", "needs": "Approve", "or_needs": "Fly"},
        {"kind": "slow", "start": "Ask", "end": "Pay", "days": 0},
        {"kind": "slow", "start": "Ask", "end": "Pay", "days": float("inf")},
        {"kind": "sql", "step": "Pay"},
    ],
)
def test_impossible_checks_are_refused(events, check):
    with pytest.raises((ValueError, ValidationError)):
        affected(events, CHECK.validate_python(check))
