import ast
import asyncio
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError

import autopilot
from autopilot.mcp_server.server import build_server
from autopilot.mcp_server.toolbox import Toolbox
from autopilot.sim.erp import simulate
from autopilot.sim.policy import Policy
from autopilot.sim.scenarios import DEV_SCENARIOS

ROOT = Path(autopilot.__file__).parent
TOOLS = {
    "describe_log",
    "get_process_map",
    "list_deviations",
    "compare_groups",
    "get_case_timeline",
    "get_policy",
    "read_notes",
    "narrow_down",
}
CALLS = [
    ("describe_log", {}),
    ("get_policy", {}),
    ("list_deviations", {}),
    ("list_deviations", {"where": {"priority": "rush"}}),
    ("compare_groups", {"problem": "paid_before_receipt", "dimensions": ["supplier"]}),
    ("compare_groups", {"problem": "paid_before_receipt", "dimensions": ["supplier", "priority"]}),
    ("get_process_map", {}),
    ("read_notes", {"problem": "paid_before_receipt"}),
    ("narrow_down", {"problem": "late_payment", "where": {"supplier": "Nordwind Metall"}}),
    ("get_case_timeline", {"order_id": "PO-00001"}),
]


@pytest.fixture(scope="module")
def ocel():
    s = DEV_SCENARIOS["s01"]
    return simulate(s.seed, fault=s.fault, background=s.background)


@pytest.fixture
def toolbox(ocel):
    return Toolbox(ocel, Policy())


def run(toolbox, use):
    async def session():
        async with Client(build_server(toolbox)) as client:
            return await use(client)

    return asyncio.run(session())


def call_all(toolbox, calls):
    async def use(client):
        return [(await client.call_tool(name, args)).structured_content for name, args in calls]

    return run(toolbox, use)


def test_serves_exactly_the_expected_read_only_tools(toolbox):
    tools = run(toolbox, lambda client: client.list_tools())
    assert {t.name for t in tools} == TOOLS
    for tool in tools:
        assert tool.annotations.model_dump(by_alias=True)["readOnlyHint"] is True
        assert tool.description


def test_evidence_ids_count_up_and_repeat_for_the_same_question(toolbox):
    results = call_all(toolbox, [CALLS[0], CALLS[2], CALLS[0]])
    assert [r["evidence_id"] for r in results] == ["E1", "E2", "E1"]
    assert toolbox.evidence["E2"] == results[1]
    assert results[1]["tool"] == "list_deviations"


def test_filter_order_does_not_create_new_evidence(toolbox):
    a = {"where": {"priority": "rush", "supplier": "Nordwind Metall"}}
    b = {"where": {"supplier": "Nordwind Metall", "priority": "rush"}}
    first, second = call_all(toolbox, [("list_deviations", a), ("list_deviations", b)])
    assert first["evidence_id"] == second["evidence_id"]


def test_changing_a_result_does_not_change_stored_evidence(toolbox):
    result = toolbox.list_deviations()
    original = json.dumps(toolbox.evidence["E1"])
    result["data"]["orders"] = -1
    assert json.dumps(toolbox.evidence["E1"]) == original


def test_a_continued_run_keeps_its_evidence_ids(ocel, toolbox):
    toolbox.describe_log()
    toolbox.get_policy()
    later = Toolbox(ocel, Policy(), evidence=toolbox.evidence)
    assert later.get_policy()["evidence_id"] == "E2"
    assert later.list_deviations()["evidence_id"] == "E3"
    assert "E3" not in toolbox.evidence


@pytest.mark.parametrize(
    "name, args, hint",
    [
        ("compare_groups", {"problem": "theft", "dimensions": ["supplier"]}, "late_payment"),
        ("list_deviations", {"where": {"priority": "urgent"}}, "rush"),
        ("get_case_timeline", {"order_id": "PO-99999"}, "PO-99999"),
    ],
)
def test_bad_input_gives_a_readable_error_and_no_evidence(toolbox, name, args, hint):
    with pytest.raises(ToolError, match=hint):
        run(toolbox, lambda client: client.call_tool(name, args))
    assert toolbox.evidence == {}


def test_results_stay_compact_and_never_mention_the_planted_problem(toolbox):
    tools = run(toolbox, lambda client: client.list_tools())
    texts = [json.dumps(r) for r in call_all(toolbox, CALLS)]
    assert max(map(len, texts)) < 8_000
    for text in (*texts, *(t.model_dump_json() for t in tools)):
        assert not re.search(r"\b(faults?|planted|strength|scenarios?|background|s01)\b", text, re.I)


def test_agent_facing_code_never_imports_planted_problems():
    files = [*(ROOT / "mining").glob("*.py"), *(ROOT / "mcp_server").glob("*.py")]
    # __main__ is the launcher: it builds the simulated log before any agent connects.
    files = [f for f in files if f.name != "__main__.py"]
    assert len(files) >= 5
    for file in files:
        imported = set()
        for node in ast.walk(ast.parse(file.read_text())):
            if isinstance(node, ast.ImportFrom):
                imported |= {node.module, *(f"{node.module}.{a.name}" for a in node.names)}
            elif isinstance(node, ast.Import):
                imported |= {a.name for a in node.names}
        for hidden in ("faults", "scenarios", "erp", "notes"):
            assert f"autopilot.sim.{hidden}" not in imported, file


def test_launcher_speaks_clean_mcp_over_stdio():
    """Anything printed to stdout (such as pm4py's banner) would corrupt the protocol."""

    async def session():
        transport = StdioTransport(sys.executable, ["-m", "autopilot.mcp_server", "--scenario", "s01"])
        async with Client(transport) as client:
            return (await client.call_tool("describe_log", {})).structured_content

    assert asyncio.run(session())["data"]["orders"] == 1500


def test_launcher_output_before_the_protocol_is_empty():
    result = subprocess.run(
        [sys.executable, "-m", "autopilot.mcp_server", "--scenario", "s01"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
    )  # fmt: skip
    assert result.stdout == ""
