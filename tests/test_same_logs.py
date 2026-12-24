"""The published score belongs to these exact logs. Rules have side effects only where someone
asks for them, so every practice and held-back log must stay as it was when it was scored."""

import hashlib
import json
from pathlib import Path

import pytest

from autopilot.sim.erp import simulate
from autopilot.sim.scenarios import DEV_SCENARIOS, HELD_BACK_SCENARIOS

SCENARIOS = DEV_SCENARIOS | HELD_BACK_SCENARIOS
SAVED = Path(__file__).parent / "log_fingerprints.json"


def fingerprint(ocel) -> str:
    parts = (ocel.events, ocel.objects, ocel.relations)
    text = "\n".join(p.to_csv(index=False, columns=sorted(p.columns)) for p in parts)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


@pytest.mark.parametrize("name", SCENARIOS)
def test_the_scored_logs_have_not_changed(name):
    logs = [SCENARIOS[name].simulate(period=period) for period in (0, 1)]
    assert [fingerprint(log) for log in logs] == json.loads(SAVED.read_text())[name]
