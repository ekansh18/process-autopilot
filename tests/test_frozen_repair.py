"""The repair agent as it was scored. If this fails on purpose, the score in docs/results.md no
longer describes this code and needs a new run on new held-back cases."""

import asyncio
import hashlib
import json

from fastmcp import Client

from autopilot.agents.graph import _mcp_tool, submit_tool
from autopilot.agents.repair import (
    FIRST_TESTS,
    MAX_CORRECTIONS,
    READER,
    REPAIRER,
    Repair,
    limits_form,
)
from autopilot.evals.repair_cases import HELD_BACK, PRACTICE
from autopilot.mcp_server.rules_server import build_rules_server


FINGERPRINTS = {
    "reader": "f67840c78022ee72",
    "repairer": "2f6f651a922e3d04",
    "test tool": "de8a499a31f4b2bb",
    "answers": "17c29d2e0e4e6d3a",
    "allowed": "1836c3b64c08e7af",
    "cases": "573f4feb61f6409f",
}


def fingerprint(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]


def test_the_scored_instructions_tools_and_cases_are_unchanged():
    async def tool():
        async with Client(build_rules_server(lambda rules: {})) as client:
            return _mcp_tool((await client.list_tools())[0])

    known = {g: ["x", "y"] for g in ("supplier", "category", "priority", "channel")}
    seen = {
        "reader": fingerprint(READER),
        "repairer": fingerprint(REPAIRER),
        "test tool": fingerprint(asyncio.run(tool())),
        "answers": fingerprint(
            [submit_tool("a", Repair), submit_tool("b", limits_form("text", known))]
        ),
        "allowed": fingerprint([FIRST_TESTS, MAX_CORRECTIONS]),
        "cases": fingerprint(
            [c.model_dump(mode="json") for c in (*PRACTICE.values(), *HELD_BACK.values())]
        ),
    }
    assert seen == FINGERPRINTS
