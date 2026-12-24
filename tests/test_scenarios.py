"""The planted cause must be the only right answer, or the evaluation would be unfair."""

from functools import cache

import pytest

from autopilot.domain import PROBLEM_KINDS, Scope
from autopilot.mining.cases import build_cases
from autopilot.sim.notes import PATTERN_NOTES
from autopilot.sim.scenarios import DEV_SCENARIOS, HELD_BACK_SCENARIOS

ALL = [*DEV_SCENARIOS.values(), *HELD_BACK_SCENARIOS.values()]
PATTERNS = [(s, p) for s in ALL for p in (s.fault, s.allowed) if p]


def test_basic_held_back_scenarios_are_balanced():
    kinds = [
        s.fault.kind if s.fault else None
        for s in HELD_BACK_SCENARIOS.values()
        if s.level == "basic"
    ]
    assert len(kinds) == 12
    assert all(kinds.count(kind) == 3 for kind in (*PROBLEM_KINDS, None))


def hard_type(s):
    if s.allowed:
        return "allowed and real" if s.fault else "allowed"
    return "noise" if s.noise else s.fault.notes


def test_each_hard_type_is_practised_once_and_held_back_twice():
    types = {"allowed", "allowed and real", "not_agreed", "injection", "noise"}
    for group, times in ((DEV_SCENARIOS, 1), (HELD_BACK_SCENARIOS, 2)):
        found = [hard_type(s) for s in group.values() if s.level == "hard"]
        assert sorted(found) == sorted(list(types) * times)


@pytest.mark.parametrize("scenario", [s for s in ALL if s.level == "hard"], ids=lambda s: s.id)
def test_hard_scenarios_are_what_they_claim(scenario):
    cases = cases_of(scenario.id)
    totals = {kind: cases[kind].sum() for kind in PROBLEM_KINDS}
    if scenario.allowed and scenario.fault:
        assert totals[scenario.allowed.kind] > 1.2 * totals[scenario.fault.kind]
    if scenario.noise:
        ((noisy, _),) = scenario.noise.items()
        assert totals[noisy] > 1.2 * totals[scenario.fault.kind]
    for pattern in (scenario.fault, scenario.allowed):
        if not pattern:
            continue
        mask = cases.apply(pattern.cause.matches, axis=1)
        assert cases.loc[mask, pattern.kind].sum() >= 20
        noted = cases.loc[mask & cases[pattern.kind], "note"].isin(
            PATTERN_NOTES.get(pattern.notes, {}).get(pattern.kind, ())
        )
        assert noted.sum() >= 12 or pattern.notes == "none"


def test_no_scenario_repeats_another():
    assert len({s.seed for s in ALL}) == len(ALL)
    causes = [(p.kind, p.cause) for _, p in PATTERNS]
    assert len(set(causes)) == len(causes)




@cache
def cases_of(scenario_id):
    return build_cases(next(s for s in ALL if s.id == scenario_id).simulate())


@pytest.mark.parametrize("scenario, pattern", PATTERNS, ids=lambda v: getattr(v, "id", ""))
def test_every_part_of_the_cause_is_needed(scenario, pattern):
    rows = cases_of(scenario.id).to_dict("records")
    cause = pattern.cause.as_dict()
    exact = sum(pattern.cause.matches(r) for r in rows)
    assert exact >= 50
    for dimension in cause:
        looser = Scope(**{k: v for k, v in cause.items() if k != dimension})
        # Orders that fit the looser cause but not the true one. They stay healthy, which is
        # the evidence that this dimension matters, so there must be enough of them.
        contrast = sum(looser.matches(r) for r in rows) - exact
        assert contrast >= 50, f"{dimension} is redundant"
