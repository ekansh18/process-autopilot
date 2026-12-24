"""Run a system over scenarios. Finished ones are saved, so a run can continue another day."""

import asyncio
import json
import time
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError

from autopilot.agents import prompts
from autopilot.agents.events import EventLog
from autopilot.agents.graph import Autopilot, submit_tool
from autopilot.agents.llm import Model, ModelUnavailable
from autopilot.agents.schemas import Finding
from autopilot.domain import DIMENSIONS, PROBLEM_KINDS
from autopilot.evals.scoring import score
from autopilot.mcp_server.toolbox import Toolbox
from autopilot.sim.control import ErpControl
from autopilot.sim.policy import Policy
from autopilot.sim.scenarios import Scenario

Answer = dict  # finding, change, outcome, requests, rejected_claims

SINGLE_PROMPT = f"""You investigate why something goes wrong in a company process.
{prompts.SHARED}

Below is a summary of the event log. Decide whether one group of orders explains a problem. A cause
may combine two dimensions. A few problems happen by chance everywhere; if nothing clearly stands
out, the right conclusion is no_single_cause. If the notes show that the pattern was agreed, and
nothing else is wrong, the right conclusion is allowed. Answer once by calling submit_finding."""


async def with_agents(erp: ErpControl, model: Model) -> Answer:
    """The full loop, up to the point where a person would decide."""
    log = EventLog("eval")
    state = await Autopilot(erp, model, log).start()
    proposal = state["proposal"]
    return {
        "finding": state["finding"] if state["outcome"] != "inconclusive" else None,
        "change": proposal["change"] if proposal else None,
        "outcome": state["outcome"] or "proposed",
        "requests": state["llm_calls"],
        "rejected_claims": sum(e.type == "evidence_rejected" for e in log.events),
    }


async def with_single_prompt(erp: ErpControl, model: Model) -> Answer:
    """One request with a summary and no tools: how far does the model get on its own?"""
    toolbox = Toolbox(erp.observe(Policy()), Policy())
    answers = [toolbox.describe_log(), toolbox.list_deviations(), toolbox.get_policy()]
    answers += [toolbox.compare_groups(p, [d]) for p in PROBLEM_KINDS for d in DIMENSIONS]
    answers += [toolbox.read_notes(p) for p in PROBLEM_KINDS]
    summary = "\n".join(prompts.tag("answer", a) for a in answers)
    reply = await model.ask(
        [SystemMessage(SINGLE_PROMPT), HumanMessage(summary)],
        [submit_tool("submit_finding", Finding)],
        must_use="submit_finding",
    )
    try:
        finding = Finding.model_validate(reply.tool_calls[0]["args"])
        finding = finding.model_dump(mode="json", exclude_none=True)
    except (IndexError, ValidationError):
        finding = None
    return {
        "finding": finding,
        "change": None,
        "outcome": "answered" if finding else "inconclusive",
        "requests": 1,
        "rejected_claims": 0,
    }


SYSTEMS: dict[str, Callable[[ErpControl, Model], Awaitable[Answer]]] = {
    "agents": with_agents,
    "single-prompt": with_single_prompt,
    "rules": with_agents,  # the same loop, driven by fixed rules instead of a language model
}


def load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


async def run_all(
    scenarios: Sequence[Scenario], system: str, model: Model, path: Path, at_once: int = 2
) -> str | None:
    """Returns why it stopped early, or None when every scenario is finished."""
    done = {row["scenario"] for row in load(path)}
    path.parent.mkdir(parents=True, exist_ok=True)
    slots = asyncio.Semaphore(at_once)
    stopped: list[str] = []

    async def one(scenario: Scenario) -> None:
        async with slots:
            if stopped:
                return
            began = time.monotonic()
            try:
                answer = await SYSTEMS[system](ErpControl(scenario), model)
            except ModelUnavailable as error:  # includes the daily limit
                stopped.append(str(error))
                return
            result = score(scenario, answer["finding"], answer["change"])
            if system == "single-prompt":  # it is only asked for a diagnosis
                result |= {"fix_works": None, "fix_removed": None}
            row = {
                "scenario": scenario.id,
                "model": model.name,
                "seconds": round(time.monotonic() - began, 1),
                **result,
                **answer,
            }
            with path.open("a") as file:
                file.write(json.dumps(row) + "\n")

    await asyncio.gather(*(one(s) for s in scenarios if s.id not in done))
    return stopped[0] if stopped else None
