"""The agent loop as a LangGraph graph.

detect -> investigate -> check_evidence -> critique -> design -> sandbox -> approve -> apply -> verify

Code does every step except investigate, critique and design. The approval pause is alone in its
step because LangGraph runs a paused step again from its beginning.
"""

import json
from typing import Protocol, TypedDict

from fastmcp import Client
from fastmcp.exceptions import ToolError
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.utils.function_calling import convert_to_openai_tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pm4py.objects.ocel.obj import OCEL
from pydantic import BaseModel, Field, TypeAdapter, ValidationError, create_model

from autopilot.agents import prompts
from autopilot.agents.events import EventLog
from autopilot.agents.evidence import check_finding
from autopilot.agents.llm import Model
from autopilot.agents.schemas import Verdict, finding_for
from autopilot.domain import PURCHASE_TO_PAY, Vocabulary
from autopilot.mcp_server.server import build_server
from autopilot.mcp_server.toolbox import Toolbox
from autopilot.mining.logs import Log
from autopilot.sim.control import Approval, ApprovalMissing, change_id
from autopilot.sim.policy import (
    EnableDuplicateCheck,
    Policy,
    PolicyChange,
    ReassignApprovers,
    RequireGoodsReceipt,
)

FIRST_VISIT_CALLS = 7  # model requests for the first investigation
LATER_VISIT_CALLS = 3  # and for each time it is sent back
MAX_CRITIC_ROUNDS = 2
MAX_DESIGNS = 2
MAX_TOOL_CALLS = 45
COMMENT_LIMIT = 500

CHANGE = TypeAdapter(PolicyChange)
CHANGE_TOOLS = {
    "require_goods_receipt": RequireGoodsReceipt,
    "enable_duplicate_check": EnableDuplicateCheck,
    "reassign_approvers": ReassignApprovers,
}


class Erp(Protocol):
    """Where the log comes from, and where a fix would go."""

    def observe(self, policy: Policy, period: int = 0) -> OCEL: ...
    def measure(self, policy: Policy, period: int = 0) -> dict: ...
    def trial(self, policy: Policy, change: PolicyChange, period: int = 0) -> dict: ...
    def apply(
        self, policy: Policy, change: PolicyChange, approval: Approval | None
    ) -> Policy: ...


class LogOnly:
    """A log someone uploaded. There is no ERP behind it, so a run ends with the explanation."""

    def __init__(self, log: Log):
        if not log.words.dimensions:
            raise ValueError("This log has no attribute that cases can be compared by.")
        self.log = log


class State(TypedDict, total=False):
    """Plain data only, so a paused run can be stored and continued later."""

    policy: dict
    messages: list[AnyMessage]
    evidence: dict[str, dict]
    finding: dict | None
    evidence_rejections: int
    verdict: dict | None
    critic_rounds: int
    proposal: dict | None
    designs: int
    comment: str
    approval: dict | None
    verification: dict | None
    llm_calls: int
    tool_calls: int
    outcome: str | None


class Autopilot:
    """One run on one ERP."""

    def __init__(self, erp: Erp | LogOnly, model: Model, log: EventLog, checkpointer=None):
        self._erp, self._model, self._log = erp, model, log
        self._graph = self._build().compile(checkpointer=checkpointer or InMemorySaver())
        self._config = {"configurable": {"thread_id": log.run_id}, "recursion_limit": 60}

    async def start(self, policy: Policy | None = None) -> State:
        """Run until a fix needs approval, or the run ends."""
        first: State = {
            "policy": _dump(policy or Policy()),
            "messages": [], "evidence": {}, "finding": None, "evidence_rejections": 0,
            "verdict": None, "critic_rounds": 0, "proposal": None, "designs": 0, "comment": "",
            "approval": None, "verification": None, "llm_calls": 0, "tool_calls": 0,
            "outcome": None,
        }  # fmt: skip
        return await self._advance(first)

    async def decide(self, approved: bool, change_id: str, comment: str = "") -> State:
        """Answer the pending approval request, naming the exact change it is about."""
        waiting = (await self._graph.aget_state(self._config)).values
        proposal = waiting.get("proposal")
        if not proposal or waiting.get("outcome") or proposal["change_id"] != change_id:
            raise ApprovalMissing("This change is not waiting for a decision.")
        answer = Approval(change_id=change_id, approved=approved, comment=comment[:COMMENT_LIMIT])
        return await self._advance(Command(resume=answer.model_dump()))

    async def _advance(self, given) -> State:
        await self._graph.ainvoke(given, self._config)
        return (await self._graph.aget_state(self._config)).values

    def _build(self) -> StateGraph:
        graph = StateGraph(State)
        steps = (
            self.detect, self.investigate, self.check_evidence, self.critique,
            self.design, self.sandbox, self.approve, self.apply, self.verify,
        )  # fmt: skip
        for step in steps:
            graph.add_node(step.__name__, step)
        graph.add_edge(START, "detect")
        graph.add_edge("detect", "investigate")
        graph.add_conditional_edges("investigate", _unless_ended("check_evidence"))
        graph.add_conditional_edges("check_evidence", _after_check)
        graph.add_conditional_edges("critique", _after_critique)
        graph.add_conditional_edges("design", _unless_ended("sandbox"))
        graph.add_edge("sandbox", "approve")
        graph.add_conditional_edges("approve", _after_approval)
        graph.add_edge("apply", "verify")
        graph.add_edge("verify", END)
        return graph

    # Steps

    async def detect(self, state: State) -> State:
        toolbox = self._open(state)
        answers = [toolbox.describe_log(), toolbox.list_deviations()]
        if toolbox.policy is not None:
            answers.append(toolbox.get_policy())
        self._log.emit(
            "detect",
            "detected",
            orders=answers[1]["data"]["orders"],
            problems=answers[1]["data"]["problems"],
            process_map=toolbox.get_process_map()["data"],
            model=self._model.name,
        )
        evidence = {a["evidence_id"]: a for a in answers}
        briefing = "\n".join(prompts.tag("answer", a) for a in answers)
        return {
            "evidence": evidence,
            "messages": [
                SystemMessage(prompts.instructions(toolbox.words)[0]),
                HumanMessage(f"These questions were already answered:\n{briefing}\nInvestigate."),
            ],
        }

    async def investigate(self, state: State) -> State:
        toolbox = self._open(state)
        form = finding_for(toolbox.words)
        messages = list(state["messages"])
        calls, tool_calls = state["llm_calls"], state["tool_calls"]
        first_visit = state["finding"] is None
        turns = FIRST_VISIT_CALLS if first_visit else LATER_VISIT_CALLS
        finding = None
        async with Client(build_server(toolbox)) as client:
            tools = [_mcp_tool(t) for t in await client.list_tools()]
            names = {t["function"]["name"] for t in tools}
            tools.append(submit_tool("submit_finding", form))
            for turn in range(turns):
                last = turn == turns - 1
                reply = await self._model.ask(
                    messages, tools, must_use="submit_finding" if last else None
                )
                calls += 1
                messages.append(reply)
                if not reply.tool_calls:
                    messages.append(HumanMessage("Use a tool, or finish with submit_finding."))
                    continue
                alone = len(reply.tool_calls) == 1
                for call in reply.tool_calls:
                    if call["name"] == "submit_finding" and not alone:
                        text = "Error: read the other answers first, then submit on its own."
                    elif call["name"] == "submit_finding":
                        finding, text = _parse(form, call["args"])
                    elif call["name"] not in names:
                        text = f"Error: Unknown tool {call['name']!r}."
                    elif tool_calls >= MAX_TOOL_CALLS:
                        text = "Error: no tool calls left. Call submit_finding."
                    else:
                        tool_calls += 1
                        text = await self._use_tool(client, call, toolbox)
                    messages.append(ToolMessage(text, tool_call_id=call["id"]))
                if finding:
                    break
        update: State = {
            "messages": messages,
            "evidence": toolbox.evidence,
            "llm_calls": calls,
            "tool_calls": tool_calls,
        }
        if finding is None:
            return update | self._end("investigate", "inconclusive", "No valid finding in time.")
        self._log.emit("investigate", "finding", finding=_dump(finding))
        return update | {"finding": _dump(finding)}

    async def _use_tool(self, client: Client, call: dict, toolbox: Toolbox) -> str:
        try:
            answer = (await client.call_tool(call["name"], call["args"])).structured_content
        except ToolError as error:
            self._log.emit("investigate", "tool_failed", tool=call["name"], args=call["args"])
            return f"Error: {error}"
        self._log.emit("investigate", "evidence", **answer)
        return json.dumps(answer, ensure_ascii=False)

    async def check_evidence(self, state: State) -> State:
        form = finding_for(self._words())
        problems = check_finding(form.model_validate(state["finding"]), state["evidence"])
        if not problems:
            self._log.emit("check_evidence", "evidence_confirmed")
            return {}
        self._log.emit("check_evidence", "evidence_rejected", problems=problems)
        rejections = state["evidence_rejections"] + 1
        update: State = {"evidence_rejections": rejections}
        # One correction, and one more if the critic asked for a new investigation.
        if rejections > 1 + state["critic_rounds"]:
            return update | self._end("check_evidence", "inconclusive", "Claims did not hold.")
        note = "Your finding was rejected by an automatic check:\n- " + "\n- ".join(problems)
        note += "\nCorrect it and submit again."
        return update | {"messages": [*state["messages"], HumanMessage(note)]}

    async def critique(self, state: State) -> State:
        finding = state["finding"]
        cited = {i for c in finding["claims"] for i in c["evidence_ids"]}
        asked = [{k: e[k] for k in ("evidence_id", "tool", "args")} for e in
                 state["evidence"].values()]  # fmt: skip
        always = ("list_deviations", "narrow_down", "read_notes")
        shown = [
            e for i, e in state["evidence"].items() if i in cited or e["tool"] in always
        ]
        verdict, calls = await hand_over(
            self._model,
            "submit_verdict",
            Verdict,
            [
                SystemMessage(prompts.instructions(self._words())[1]),
                HumanMessage(
                    "\n".join(
                        [
                            prompts.tag("finding", finding),
                            prompts.tag("cited_evidence", shown),
                            prompts.tag("all_questions_asked", asked),
                        ]
                    )
                ),
            ],
        )
        update: State = {"llm_calls": state["llm_calls"] + calls}
        if verdict is None:
            return update | self._end("critique", "inconclusive", "The critic gave no verdict.")
        rounds = state["critic_rounds"] + 1
        update |= {"verdict": _dump(verdict), "critic_rounds": rounds}
        self._log.emit("critique", "verdict", **_dump(verdict))
        if not verdict.agrees and rounds < MAX_CRITIC_ROUNDS:
            note = "A second analyst disagrees with your finding.\n" + prompts.tag(
                "objection", _dump(verdict)
            )
            note += "\nCheck whether they are right, then submit your final finding."
            return update | {"messages": [*state["messages"], HumanMessage(note)]}
        if finding["conclusion"] != "root_cause":
            return update | self._end("critique", finding["conclusion"], finding["summary"])
        if isinstance(self._erp, LogOnly):
            return update | self._end("critique", "explained", finding["summary"])
        return update

    async def design(self, state: State) -> State:
        parts = [prompts.tag("finding", state["finding"]), prompts.tag("policy", state["policy"])]
        if state["proposal"]:
            parts += [
                "A person rejected your previous change. Propose a different one.",
                prompts.tag("previous_change", state["proposal"]["change"]),
                prompts.tag("their_comment", state["comment"] or "(none)"),
            ]
        messages = [SystemMessage(prompts.DESIGNER), HumanMessage("\n".join(parts))]
        tools = [submit_tool(name, _with_rationale(kind)) for name, kind in CHANGE_TOOLS.items()]
        update: State = {"designs": state["designs"] + 1, "llm_calls": state["llm_calls"]}
        for _ in range(2):  # one correction
            reply = await self._model.ask(messages, tools, must_use="any")
            update["llm_calls"] += 1
            change, rationale, error = _read_change(reply)
            if change is not None:
                proposal = {
                    "change": _dump(change),
                    "change_id": change_id(change),
                    "rationale": rationale,
                    "finding": state["finding"],
                    "verdict": state["verdict"],
                }
                self._log.emit("design", "designed", change=_dump(change), rationale=rationale)
                return update | {"proposal": proposal}
            messages += [reply, *_reply_to_all(reply, error)]
        return update | self._end("design", "inconclusive", "No valid change was proposed.")

    async def sandbox(self, state: State) -> State:
        change = CHANGE.validate_python(state["proposal"]["change"])
        trial = self._erp.trial(Policy.model_validate(state["policy"]), change)
        proposal = {**state["proposal"], "trial": trial}
        self._log.emit("sandbox", "tried", trial=trial)
        # Announced here, not in `approve`, because `approve` runs again when it resumes.
        self._log.emit("approve", "approval_requested", **proposal)
        return {"proposal": proposal}

    async def approve(self, state: State) -> State:
        answer = Approval.model_validate(interrupt(state["proposal"]))
        self._log.emit("approve", "decided", **answer.model_dump())
        update: State = {"approval": answer.model_dump(), "comment": answer.comment}
        if not answer.approved and state["designs"] >= MAX_DESIGNS:
            return update | self._end("approve", "rejected", "Both proposals were rejected.")
        return update

    async def apply(self, state: State) -> State:
        change = CHANGE.validate_python(state["proposal"]["change"])
        approval = Approval.model_validate(state["approval"])
        policy = self._erp.apply(Policy.model_validate(state["policy"]), change, approval)
        self._log.emit("apply", "applied", change_id=approval.change_id)
        return {"policy": _dump(policy)}

    async def verify(self, state: State) -> State:
        result = {
            "this_period": state["proposal"]["trial"]["before"],
            "next_period": self._erp.measure(Policy.model_validate(state["policy"]), period=1),
        }
        self._log.emit("verify", "verified", **result)
        return {"verification": result} | self._end("verify", "applied", "The fix is in force.")

    # Helpers

    def _open(self, state: State) -> Toolbox:
        if isinstance(self._erp, LogOnly):
            return Toolbox(self._erp.log, None, state["evidence"])
        policy = Policy.model_validate(state["policy"])
        return Toolbox(self._erp.observe(policy), policy, state["evidence"])

    def _words(self) -> Vocabulary:
        return self._erp.log.words if isinstance(self._erp, LogOnly) else PURCHASE_TO_PAY

    def _end(self, step: str, outcome: str, reason: str) -> State:
        self._log.emit(step, "ended", outcome=outcome, reason=reason)
        return {"outcome": outcome}


async def hand_over[T: BaseModel](
    model: Model, name: str, schema: type[T], messages: list[AnyMessage]
) -> tuple[T | None, int]:
    """Ask for one structured answer, with one correction if it is invalid. Also returns the
    number of requests used."""
    tools = [submit_tool(name, schema)]
    for attempt in (1, 2):
        reply = await model.ask(messages, tools, must_use=name)
        error = f"Error: call {name}."
        for call in reply.tool_calls:
            value, error = _parse(schema, call["args"])
            if value is not None:
                return value, attempt
        messages = [*messages, reply, *_reply_to_all(reply, error)]
    return None, 2


def _unless_ended(following: str):
    def route(state: State) -> str:
        return END if state["outcome"] else following

    return route


def _after_check(state: State) -> str:
    if state["outcome"]:
        return END
    return "investigate" if isinstance(state["messages"][-1], HumanMessage) else "critique"


def _after_critique(state: State) -> str:
    if state["outcome"]:
        return END
    return "investigate" if isinstance(state["messages"][-1], HumanMessage) else "design"


def _after_approval(state: State) -> str:
    if state["outcome"]:
        return END
    return "apply" if state["approval"]["approved"] else "design"


def _dump(model: BaseModel) -> dict:
    return model.model_dump(mode="json", exclude_none=True)


def _mcp_tool(tool) -> dict:
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.input_schema,
        },
    }


def submit_tool(name: str, schema: type[BaseModel]) -> dict:
    tool = convert_to_openai_tool(schema)
    tool["function"]["name"] = name
    return tool


def _with_rationale(kind: type[BaseModel]) -> type[BaseModel]:
    """The change plus a rationale, without the fixed `type` field the model needn't fill in."""
    fields = {n: (f.annotation, f) for n, f in kind.model_fields.items() if n != "type"}
    return create_model(
        kind.__name__, __doc__=kind.__doc__, **fields,
        rationale=(str, Field(description="Two plain sentences for the person who decides.")),
    )  # fmt: skip


def _read_change(reply: AIMessage) -> tuple[BaseModel | None, str, str]:
    error = "Error: call exactly one of the tools."
    if len(reply.tool_calls) != 1:
        return None, "", error
    call = reply.tool_calls[0]
    kind = CHANGE_TOOLS.get(call["name"])
    if kind is None:
        return None, "", error
    args = dict(call["args"])
    rationale = str(args.pop("rationale", ""))
    change, error = _parse(kind, args)
    return change, rationale, error


def _parse[T: BaseModel](schema: type[T], args: dict) -> tuple[T | None, str]:
    try:
        return schema.model_validate(args), "Received."
    except ValidationError as error:
        details = "; ".join(
            f"{'.'.join(map(str, e['loc'])) or 'input'}: {e['msg']}" for e in error.errors()
        )
        return None, f"Error: {details}"


def _reply_to_all(reply: AIMessage, text: str) -> list[AnyMessage]:
    """Every tool call needs an answer before the conversation can continue."""
    if not reply.tool_calls:
        return [HumanMessage(text)]
    return [ToolMessage(text, tool_call_id=c["id"]) for c in reply.tool_calls]
