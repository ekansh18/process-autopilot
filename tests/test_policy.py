import pytest
from pydantic import TypeAdapter, ValidationError

from autopilot.domain import Scope, amount_band
from autopilot.sim.policy import (
    EnableDuplicateCheck,
    Policy,
    PolicyChange,
    ReassignApprovers,
    RequireGoodsReceipt,
)

ORDER = {"supplier": "Nordwind Metall", "priority": "rush", "channel": "email"}


def test_empty_scope_matches_everything():
    assert Scope().matches(ORDER)


def test_every_set_field_must_match():
    assert Scope(supplier="Nordwind Metall", priority="rush").matches(ORDER)
    assert not Scope(supplier="Nordwind Metall", priority="standard").matches(ORDER)


def test_scope_as_dict_leaves_out_empty_fields():
    assert Scope(priority="rush").as_dict() == {"priority": "rush"}


@pytest.mark.parametrize(
    "amount, band", [(999.99, "low"), (1_000, "mid"), (9_999.99, "mid"), (10_000, "high")]
)
def test_amount_band_edges(amount, band):
    assert amount_band(amount) == band


@pytest.mark.parametrize(
    "change",
    [
        RequireGoodsReceipt(scope=Scope(priority="rush")),
        EnableDuplicateCheck(scope=Scope(channel="email")),
        ReassignApprovers(amount_band="high", approvers=("Approver C",)),
    ],
)
def test_change_returns_new_policy_and_is_idempotent(change):
    original = Policy()
    changed = original.with_change(change)
    assert original == Policy()
    assert changed != original
    assert changed.with_change(change) == changed


def test_reassign_replaces_only_that_band():
    changed = Policy().with_change(ReassignApprovers(amount_band="high", approvers=("Approver C",)))
    assert changed.approvers["high"] == ("Approver C",)
    assert changed.approvers["low"] == Policy().approvers["low"]


@pytest.mark.parametrize("approvers", [(), ("Nobody",)])
def test_reassign_rejects_empty_or_unknown_approvers(approvers):
    with pytest.raises(ValidationError):
        ReassignApprovers(amount_band="high", approvers=approvers)


def test_unknown_fields_and_change_types_are_rejected():
    adapter = TypeAdapter(PolicyChange)
    with pytest.raises(ValidationError):
        Scope(colour="red")
    with pytest.raises(ValidationError):
        adapter.validate_python({"type": "delete_supplier", "scope": {}})
