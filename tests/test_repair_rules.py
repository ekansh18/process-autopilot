"""Sets of rules: what they do to honest orders, and that only a tested, approved set is applied."""

import json

import pytest
from fastapi.testclient import TestClient

from autopilot.agents.llm import ModelUnavailable
from autopilot.api.app import create_app
from autopilot.domain import Scope
from autopilot.mining.cases import build_cases
from autopilot.sim.control import Approval, ApprovalMissing
from autopilot.sim.erp import workload
from autopilot.sim.policy import (
    EnableDuplicateCheck,
    Policy,
    ReassignApprovers,
    RequireGoodsReceipt,
)
from autopilot.sim.repair import Company, check_rules, rules_id, with_rules
from autopilot.sim.scenarios import DEV_SCENARIOS


def receipt(**scope):
    return RequireGoodsReceipt(scope=Scope(**scope))


def twice(**scope):
    return EnableDuplicateCheck(scope=Scope(**scope))


def approve(band, *names):
    return ReassignApprovers(amount_band=band, approvers=[f"Approver {n}" for n in names])


@pytest.fixture(scope="module")
def companies():
    return {s: Company(DEV_SCENARIOS[s]) for s in ("s01", "s02", "s03")}


def test_without_rules_side_effects_change_nothing():
    plain, with_effects = (DEV_SCENARIOS["s03"].simulate(side_effects=on) for on in (False, True))
    assert plain.events.equals(with_effects.events)


def test_a_broader_receipt_rule_slows_down_more_honest_orders(companies):
    sets = [{"supplier": "Nordwind Metall", "priority": "rush"}, {"supplier": "Nordwind Metall"}, {}]
    effects = [companies["s01"].test((receipt(**scope),)) for scope in sets]
    slowed = [e["honest_orders_slowed"] for e in effects]
    assert 0 < slowed[0] < slowed[1] < slowed[2]
    assert all(e["problems"]["paid_before_receipt"]["after"] <= 10 for e in effects)
    assert not any(e["invoices_held"] for e in effects)


def test_a_broader_duplicate_check_holds_more_invoices(companies):
    narrow, broad = (
        companies["s02"].test((rule,))
        for rule in (twice(supplier="Kestrel Packaging", channel="email"), twice())
    )
    assert 0 < narrow["invoices_held"] < broad["invoices_held"]
    assert narrow["work"] == broad["work"]


@pytest.mark.parametrize("rule", [receipt(supplier="Nordwind Metall"), twice(channel="email")])
def test_orders_outside_the_group_do_not_notice_a_rule(rule):
    scenario = DEV_SCENARIOS["s01"]
    before, after = (
        scenario.simulate(policy, side_effects=True)
        for policy in (Policy(), with_rules((rule,)))
    )
    a, b = build_cases(before), build_cases(after)
    outside = [o for o, row in a.iterrows() if not rule.scope.matches(row)]
    assert len(outside) > 500 and a.loc[outside].equals(b.loc[outside])


def test_overloading_someone_makes_the_obvious_rule_fail(companies):
    """Approver B is slow with high amounts. Without B, D gets half as much work again."""
    late = {}
    for names in (("C", "D"), ("A", "C", "D")):
        effects = companies["s03"].test((approve("high", *names),))
        late[names] = effects["problems"]["late_payment"]["after"]
    assert late[("A", "C", "D")] < 20 < 50 < late[("C", "D")] < 81
    work = companies["s03"].test((approve("high", "C", "D"),))["work"]
    assert work["Approver D"]["after"] > 1.25 * work["Approver D"]["before"]


def test_work_counts_every_order_once():
    assert sum(workload(103, Policy()).values()) == 1500


def test_sets_that_make_no_sense_are_explained(companies):
    known = companies["s01"].known()
    for rules, why in [
        ([], "between 1 and 3"),
        ([receipt()] * 4, "between 1 and 3"),
        ([approve("mid", "A"), approve("mid", "B")], "same amounts"),
        ([approve("mid", "A", "A")], "twice"),
        ([receipt(supplier="Nobody")], "Unknown value"),
    ]:
        with pytest.raises(ValueError, match=why):
            check_rules(rules, known)


def test_the_order_of_rules_and_approvers_does_not_matter(companies):
    known = companies["s01"].known()
    a = check_rules([receipt(channel="edi"), approve("mid", "B", "A")], known)
    b = check_rules([approve("mid", "A", "B"), receipt(channel="edi"), receipt(channel="edi")], known)
    assert a == b and rules_id(a) == rules_id(b) != rules_id(a[:1])


def test_only_a_tested_and_approved_set_is_applied(companies):
    company, rules, other = companies["s01"], (receipt(channel="edi"),), (receipt(),)
    name = rules_id(rules)
    yes = Approval(change_id=name, approved=True)
    for tested, approval in [
        ([], yes), ([name], None), ([name], Approval(change_id=name, approved=False)),
        ([name], Approval(change_id=rules_id(other), approved=True)),
    ]:  # fmt: skip
        with pytest.raises(ApprovalMissing):
            company.apply(rules, approval, tested)
    assert company.apply(rules, yes, [name]).goods_receipt_required == (rules[0].scope,)


# Over HTTP


def no_model():
    raise ModelUnavailable("No key.")


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, no_model)) as client:
        yield client


URL = "/api/logs/s01/rules"
RULE = {"type": "require_goods_receipt", "scope": {"supplier": "Nordwind Metall"}}
ANOTHER = {"type": "enable_duplicate_check", "scope": {"channel": "edi"}}


def test_a_person_tests_applies_undoes_and_starts_again(client, tmp_path):
    empty = client.get(URL).json()
    assert empty["tests"] == [] and empty["applied"] is None and empty["next_period"] is None
    assert empty["choices"]["approvers"]["low"] == ["Approver A", "Approver B"]

    first = client.post(f"{URL}/tests", json={"rules": [RULE]}).json()
    assert client.post(f"{URL}/tests", json={"rules": [RULE]}).json()["id"] == first["id"]
    both = client.post(f"{URL}/tests", json={"rules": [RULE, ANOTHER]}).json()
    assert [len(t["rules"]) for t in both["tests"]] == [1, 2] and both["tests"][0]["by"] == "you"

    applied = client.post(f"{URL}/apply", json={"id": first["id"]}).json()
    problem = applied["next_period"]["problems"]["paid_before_receipt"]
    assert applied["applied"] == first["id"] and problem["after"] < 0.3 * problem["before"]

    with TestClient(create_app(tmp_path, no_model)) as later:  # the program was restarted
        assert later.get(URL).json() == applied

    assert client.post(f"{URL}/undo").json()["applied"] is None
    assert client.post(f"{URL}/restart").json()["tests"] == []


def test_the_page_refuses_what_makes_no_sense(client):
    assert client.post(f"{URL}/apply", json={"id": "123456789abc"}).status_code == 404
    for rules in ([], [RULE] * 4, [{"type": "delete_all"}], [RULE | {"scope": {"supplier": "X"}}],
                  [RULE | {"scope": {"colour": "red"}}]):  # fmt: skip
        assert client.post(f"{URL}/tests", json={"rules": rules}).status_code == 422
    own = client.get("/api/logs/claims/rules")
    assert own.status_code == 404 and "no system behind it" in own.json()["detail"]
    assert client.get("/api/logs/h01/rules").status_code == 404  # test cases stay hidden


def test_a_damaged_or_changed_file_is_not_trusted(client, tmp_path):
    name = client.post(f"{URL}/tests", json={"rules": [RULE]}).json()["id"]
    client.post(f"{URL}/apply", json={"id": name})
    file = tmp_path / "rules" / "s01.json"
    saved = json.loads(file.read_text())
    saved["tests"][0]["rules"][0]["scope"] = {}  # now a rule for every order
    for text in (json.dumps(saved), "{", "[]"):
        file.write_text(text)
        with TestClient(create_app(tmp_path, no_model)) as later:
            state = later.get(URL).json()
            assert state["tests"] == [] and state["applied"] is None


def test_nothing_says_what_is_planted(client):
    client.post(f"{URL}/tests", json={"rules": [RULE]})
    text = client.get(URL).text
    assert not any(word in text for word in ("fault", "strength", "planted", "cause"))
