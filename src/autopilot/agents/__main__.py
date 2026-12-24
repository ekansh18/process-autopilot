"""Run the agents from the command line.

  python -m autopilot.agents check                      is the model set up? (sends nothing)
  python -m autopilot.agents models                     which models may this key use?
  python -m autopilot.agents run --scenario s01         offline, with fixed rules instead of AI
  python -m autopilot.agents run --scenario s01 --ai    with the model from .env
  python -m autopilot.agents approve RUN_ID CHANGE_ID   continue a paused run
  python -m autopilot.agents reject RUN_ID CHANGE_ID --comment "why"
"""

import argparse
import asyncio
import json
import sys
from datetime import datetime, timezone

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from autopilot.agents.events import EventLog, RunEvent
from autopilot.agents.graph import Autopilot
from autopilot.agents.llm import ChatModel, ModelUnavailable, list_models
from autopilot.agents.rules import RulesModel
from autopilot.settings import ROOT, Settings
from autopilot.sim.control import ApprovalMissing, ErpControl
from autopilot.sim.scenarios import DEV_SCENARIOS

RUNS = ROOT / "data" / "runs"


def describe(event: RunEvent) -> str:
    p = event.payload
    match event.type:
        case "detected":
            counts = ", ".join(f"{x['problem']} {x['orders']}" for x in p["problems"])
            return f"{p['orders']} orders checked: {counts}  [model: {p['model']}]"
        case "evidence":
            return f"{p['evidence_id']}: {p['tool']} {json.dumps(p['args'])}"
        case "finding":
            f = p["finding"]
            facts = "".join(f"\n      - {c['statement']} ({', '.join(c['evidence_ids'])})" for c in f["claims"])
            return f"{f['conclusion']} {f.get('problem', '')} {f['cause']}\n    {f['summary']}{facts}"
        case "evidence_rejected":
            return "rejected: " + " | ".join(p["problems"])
        case "verdict":
            return f"{'agrees' if p['agrees'] else 'DISAGREES'}: {p['reason']}"
        case "designed":
            return f"{json.dumps(p['change'])}\n    {p['rationale']}"
        case "tried":
            return f"simulated effect\n      before {p['trial']['before']}\n      after  {p['trial']['after']}"
        case "approval_requested":
            return f"WAITING FOR A PERSON, change {p['change_id']}"
        case "decided":
            return f"{'approved' if p['approved'] else 'rejected'} {p['comment']}"
        case "verified":
            return f"this period {p['this_period']}\n      next period {p['next_period']}"
        case "ended":
            return f"{p['outcome']}: {p['reason']}"
    return event.type.replace("_", " ")


class PrintedLog(EventLog):
    def emit(self, step: str, type: str, **payload) -> RunEvent:
        event = super().emit(step, type, **payload)
        print(f"{event.seq:>3} {step:<15} {describe(event)}", flush=True)
        return event


async def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    commands.add_parser("models")
    run = commands.add_parser("run")
    run.add_argument("--scenario", choices=sorted(DEV_SCENARIOS), default="s01")
    run.add_argument("--ai", action="store_true", help="use the model from .env")
    for name in ("approve", "reject"):
        answer = commands.add_parser(name)
        answer.add_argument("run_id")
        answer.add_argument("change_id")
        answer.add_argument("--comment", default="")
    args = parser.parse_args()

    if args.command == "check":
        print(Settings().status())
        return 0
    if args.command == "models":
        print("\n".join(await list_models(Settings())))
        return 0

    if args.command == "run":
        kind = "ai" if args.ai else "rules"
        run_id = f"{args.scenario}-{kind}-{datetime.now(timezone.utc):%Y%m%d-%H%M%S}"
    else:
        run_id = args.run_id
        if not (RUNS / f"{run_id}.jsonl").is_file():
            print(f"No run called {run_id}.")
            return 1
    scenario, kind, *_ = run_id.split("-")
    model = ChatModel(Settings()) if kind == "ai" else RulesModel()
    RUNS.mkdir(parents=True, exist_ok=True)
    async with AsyncSqliteSaver.from_conn_string(str(RUNS / "paused.sqlite")) as saver:
        log = PrintedLog(run_id, RUNS / f"{run_id}.jsonl")
        pilot = Autopilot(ErpControl(DEV_SCENARIOS[scenario]), model, log, saver)
        if args.command == "run":
            state = await pilot.start()
        else:
            state = await pilot.decide(args.command == "approve", args.change_id, args.comment)
    print(f"\n{state['llm_calls']} model requests, {state['tool_calls']} tool calls")
    if state["outcome"] is None:
        change = state["proposal"]["change_id"]
        print(f"Continue with: python -m autopilot.agents approve {run_id} {change}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except (ModelUnavailable, ApprovalMissing) as error:
        sys.exit(f"Stopped: {error}")
    except ValueError as error:  # invalid settings; the message never contains values
        sys.exit(f"Invalid settings: {error}")
