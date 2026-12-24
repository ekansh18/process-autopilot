"""Score repairs on cases with known limits.

  python -m autopilot.evals.repair --system search      offline
  python -m autopilot.evals.repair --system agent       model from .env; continues if run again
  python -m autopilot.evals.repair --table              show results so far, run nothing

A case counts as right if the rules are good enough in the next six months, which nobody tested on,
with the limits as they were meant. Where no set is good enough, "no good rule" is right.
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import Field, TypeAdapter, model_validator

from autopilot.agents import prompts
from autopilot.agents.events import EventLog
from autopilot.agents.graph import hand_over
from autopilot.agents.llm import ChatModel, Model, ModelUnavailable
from autopilot.agents.repair import REPAIRER, RepairAgent
from autopilot.agents.schemas import _Strict
from autopilot.evals.repair_cases import HELD_BACK, PRACTICE, RepairCase
from autopilot.evals.runner import load
from autopilot.settings import ROOT, Settings
from autopilot.sim.bench import Bench
from autopilot.sim.limits import Limit, Task, judge, situation
from autopilot.sim.policy import PolicyChange
from autopilot.sim.repair import MAX_RULES, RULES, Company, Rules, check_rules
from autopilot.sim.search import obvious, search

SPLITS = {"practice": PRACTICE, "held-back": HELD_BACK}
LIMITS = TypeAdapter(tuple[Limit, ...])
NONE = "no_good_rule"

ONE_ANSWER = (
    REPAIRER.partition("How to work:")[0]
    + """You can't test anything. Work it out from the situation and answer once with submit_rules.
If the limits rule out every good set, say that there is none."""
)


class Rough(_Strict):
    """A set of rules, or that no good one exists."""

    good_rule: bool = Field(description="False if no set of rules is good enough.")
    rules: list[PolicyChange] = Field(default=[], max_length=MAX_RULES)

    @model_validator(mode="after")
    def _consistent(self) -> "Rough":
        if self.good_rule != bool(self.rules):
            raise ValueError("Give rules if good_rule is true, and only then.")
        return self


def without_limits(task: Task) -> Task:
    return task.model_copy(update={"limits": ()})


def _answer(rules: Rules | None, **more) -> dict:
    return {"rules": rules, "outcome": "rules" if rules else NONE, "requests": 0} | more


async def with_obvious(case: RepairCase, company: Company, model: Model, log: EventLog) -> dict:
    return _answer(obvious(case.task), tests=0)


async def with_search(case: RepairCase, company: Company, model: Model, log: EventLog) -> dict:
    """Can't read, so it doesn't know the limits."""
    rules, tests = search(company, without_limits(case.task))
    return _answer(rules, tests=tests)


async def with_limits_given(case: RepairCase, company: Company, model: Model, log) -> dict:
    """Gets the limits as data: the best that can be expected."""
    rules, tests = search(company, case.task)
    return _answer(rules, tests=tests)


async def with_one_answer(case: RepairCase, company: Company, model: Model, log) -> dict:
    task = without_limits(case.task)
    parts = [
        prompts.tag("task", task.model_dump(mode="json", exclude_none=True)),
        prompts.tag("the_person_wrote", case.words or "(no limits)"),
        prompts.tag("situation", situation(company, task)),
    ]
    messages = [SystemMessage(ONE_ANSWER), HumanMessage("\n".join(parts))]
    rough, requests = await hand_over(model, "submit_rules", Rough, messages)
    if rough is None:
        return _answer(None, outcome="inconclusive", requests=requests, tests=0)
    return _answer(tuple(rough.rules) or None, requests=requests, tests=0)


async def with_agent(case: RepairCase, company: Company, model: Model, log: EventLog) -> dict:
    """Up to the point where a person would decide. Also notes how it understood the limits, and
    what plain search makes of the same limits."""
    state = await RepairAgent(Bench(company), model, log).start(
        without_limits(case.task), case.words
    )
    result, tests = state["result"], state["tests"]
    proposed = result and not state["outcome"] and result["test_id"]
    limits = LIMITS.validate_python(state["task"].get("limits", ()))
    task = case.task.model_copy(update={"limits": limits})
    return {
        "rules": RULES.validate_python(tests[proposed]["rules"]) if proposed else None,
        "outcome": "rules" if proposed else state["outcome"],
        "requests": state["llm_calls"],
        "tests": max(0, len(tests) - 1),
        "understood": _same(limits, case.limits),
        "limits": LIMITS.dump_python(limits, mode="json", exclude_none=True),
        "sent_back": sum(e.type == "answer_rejected" for e in log.events),
        "search_after_reading": search(company, task)[0],
    }


SYSTEMS = {
    "obvious": with_obvious,
    "one-answer": with_one_answer,
    "search": with_search,
    "agent": with_agent,
    "search-given-limits": with_limits_given,
}
OFFLINE = {"obvious", "search", "search-given-limits"}


def _same(read: Sequence[Limit], meant: Sequence[Limit]) -> bool:
    return {li.model_dump_json() for li in read} == {li.model_dump_json() for li in meant}


def score(case: RepairCase, company: Company, outcome: str, rules: Rules | None) -> dict:
    if rules is None:
        return {"right": outcome == NONE and not case.answer, "next_period": None}
    try:
        checked = check_rules(rules, company.known())
    except ValueError as error:  # only possible without tests
        return {"right": False, "next_period": None, "invalid": str(error)}
    found = judge(company, case.task, checked, period=1)
    return {"right": found["good"], "next_period": found}


async def run_all(
    cases: Sequence[RepairCase], system: str, model: Model | None, path: Path, at_once: int = 3
) -> str | None:
    """Returns why it stopped early, or None when every case is finished."""
    done = {row["case"] for row in load(path)}
    path.parent.mkdir(parents=True, exist_ok=True)
    slots, stopped = asyncio.Semaphore(at_once), []

    async def one(case: RepairCase) -> None:
        async with slots:
            if stopped:
                return
            steps = path.parent / "steps" / path.stem / f"{case.id}.jsonl"
            steps.unlink(missing_ok=True)  # left over from an interrupted attempt
            company = Company(case.scenario)
            try:
                answer = await SYSTEMS[system](case, company, model, EventLog(case.id, steps))
            except ModelUnavailable as error:  # includes the daily limit
                stopped.append(str(error))
                return
            row = {"case": case.id, "model": model.name if model else None}
            row |= score(case, company, answer["outcome"], answer["rules"]) | answer
            if "search_after_reading" in answer:
                after = answer["search_after_reading"]
                row["right_with_search"] = score(case, company, NONE, after)["right"]
            with path.open("a") as file:
                file.write(json.dumps(row, default=_plain) + "\n")

    await asyncio.gather(*(one(c) for c in cases if c.id not in done))
    return stopped[0] if stopped else None


def _plain(value):
    return value.model_dump(mode="json", exclude_none=True)


def table(folder: Path, cases: dict[str, RepairCase]) -> str:
    lines = ["| Way | " + " | ".join(cases) + " | Right |", "|---|" + "---|" * (len(cases) + 1)]
    for path in sorted(folder.glob("*.jsonl")):
        rows = {r["case"]: r for r in load(path)}
        for key, name in (("right", path.stem), ("right_with_search", "limits read, then search")):
            if any(key in r for r in rows.values()):
                marks = ["" if c not in rows else "✓" if rows[c][key] else "✗" for c in cases]
                total = sum(bool(r.get(key)) for r in rows.values())
                lines.append(f"| {name} | {' | '.join(marks)} | {total} of {len(rows)} |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--system", choices=SYSTEMS)
    parser.add_argument("--split", choices=SPLITS, default="practice")
    parser.add_argument("--only", nargs="+", metavar="ID", help="just these cases")
    parser.add_argument("--table", action="store_true")
    args = parser.parse_args()
    folder, cases = ROOT / "data" / "evals" / f"repair-{args.split}", SPLITS[args.split]
    stopped = None
    if args.system and not args.table:
        model = None if args.system in OFFLINE else ChatModel(Settings())
        chosen = [c for c in cases.values() if not args.only or c.id in args.only]
        stopped = asyncio.run(run_all(chosen, args.system, model, folder / f"{args.system}.jsonl"))
    print(table(folder, cases))
    if stopped:
        sys.exit(f"\nStopped: {stopped} Finished cases are saved. Run again to continue.")


if __name__ == "__main__":
    try:
        main()
    except ModelUnavailable as error:
        sys.exit(f"Stopped: {error}")
    except ValueError as error:
        sys.exit(f"Invalid settings: {error}")
