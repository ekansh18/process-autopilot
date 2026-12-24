"""Score a system on scenarios with known answers.

  python -m autopilot.evals --system rules             offline
  python -m autopilot.evals --system agents            free model from .env; continues if run again
  python -m autopilot.evals --table                    show results so far, run nothing
"""

import argparse
import asyncio
import re
import sys

from autopilot.agents.llm import ModelUnavailable, OpenRouterModel
from autopilot.agents.rules import RulesModel
from autopilot.evals.runner import SYSTEMS, load, run_all
from autopilot.evals.table import table
from autopilot.settings import ROOT, Settings
from autopilot.sim.scenarios import DEV_SCENARIOS, HELD_BACK_SCENARIOS

SPLITS = {"dev": DEV_SCENARIOS, "held-back": HELD_BACK_SCENARIOS}


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--system", choices=SYSTEMS, default="rules")
    parser.add_argument("--split", choices=SPLITS, default="dev")
    parser.add_argument("--only", nargs="+", metavar="ID", help="just these scenarios")
    parser.add_argument("--table", action="store_true")
    args = parser.parse_args()
    folder, scenarios = ROOT / "data" / "evals" / args.split, SPLITS[args.split]
    stopped = None
    if not args.table:
        model = RulesModel() if args.system == "rules" else OpenRouterModel(Settings())
        slug = re.sub(r"[^\w.-]+", "-", model.name).strip("-")
        chosen = [s for s in scenarios.values() if not args.only or s.id in args.only]
        path = folder / f"{args.system}--{slug}.jsonl"
        stopped = asyncio.run(run_all(chosen, args.system, model, path))
    results = {p.stem.replace("--", ", "): load(p) for p in sorted(folder.glob("*.jsonl"))}
    print(f"{args.split} scenarios\n\n{table(results, len(scenarios))}")
    if stopped:
        sys.exit(f"\nStopped: {stopped} Finished scenarios are saved. Run again to continue.")


if __name__ == "__main__":
    try:
        main()
    except ModelUnavailable as error:
        sys.exit(f"Stopped: {error}")
    except ValueError as error:
        sys.exit(f"Invalid settings: {error}")
