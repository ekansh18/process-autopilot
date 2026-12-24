"""The published score belongs to one exact version of the agents. These fingerprints cover every
request that version sends to the model: prompts, tool descriptions and tool answers. If one of
them changes, the score in docs/results.md no longer describes this code."""

import asyncio
import hashlib
import json

import pytest
from langchain_core.messages import convert_to_openai_messages

from autopilot.agents.events import EventLog
from autopilot.agents.graph import Autopilot
from autopilot.agents.rules import RulesModel
from autopilot.sim.control import ErpControl
from autopilot.sim.scenarios import DEV_SCENARIOS

FINGERPRINTS = {
    "s01": "242e4acb26074231",
    "s08": "82a3ac40a37caa0b",
    "s10": "cd176381d751e46e",
}


class Recorder(RulesModel):
    def __init__(self):
        super().__init__()
        self.requests = []

    async def ask(self, messages, tools, must_use=None):
        sent = [convert_to_openai_messages(list(messages)), list(tools), must_use]
        self.requests.append(json.dumps(sent, sort_keys=True))
        return await super().ask(messages, tools, must_use)


@pytest.mark.parametrize("scenario", FINGERPRINTS)
def test_the_model_sees_exactly_what_it_saw_when_scored(scenario):
    model = Recorder()
    pilot = Autopilot(ErpControl(DEV_SCENARIOS[scenario]), model, EventLog("run"))
    asyncio.run(pilot.start())
    seen = hashlib.sha256("\n".join(model.requests).encode()).hexdigest()[:16]
    assert seen == FINGERPRINTS[scenario]
