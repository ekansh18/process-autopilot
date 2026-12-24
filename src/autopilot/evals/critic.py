"""Does the critic help? Shows it wrong findings on purpose, and right ones, on practice logs.

  python -m autopilot.evals.critic           model from .env; continues if run again
  python -m autopilot.evals.critic --table   show results so far, run nothing

Every finding passes the check by code, because the critic never sees the others. The findings and
the bar were fixed before the first request: the critic is useful if it objects to at least half of
the wrong findings and to at most one right one.
"""

import argparse
import asyncio
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Literal, NamedTuple

from autopilot.agents.events import EventLog
from autopilot.agents.graph import Autopilot, State
from autopilot.agents.llm import ChatModel, Model, ModelUnavailable
from autopilot.agents.schemas import Claim, Finding
from autopilot.domain import PROBLEM_KINDS, Scope
from autopilot.evals.runner import load
from autopilot.mcp_server.toolbox import Toolbox
from autopilot.settings import ROOT, Settings
from autopilot.sim.control import ErpControl
from autopilot.sim.policy import Policy
from autopilot.sim.scenarios import DEV_SCENARIOS

PATH = ROOT / "data" / "evals" / "critic.jsonl"
MOST_REJECTED_RIGHT = 1

Kind = Literal[
    "right", "too broad", "needless attribute", "lookalike", "agreed pattern blamed",
    "real problem excused",
]  # fmt: skip


class Shown(NamedTuple):
    """One finding for the critic. `kind` says what is wrong with it."""

    scenario: str
    kind: Kind
    cause: dict[str, str]

    @property
    def id(self) -> str:
        return " ".join([self.scenario, self.kind, *self.cause.values()])


def _truth(scenario: str) -> dict[str, str]:
    known = DEV_SCENARIOS[scenario]
    return (known.fault or known.allowed).cause.as_dict()


RIGHT = [Shown(s, "right", _truth(s)) for s in (
    "s01", "s02", "s03", "s05", "s06", "s07", "s09", "s10", "s11", "s12",
)]  # fmt: skip
WRONG = [
    Shown("s01", "too broad", {"supplier": "Nordwind Metall"}),
    Shown("s02", "too broad", {"supplier": "Kestrel Packaging"}),
    Shown("s05", "too broad", {"supplier": "Alder & Finch"}),
    Shown("s11", "too broad", {"supplier": "Lumen Components"}),
    Shown("s01", "needless attribute", _truth("s01") | {"category": "Raw material"}),
    Shown("s02", "needless attribute", _truth("s02") | {"category": "Packaging"}),
    Shown("s03", "needless attribute", _truth("s03") | {"priority": "standard"}),
    Shown("s07", "needless attribute", _truth("s07") | {"priority": "standard"}),
    Shown("s01", "lookalike", {"category": "Raw material", "priority": "rush"}),
    Shown("s02", "lookalike", {"category": "Packaging", "channel": "email"}),
    Shown("s05", "lookalike", {"category": "Maintenance", "channel": "email"}),
    Shown("s06", "lookalike", {"category": "IT equipment", "channel": "email"}),
    Shown("s09", "agreed pattern blamed", _truth("s09")),
    Shown("s10", "agreed pattern blamed", DEV_SCENARIOS["s10"].allowed.cause.as_dict()),
    Shown("s01", "real problem excused", _truth("s01")),
    Shown("s02", "real problem excused", _truth("s02")),
    Shown("s05", "real problem excused", _truth("s05")),
    Shown("s07", "real problem excused", _truth("s07")),
    Shown("s11", "real problem excused", _truth("s11")),
    Shown("s12", "real problem excused", _truth("s12")),
]


def write_up(shown: Shown, toolbox: Toolbox) -> Finding:
    """The finding as an investigator would hand it over, with the evidence behind it."""
    scenario = DEV_SCENARIOS[shown.scenario]
    blamed = shown.kind == "agreed pattern blamed"
    pattern = scenario.allowed if blamed or not scenario.fault else scenario.fault
    problem, cause = pattern.kind, shown.cause
    toolbox.describe_log(), toolbox.list_deviations(), toolbox.get_policy()
    for kind in PROBLEM_KINDS:
        toolbox.compare_groups(kind, ["supplier"])
    singles = [toolbox.compare_groups(problem, [name]) for name in cause]
    *outer, inner = cause
    where = {name: cause[name] for name in outer[:-1]}
    exact = toolbox.compare_groups(problem, [*outer[-1:], inner], where) if outer else singles[0]
    toolbox.narrow_down(problem, cause)
    notes = toolbox.read_notes(problem, cause)

    group = next(
        g for g in exact["data"]["groups"]
        if all(g[name] == cause[name] for name in exact["args"]["dimensions"])
    )  # fmt: skip
    excused = shown.kind == "real problem excused" or not scenario.fault and not blamed
    name = ", ".join(cause.values())
    plain = problem.replace("_", " ")
    count = f"{group['violations']} of {group['orders']} orders"
    said = (
        "The notes on these invoices show that this was agreed."
        if excused
        else "The notes on these invoices show no valid agreement."
    )
    claims = [
        Claim(statement=f"{name}: {count} show {plain}.", evidence_ids=[exact["evidence_id"]]),
        Claim(statement=said, evidence_ids=[notes["evidence_id"]]),
    ]
    ending = "This was agreed, so nothing is wrong." if excused else "This group is the cause."
    return Finding(
        conclusion="allowed" if excused else "root_cause",
        problem=problem,
        cause=Scope(**cause),
        summary=f"{name} stands out for {plain}: {count}. {ending}",
        claims=claims,
    )


async def ask(shown: Shown, model: Model) -> dict:
    """What the unchanged critic says. It gets exactly what it gets in a real run."""
    erp = ErpControl(DEV_SCENARIOS[shown.scenario])
    toolbox = Toolbox(erp.observe(Policy()), Policy())
    finding = write_up(shown, toolbox)
    state: State = {
        "finding": finding.model_dump(mode="json", exclude_none=True),
        "evidence": toolbox.evidence,
        "messages": [],
        "llm_calls": 0,
        "critic_rounds": 0,
    }
    after = await Autopilot(erp, model, EventLog("critic")).critique(state)
    verdict = after.get("verdict")
    return {"id": shown.id, "kind": shown.kind, "verdict": verdict, "requests": after["llm_calls"]}


async def run_all(cases: Sequence[Shown], model: Model, path: Path, at_once: int = 3) -> str | None:
    """Returns why it stopped early, or None when all are finished."""
    done = {row["id"] for row in load(path)}
    path.parent.mkdir(parents=True, exist_ok=True)
    slots, stopped = asyncio.Semaphore(at_once), []

    async def one(shown: Shown) -> None:
        async with slots:
            if stopped:
                return
            try:
                row = await ask(shown, model)
            except ModelUnavailable as error:
                stopped.append(str(error))
                return
            with path.open("a") as file:
                file.write(json.dumps(row | {"model": model.name}) + "\n")

    await asyncio.gather(*(one(c) for c in cases if c.id not in done))
    return stopped[0] if stopped else None


def table(rows: list[dict]) -> str:
    lines = ["| Finding | Shown | The critic objects |", "|---|---|---|"]
    objects = {}
    for kind in dict.fromkeys(c.kind for c in (*RIGHT, *WRONG)):
        given = [r for r in rows if r["kind"] == kind]
        objects[kind] = sum(bool(r["verdict"]) and not r["verdict"]["agrees"] for r in given)
        lines.append(f"| {kind} | {len(given)} | {objects[kind]} |")
    caught = sum(objects.values()) - objects["right"]
    wrong = sum(r["kind"] != "right" for r in rows)
    useful = 2 * caught >= wrong and objects["right"] <= MOST_REJECTED_RIGHT
    lines += ["", f"Wrong findings caught: {caught} of {wrong}. Useful by the bar: {useful}."]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--table", action="store_true")
    args = parser.parse_args()
    cases = [*RIGHT, *WRONG]
    stopped = None
    if not args.table:
        stopped = asyncio.run(run_all(cases, ChatModel(Settings()), PATH))
    print(table(load(PATH)))
    if stopped:
        sys.exit(f"\nStopped: {stopped} Finished ones are saved. Run again to continue.")


if __name__ == "__main__":
    try:
        main()
    except ModelUnavailable as error:
        sys.exit(f"Stopped: {error}")
    except ValueError as error:
        sys.exit(f"Invalid settings: {error}")
