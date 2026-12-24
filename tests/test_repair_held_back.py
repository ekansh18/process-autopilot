"""The held-back repair cases are fair. No agent may be tuned on them."""

import pytest
from repair_checks import assert_fair

from autopilot.evals.repair_cases import HELD_BACK, PRACTICE
from autopilot.sim.limits import judge
from autopilot.sim.repair import Company
from autopilot.sim.search import obvious


@pytest.mark.parametrize("case", HELD_BACK.values(), ids=HELD_BACK)
def test_has_a_right_answer(case):
    assert_fair(case)


def test_the_obvious_rule_is_enough_for_some_but_not_for_all():
    picked = ("r01", "r02", "r05", "r10")
    good = {
        i: judge(Company(HELD_BACK[i].scenario), HELD_BACK[i].task, obvious(HELD_BACK[i].task), 1)
        for i in picked
    }
    assert [good[i]["good"] for i in picked] == [False, True, False, True]


def test_practice_and_held_back_share_nothing():
    assert not {c.seed for c in PRACTICE.values()} & {c.seed for c in HELD_BACK.values()}
    assert not {c.words for c in PRACTICE.values() if c.words} & {
        c.words for c in HELD_BACK.values()
    }
    assert (len(PRACTICE), len(HELD_BACK)) == (8, 16)
    assert sum(not c.answer for c in HELD_BACK.values()) == 5
