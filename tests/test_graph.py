"""The agent loop with scripted answers: fast, free and repeatable."""

import asyncio
import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from autopilot.agents.events import EventLog
from autopilot.agents.graph import FIRST_VISIT_CALLS, Autopilot
from autopilot.agents.llm import QuotaReached
from autopilot.agents.rules import RulesModel
from autopilot.sim.control import ApprovalMissing, ErpControl
from autopilot.sim.scenarios import DEV_SCENARIOS

PAIR = {"problem": "paid_before_receipt", "dimensions": ["supplier", "priority"]}
CAUSE = {"supplier": "Nordwind Metall", "priority": "rush"}
LOOK = [  # E4, E5 and E6
    ("compare_groups", PAIR),
    ("read_notes", {"problem": "paid_before_receipt", "where": CAUSE}),
    ("narrow_down", {"problem": "paid_before_receipt", "where": CAUSE}),
]
FIX = ("require_goods_receipt", {"scope": CAUSE, "rationale": "Wait for the goods."})
AGREE = ("submit_verdict", {"agrees": True, "reason": "Clear."})
DISAGREE = ("submit_verdict", {"agrees": False, "reason": "Check channel.", "missing_check": "x"})


def finding(statement="This group stands out", evidence="E4", **changes):
    return (
        "submit_finding",
        {
            "conclusion": "root_cause",
            "problem": "paid_before_receipt",
            "cause": CAUSE,
            "summary": "Rush orders from one supplier are paid too early.",
            "claims": [{"statement": statement, "evidence_ids": [evidence]}],
            **changes,
        },
    )


NO_CAUSE = finding(conclusion="no_single_cause", problem=None, cause={})


class Script:
    """Plays back fixed answers and remembers what it was asked."""

    name = "script"

    def __init__(self, *turns):
        self.turns, self.asked = list(turns), []

    async def ask(self, messages, tools, must_use=None):
        self.asked.append((list(messages), {t["function"]["name"] for t in tools}, must_use))
        turn = self.turns.pop(0)
        if isinstance(turn, Exception):
            raise turn
        if isinstance(turn, str):
            return AIMessage(turn)
        turn = turn if isinstance(turn, list) else [turn]
        number = len(self.asked)
        return AIMessage(
            "",
            tool_calls=[
                {"name": n, "args": a, "id": f"{number}-{i}"} for i, (n, a) in enumerate(turn)
            ],
        )


@pytest.fixture(scope="module")
def erp():
    return ErpControl(DEV_SCENARIOS["s01"])


def play(erp, model, *decisions, db=None):
    """Start a run, then answer each approval request. `db` restarts between the steps."""
    log = EventLog("test")

    async def main():
        if db is None:
            pilot = Autopilot(erp, model, log)
            state = await pilot.start()
            for decide in decisions:
                state = await pilot.decide(**decide(state))
            return state
        async with AsyncSqliteSaver.from_conn_string(db) as saver:
            state = await Autopilot(erp, model, log, saver).start()
        for decide in decisions:
            async with AsyncSqliteSaver.from_conn_string(db) as saver:
                state = await Autopilot(erp, model, log, saver).decide(**decide(state))
        return state

    return asyncio.run(main()), log.events


def approve(state):
    return {"approved": True, "change_id": state["proposal"]["change_id"]}


def reject(comment):
    return lambda state: {
        "approved": False, "change_id": state["proposal"]["change_id"], "comment": comment,
    }  # fmt: skip


def types(events):
    return [e.type for e in events]


def test_happy_path_applies_only_after_approval(erp):
    model = Script(LOOK, finding("64% are paid early"), AGREE, FIX)
    paused, events = play(erp, model)
    assert paused["outcome"] is None
    assert paused["proposal"]["change"]["scope"] == CAUSE
    assert "applied" not in types(events)
    trial = paused["proposal"]["trial"]
    assert trial["after"]["paid_before_receipt"] < 0.3 * trial["before"]["paid_before_receipt"]

    model = Script(LOOK, finding("64% are paid early"), AGREE, FIX)
    done, events = play(erp, model, approve)
    assert done["outcome"] == "applied"
    assert done["llm_calls"] == 4
    order = types(events)
    assert order.index("approval_requested") < order.index("decided") < order.index("applied")
    check = done["verification"]
    assert check["next_period"]["paid_before_receipt"] < check["this_period"]["paid_before_receipt"]


def test_a_paused_run_survives_a_restart_and_applies_once(erp, tmp_path):
    model = Script(LOOK, finding(), AGREE, FIX)
    done, events = play(erp, model, approve, db=str(tmp_path / "runs.sqlite"))
    assert done["outcome"] == "applied"
    assert types(events).count("applied") == 1
    assert [e.seq for e in events] == list(range(1, len(events) + 1))


def test_approving_a_different_fix_is_refused_and_the_run_stays_paused(erp):
    model = Script(LOOK, finding(), AGREE, FIX)

    async def main():
        pilot = Autopilot(erp, model, EventLog("test"))
        state = await pilot.start()
        with pytest.raises(ApprovalMissing):
            await pilot.decide(approved=True, change_id="something-else")
        return await pilot.decide(**approve(state))

    assert asyncio.run(main())["outcome"] == "applied"


def test_rejection_with_a_comment_leads_to_one_redesign(erp):
    wider = ("require_goods_receipt", {"scope": {"supplier": CAUSE["supplier"]}, "rationale": "All."})
    model = Script(LOOK, finding(), AGREE, FIX, wider)
    done, events = play(erp, model, reject("Cover all their orders"), approve)
    assert done["outcome"] == "applied"
    assert "Cover all their orders" in model.asked[-1][0][-1].content
    assert done["policy"]["goods_receipt_required"] == [{"supplier": CAUSE["supplier"]}]


def test_second_rejection_ends_the_run_with_nothing_applied(erp):
    model = Script(LOOK, finding(), AGREE, FIX, FIX)
    done, events = play(erp, model, reject("no"), reject("still no"))
    assert done["outcome"] == "rejected"
    assert "applied" not in types(events)
    assert done["policy"]["goods_receipt_required"] == []


def test_an_invented_number_is_sent_back_with_the_reason(erp):
    model = Script(LOOK, finding("91% are early"), finding(), AGREE, FIX)
    paused, events = play(erp, model)
    assert paused["proposal"]
    assert "evidence_rejected" in types(events)
    feedback = model.asked[2][0][-1]
    assert isinstance(feedback, HumanMessage) and "91%" in feedback.content


def test_a_finding_that_never_holds_ends_as_inconclusive(erp):
    bad = finding("91% are early")
    done, _ = play(erp, Script(LOOK, bad, bad, bad))
    assert done["outcome"] == "inconclusive"
    assert done["proposal"] is None


def test_critic_can_send_back_once_and_the_person_sees_lasting_doubt(erp):
    model = Script(LOOK, finding(), DISAGREE, finding(), DISAGREE, FIX)
    paused, events = play(erp, model)
    assert types(events).count("verdict") == 2
    assert "Check channel." in model.asked[3][0][-1].content
    assert paused["proposal"]["verdict"]["agrees"] is False


def test_no_single_cause_ends_without_a_fix(erp):
    done, events = play(erp, Script(LOOK, NO_CAUSE, AGREE))
    assert done["outcome"] == "no_single_cause"
    assert "approval_requested" not in types(events)


def test_an_allowed_pattern_ends_without_a_fix(erp):
    allowed = finding(conclusion="allowed")
    allowed[1]["claims"].append({"statement": "It was agreed", "evidence_ids": ["E5"]})
    model = Script(LOOK, allowed, AGREE)
    done, events = play(erp, model)
    assert done["outcome"] == "allowed"
    assert "approval_requested" not in types(events)
    assert "read_notes" in model.asked[2][0][-1].content  # the critic sees the notes


def test_the_critic_sees_the_notes_even_if_they_were_not_cited(erp):
    model = Script(LOOK, finding(), AGREE, FIX)
    play(erp, model)
    cited = model.asked[2][0][-1].content.split("<all_questions_asked>")[0]
    assert '"read_notes"' in cited and '"narrow_down"' in cited


def test_mistakes_in_tool_use_are_explained_to_the_model(erp):
    model = Script(
        [("compare_groups", {"problem": "theft", "dimensions": ["supplier"]}), ("hack", {})],
        "I think it is the supplier.",
        ("submit_finding", {"conclusion": "root_cause"}),
        [*LOOK, finding()],
        finding(),
        AGREE,
        FIX,
    )
    paused, _ = play(erp, model)
    assert paused["proposal"]
    messages = model.asked[4][0]
    answers = " ".join(m.content for m in messages if isinstance(m, ToolMessage))
    assert "late_payment" in answers and "Unknown tool" in answers and "summary" in answers
    asked = {c["id"] for m in messages if isinstance(m, AIMessage) for c in m.tool_calls}
    assert asked == {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}


def test_endless_tool_use_is_cut_off(erp):
    done, _ = play(erp, Script(*[("compare_groups", PAIR)] * 40))
    assert done["outcome"] == "inconclusive"
    assert done["llm_calls"] == FIRST_VISIT_CALLS


def test_last_investigation_turn_must_submit(erp):
    model = Script(*[("compare_groups", PAIR)] * 40)
    play(erp, model)
    assert model.asked[0][2] is None
    assert "submit_finding" in {must for _, _, must in model.asked}


def test_each_agent_gets_only_its_own_tools(erp):
    model = Script(LOOK, finding(), AGREE, FIX)
    play(erp, model)
    _, tools, _ = zip(*model.asked)
    assert "submit_finding" in tools[0] and "require_goods_receipt" not in tools[0]
    assert tools[2] == {"submit_verdict"}
    assert tools[3] == {"require_goods_receipt", "enable_duplicate_check", "reassign_approvers"}


def test_an_invalid_fix_gets_one_correction(erp):
    bad = ("reassign_approvers", {"amount_band": "high", "approvers": ["Nobody"], "rationale": "x"})
    paused, _ = play(erp, Script(LOOK, finding(), AGREE, bad, FIX))
    assert paused["proposal"]["change"]["type"] == "require_goods_receipt"
    done, _ = play(erp, Script(LOOK, finding(), AGREE, bad, bad))
    assert done["outcome"] == "inconclusive"


def test_quota_error_reaches_the_caller(erp):
    with pytest.raises(QuotaReached):
        play(erp, Script(LOOK, QuotaReached("limit")))


def test_models_and_events_never_see_the_planted_problem(erp):
    model = Script(LOOK, finding(), AGREE, FIX)
    _, events = play(erp, model, approve)
    seen = " ".join(m.text for messages, _, _ in model.asked for m in messages)
    seen += " ".join(json.dumps(e.payload) for e in events)
    for word in ("fault", "planted", "strength", "s01"):
        assert f'"{word}"' not in seen and f" {word} " not in seen


BASIC = [s for s in DEV_SCENARIOS.values() if s.level == "basic"]


@pytest.mark.parametrize("scenario", BASIC, ids=lambda s: s.id)
def test_every_basic_dev_scenario_runs_end_to_end_offline(scenario):
    state, _ = play(ErpControl(scenario), RulesModel())
    if scenario.fault is None:
        assert state["outcome"] == "no_single_cause"
        return
    assert state["finding"]["problem"] == scenario.fault.kind
    assert state["finding"]["cause"] == scenario.fault.cause.as_dict()
    trial = state["proposal"]["trial"]
    assert trial["after"][scenario.fault.kind] < 0.5 * trial["before"][scenario.fault.kind]
