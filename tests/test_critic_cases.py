"""The findings that test the critic: each passes the code check, and is wrong as its kind says."""

import asyncio

import pytest
from test_graph import AGREE, DISAGREE, Script

from autopilot.agents.evidence import check_finding
from autopilot.agents.prompts import CRITIC
from autopilot.evals.critic import RIGHT, WRONG, Shown, ask, table, write_up
from autopilot.mcp_server.toolbox import Toolbox
from autopilot.sim.control import ErpControl
from autopilot.sim.policy import Policy
from autopilot.sim.scenarios import DEV_SCENARIOS

LOGS = {}


def toolbox(scenario: str) -> Toolbox:
    if scenario not in LOGS:
        LOGS[scenario] = ErpControl(DEV_SCENARIOS[scenario]).observe(Policy())
    return Toolbox(LOGS[scenario], Policy())


@pytest.mark.parametrize("shown", [*RIGHT, *WRONG], ids=lambda s: s.id)
def test_the_code_check_lets_it_through(shown: Shown):
    box = toolbox(shown.scenario)
    finding = write_up(shown, box)
    assert check_finding(finding, box.evidence) == []
    known = DEV_SCENARIOS[shown.scenario]
    truth = known.fault or known.allowed
    right = (
        finding.cause == truth.cause
        and finding.problem == truth.kind
        and finding.conclusion == ("root_cause" if known.fault else "allowed")
    )
    assert right == (shown.kind == "right")


def test_enough_of_both_and_no_case_twice():
    assert (len(RIGHT), len(WRONG)) == (10, 20)
    assert len({s.id for s in (*RIGHT, *WRONG)}) == 30


def test_the_critic_gets_the_scored_prompt_and_its_answer_is_counted():
    model = Script(AGREE)
    row = asyncio.run(ask(RIGHT[0], model))
    messages, tools, must = model.asked[0]
    assert messages[0].content == CRITIC and must == "submit_verdict"
    assert "too broad" not in str(messages[1].content)
    rows = [
        row | {"kind": s.kind, "verdict": {"agrees": s.kind == "right"}} for s in (*RIGHT, *WRONG)
    ]
    assert "caught: 20 of 20. Useful by the bar: True" in table(rows)
    lazy = [r | {"verdict": {"agrees": True}} for r in rows]
    assert "caught: 0 of 20. Useful by the bar: False" in table(lazy)
    assert DISAGREE[1]["agrees"] is False
