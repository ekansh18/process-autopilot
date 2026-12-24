"""The repair agent with scripted answers: what code allows, whatever a model says."""

import asyncio
import json
import re
import time

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from test_graph import Script

from autopilot.agents.events import EventLog
from autopilot.agents.llm import ModelUnavailable
from autopilot.agents.repair import FIRST_TESTS, LATER_TESTS, RepairAgent, limits_form
from autopilot.api.app import create_app
from autopilot.evals.repair_cases import PRACTICE
from autopilot.sim.bench import Bench
from autopilot.sim.control import ApprovalMissing
from autopilot.sim.repair import Company

CASE = PRACTICE["p04"]  # paid too early at one supplier; rush orders by portal stay as they are
GROUP = {"supplier": "Pinecrest Systems"}
ALONE = {"priority": "rush", "channel": "portal"}
READ = (
    "submit_limits",
    {"wishes": [{"words": "Rush orders", "kind": "leave_alone", "group": ALONE}]},
)


def rule(**scope):
    return {"type": "require_goods_receipt", "scope": GROUP | scope}


def try_(*rules):
    return ("test_rules", {"rules": list(rules)})


WHOLE = try_(rule())  # breaks the limit
SPLIT = try_(rule(priority="standard"), rule(channel="edi"), rule(channel="email"))  # good
STANDARD = try_(rule(priority="standard"))  # good as well


def submit(test="T2", text="It leaves the portal alone.", cited=(), **changes):
    return (
        "submit_repair",
        {"good_rule": True, "test_id": test, "explanation": text, "cited_tests": list(cited)}
        | changes,
    )


NONE = submit(None, "Nothing works.", good_rule=False)


@pytest.fixture(scope="module")
def company():
    return Company(CASE.scenario)


@pytest.fixture
def run(company):
    """Starts the agent and gives back everything there is to check."""

    def start(*turns, words=CASE.words, decisions=()):
        agent, model, log, bench = make(company, *turns)
        task = CASE.task.model_copy(update={"limits": ()})

        async def play():
            state = await agent.start(task, words)
            for approved, comment in decisions:
                state = await agent.decide(approved, last(log, "approval_requested"), comment)
            return state

        return asyncio.run(play()), log, bench, model

    return start


def make(company, *turns, saver=None, log=None):
    model, bench = Script(*turns), Bench(company)
    log = log or EventLog("r")
    return RepairAgent(bench, model, log, saver), model, log, bench


def last(log, kind):
    return [e for e in log.events if e.type == kind][-1].payload["change_id"]


def types(log):
    return [e.type for e in log.events]


def test_from_limits_to_the_next_six_months(run):
    state, log, bench, model = run(READ, WHOLE, SPLIT, submit(), decisions=[(True, "")])
    assert types(log) == [
        "limits_read", "rules_tested", "rules_tested", "approval_requested", "decided", "applied",
        "verified", "ended",
    ]  # fmt: skip
    assert state["outcome"] == "applied" and state["llm_calls"] == 4
    first, second = (e.payload for e in log.events if e.type == "rules_tested")
    assert not first["limits"][0]["kept"] and not first["good"] and second["good"]
    assert [t.by for t in bench.tests] == ["agent", "agent"]
    assert bench.applied == last(log, "approval_requested") == second["id"]
    verified = next(e.payload for e in log.events if e.type == "verified")
    assert verified["good"] and verified["problem_in_group"] != second["problem_in_group"]


def test_nothing_is_applied_without_approval_of_exactly_these_rules(company):
    agent, _, log, bench = make(company, READ, SPLIT, submit("T1"))

    async def play():
        await agent.start(CASE.task.model_copy(update={"limits": ()}), CASE.words)
        assert bench.applied is None and types(log)[-1] == "approval_requested"
        with pytest.raises(ApprovalMissing):
            await agent.decide(True, "123456789abc")

    asyncio.run(play())
    assert bench.applied is None and "applied" not in types(log)


def test_a_set_that_breaks_a_limit_or_was_not_tested_is_sent_back(run):
    state, log, _, model = run(READ, WHOLE, submit("T1"), submit("T9"), submit("T1"))
    assert state["outcome"] == "inconclusive" and "approval_requested" not in types(log)
    why = [e.payload["problems"] for e in log.events if e.type == "answer_rejected"]
    assert "breaks this limit" in why[0][0] and "not one of your tests" in why[1][0]
    assert "breaks this limit" in model.asked[3][0][-1].content


def test_no_good_rule_needs_a_test_and_must_be_true(run):
    state, log, _, _ = run(READ, NONE, WHOLE, NONE)
    assert state["outcome"] == "no_good_rule"
    assert "Test at least one set" in log.events[1].payload["problems"][0]
    state, log, _, _ = run(READ, SPLIT, NONE, submit("T1"))
    assert "T1 is good" in log.events[2].payload["problems"][0]
    assert types(log)[-1] == "approval_requested"


def test_invented_numbers_cost_the_text_but_not_the_rules(run):
    wrong = submit("T1", "It removes 91.7% of the problem.")
    state, log, _, _ = run(READ, SPLIT, wrong, wrong, wrong)
    assert types(log).count("answer_rejected") == 2
    end = log.events[-1]
    assert end.type == "approval_requested" and end.payload["explanation"] == ""


def test_numbers_from_cited_tests_and_the_persons_own_words_are_fine(run, company):
    share = 100 * _tested(company)["problem_in_group"]["removed_share"]
    text = f"It removes {share:.0f}% of the problem and leaves rush orders alone."
    _, log, _, _ = run(READ, SPLIT, submit("T1", text))
    assert "answer_rejected" not in types(log)


def _tested(company):
    agent, _, log, _ = make(company, SPLIT, submit("T1"))
    asyncio.run(agent.start(CASE.task.model_copy(update={"limits": ()})))
    return log.events[0].payload


def test_the_number_of_tests_is_limited(run):
    suppliers = ["edi", "email", "portal"]
    bands = ["low", "mid", "high"]
    many = [try_(rule(channel=c, amount_band=b)) for c in suppliers for b in bands]
    state, log, bench, model = run(many, SPLIT, NONE, words="")
    assert types(log).count("rules_tested") == FIRST_TESTS == len(bench.tests)
    assert "No tests left" in model.asked[1][0][-1].content


def test_a_rejection_with_a_comment_adds_a_limit_and_a_round(run):
    more = ("submit_limits", {"wishes": [
        {"words": "nothing by edi", "kind": "leave_alone", "group": {"channel": "edi"}},
        {"words": "be nice", "kind": "cannot_be_checked"},
    ]})  # fmt: skip
    state, log, bench, model = run(
        READ, SPLIT, STANDARD, submit("T1"), more, submit("T2"), WHOLE, NONE,
        decisions=[(False, "nothing by edi, and be nice")],
    )  # fmt: skip
    assert state["outcome"] == "no_good_rule"
    assert [li["type"] for li in state["task"]["limits"]] == ["leave_alone", "leave_alone"]
    assert not state["tests"]["T1"]["good"] and not state["tests"]["T2"]["good"]  # judged again
    reads = [e.payload["understood"] for e in log.events if e.type == "limits_read"]
    assert reads[1][1] == {"words": "be nice", "limit": None}
    assert "nothing by edi" in model.asked[5][0][-1].content


def test_a_rejected_set_is_not_proposed_again_and_two_rejections_end_it(run):
    state, log, bench, _ = run(
        SPLIT, STANDARD, submit("T1"), submit("T1"), submit("T2"), words="",
        decisions=[(False, ""), (False, "")],
    )  # fmt: skip
    assert "already rejected" in next(
        e.payload["problems"][0] for e in log.events if e.type == "answer_rejected"
    )
    assert state["outcome"] == "rejected" and bench.applied is None
    assert FIRST_TESTS + LATER_TESTS == 12


def test_a_waiting_run_continues_after_a_restart(company, tmp_path):
    path = str(tmp_path / "paused.sqlite")

    async def play():
        async with AsyncSqliteSaver.from_conn_string(path) as saver:
            agent, _, log, _ = make(company, READ, SPLIT, submit("T1"), saver=saver)
            await agent.start(CASE.task.model_copy(update={"limits": ()}), CASE.words)
        async with AsyncSqliteSaver.from_conn_string(path) as saver:
            later, _, log, bench = make(company, saver=saver, log=log)  # its tests are gone too
            state = await later.decide(True, last(log, "approval_requested"))
            return state, bench

    state, bench = asyncio.run(play())
    assert state["outcome"] == "applied" and bench.applied


def test_unreadable_limits_end_the_run_before_any_test(run):
    bad = ("submit_limits", {"wishes": [{"words": "not in the text", "kind": "leave_alone"}]})
    state, log, bench, _ = run(bad, bad)
    assert state["outcome"] == "inconclusive" and not bench.tests


def test_the_model_never_sees_what_is_planted(run):
    _, log, _, model = run(READ, WHOLE, SPLIT, submit())
    text = json.dumps([[m.content for m in asked[0]] for asked in model.asked])
    text += json.dumps([e.payload for e in log.events])
    assert not re.search(r"\b(faults?|planted|strength|scenarios?|p04)\b", text, re.I)
    assert '"channel": "portal"' not in model.asked[0][0][-1].content  # only the person's words


def test_the_form_for_limits_offers_only_what_the_log_has(company):
    form = limits_form("Leave X alone, at most 5", company.known())
    for wish in (
        {"words": "Leave X alone", "kind": "leave_alone", "group": {"supplier": "X"}},
        {"words": "Leave X alone", "kind": "leave_alone"},
        {"words": "at most 5", "kind": "most_invoices_held"},
        {"words": "at most 5", "kind": "approver_unavailable"},
    ):
        with pytest.raises(ValueError):
            form.model_validate({"wishes": [wish]})
    good = form.model_validate(
        {"wishes": [{"words": "at most  5", "kind": "most_invoices_held", "number": 5}]}
    )
    assert good.wishes[0].as_limit().invoices == 5


# Over HTTP


def test_a_person_asks_follows_and_approves_over_http(tmp_path):
    where = {"supplier": "Nordwind Metall", "priority": "rush"}
    fitting = ("test_rules", {"rules": [{"type": "require_goods_receipt", "scope": where}]})
    model = Script(fitting, submit("T1", "It fits exactly."))
    url = "/api/logs/s01/rules/repair"
    ask = {"problem": "paid_before_receipt", "group": where}
    with TestClient(create_app(tmp_path, lambda: model)) as client:
        assert client.post(url, json=ask | {"group": {}}).status_code == 422
        assert client.post(url, json=ask | {"group": {"supplier": "X"}}).status_code == 422
        assert client.post("/api/logs/claims/rules/repair", json=ask).status_code == 404
        run = client.post(url, json=ask).json()
        assert run["engine"] == "repair" and run["problem"] == "paid_before_receipt"
        waiting = until(client, run["id"], "waiting")
        name = waiting["events"][-1]["payload"]["change_id"]
        tests = client.get("/api/logs/s01/rules").json()
        assert [t["by"] for t in tests["tests"]] == ["agent"] and tests["applied"] is None

    with TestClient(create_app(tmp_path, lambda: Script())) as client:  # restarted meanwhile
        path = f"/api/runs/{run['id']}/decision"
        assert client.post(path, json={"change_id": "x", "approved": True}).status_code == 409
        assert client.post(path, json={"change_id": name, "approved": True}).status_code == 202
        assert until(client, run["id"], "finished")["outcome"] == "applied"
        assert client.get("/api/logs/s01/rules").json()["applied"] == name


def until(client, run_id, status):
    for _ in range(300):
        run = client.get(f"/api/runs/{run_id}").json()
        if run["status"] == status:
            return run
        time.sleep(0.1)
    raise AssertionError(f"Still {run['status']}: {run['events'][-1:]}")


def test_without_a_key_nothing_is_started(tmp_path):
    def no_model():
        raise ModelUnavailable("No key.")

    ask = {"problem": "late_payment", "group": {"approver": "Approver B"}}
    with TestClient(create_app(tmp_path, no_model)) as client:
        assert client.post("/api/logs/s03/rules/repair", json=ask).status_code == 503
        assert client.get("/api/runs").json() == []


def test_plain_search_needs_a_model_only_to_read_limits(tmp_path):
    where = {"supplier": "Nordwind Metall", "priority": "rush"}
    ask = {"problem": "paid_before_receipt", "group": where}
    words = "At most 9 invoices by hand. Leave edi alone."
    read = ("submit_limits", {"wishes": [
        {"words": "At most 9 invoices by hand", "kind": "most_invoices_held", "number": 9},
        {"words": "Leave edi alone", "kind": "leave_alone", "group": {"channel": "edi"}},
    ]})  # fmt: skip
    url, models = "/api/logs/s01/rules/search", [Script(read)]

    def connect():
        if not models:
            raise ModelUnavailable("No key.")
        return models.pop()

    with TestClient(create_app(tmp_path, connect)) as client:
        strict = client.post(url, json=ask | {"limits": words}).json()
        assert [u["limit"]["type"] for u in strict["understood"]] == [
            "most_invoices_held", "leave_alone",
        ]  # fmt: skip
        assert strict["found"] is None  # too many of the group's orders come by edi
        assert client.post(url, json=ask | {"limits": words}).status_code == 503
        free = client.post(url, json=ask).json()
        found = next(t for t in free["tests"] if t["id"] == free["found"])
        assert found["rules"] == [{"type": "require_goods_receipt", "scope": where}]
        assert {t["by"] for t in free["tests"]} == {"search"} and free["applied"] is None
