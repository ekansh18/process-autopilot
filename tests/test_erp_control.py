import pytest

from autopilot.domain import Scope
from autopilot.sim.control import Approval, ApprovalMissing, ErpControl, change_id
from autopilot.sim.policy import EnableDuplicateCheck, Policy, RequireGoodsReceipt
from autopilot.sim.scenarios import DEV_SCENARIOS

FIX = RequireGoodsReceipt(scope=Scope(supplier="Nordwind Metall", priority="rush"))
OTHER = RequireGoodsReceipt(scope=Scope(supplier="Nordwind Metall"))


@pytest.fixture(scope="module")
def erp():
    return ErpControl(DEV_SCENARIOS["s01"])


def test_same_change_has_same_id_and_other_changes_differ():
    assert change_id(FIX) == change_id(FIX.model_copy())
    assert change_id(FIX) != change_id(OTHER)
    assert change_id(EnableDuplicateCheck(scope=FIX.scope)) != change_id(FIX)


@pytest.mark.parametrize(
    "approval",
    [
        None,
        Approval(change_id=change_id(FIX), approved=False),
        Approval(change_id=change_id(OTHER), approved=True),
    ],
)
def test_nothing_is_applied_without_approval_of_that_exact_fix(erp, approval):
    with pytest.raises(ApprovalMissing):
        erp.apply(Policy(), FIX, approval)


def test_applying_twice_changes_nothing_more(erp):
    approval = Approval(change_id=change_id(FIX), approved=True)
    once = erp.apply(Policy(), FIX, approval)
    assert once.goods_receipt_required == (FIX.scope,)
    assert erp.apply(once, FIX, approval) == once


def test_trial_compares_the_same_period_and_changes_nothing(erp):
    policy = Policy()
    result = erp.trial(policy, FIX)
    before, after = result["before"], result["after"]
    assert before["orders"] == after["orders"] == 1500
    assert after["paid_before_receipt"] <= 0.3 * before["paid_before_receipt"]
    assert after["late_payment"] == before["late_payment"]
    assert after["mean_days_to_pay"] > before["mean_days_to_pay"]
    assert policy == Policy()
