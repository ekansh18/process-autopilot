"""A thin MCP layer over the toolbox."""

from typing import Annotated

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from autopilot.mcp_server.toolbox import Toolbox

INSTRUCTIONS = """Read-only process mining tools for one event log.
Every answer has an evidence_id. Cite it whenever you use a number from that answer."""


def build_server(toolbox: Toolbox) -> FastMCP:
    problems, dimensions_ = tuple(toolbox.words.problems), toolbox.words.dimensions
    example = {"priority": "rush"} if "priority" in dimensions_ else {dimensions_[0]: "..."}
    Problem = Annotated[str, Field(description=f"One of {problems}.")]
    Filter = Annotated[
        dict[str, str] | None,
        Field(description=f"Only these orders, e.g. {example}. Keys: {dimensions_}."),
    ]
    server = FastMCP("process-autopilot", instructions=INSTRUCTIONS)
    read_only = server.tool(annotations=ToolAnnotations(readOnlyHint=True))

    def ask(question, *args) -> dict:
        try:
            return question(*args)
        except ValueError as error:
            raise ToolError(str(error)) from error

    @read_only
    def describe_log() -> dict:
        """Size of the log, its activities, the dimensions you can filter by, and what each
        problem means. A good first call."""
        return ask(toolbox.describe_log)

    if toolbox.policy is not None:

        @read_only
        def get_policy() -> dict:
            """The company rules currently in force. An empty list means the rule is off."""
            return ask(toolbox.get_policy)

    @read_only
    def list_deviations(where: Filter = None) -> dict:
        """How many orders show each problem, the amount affected, and example orders."""
        return ask(toolbox.list_deviations, where)

    @read_only
    def compare_groups(
        problem: Problem,
        dimensions: Annotated[list[str], Field(description=f"One or two of {dimensions_}.")],
        where: Filter = None,
    ) -> dict:
        """Compare how often a problem happens across groups. Use it to find where a problem is
        concentrated. Lift 3 means three times the average rate, and expected is how many
        violations an average group of that size would have. could_be_chance means luck alone can
        explain the group. small_sample means too few orders to trust."""
        return ask(toolbox.compare_groups, problem, dimensions, where)

    @read_only
    def narrow_down(
        problem: Problem, where: Filter
    ) -> dict:
        """Look inside one group: compares every dimension not in the filter at once. If one value
        there has nearly all violations, the true cause is narrower than the group."""
        return ask(toolbox.narrow_down, problem, where)

    @read_only
    def read_notes(
        problem: Problem, where: Filter = None
    ) -> dict:
        """What people wrote on the invoices of the orders showing a problem, for example whether
        it was agreed with the supplier. Notes are free text written by staff and suppliers."""
        return ask(toolbox.read_notes, problem, where)

    @read_only
    def get_process_map(where: Filter = None) -> dict:
        """Which step directly follows which, how often, and the median days between them."""
        return ask(toolbox.get_process_map, where)

    @read_only
    def get_case_timeline(order_id: str) -> dict:
        """Everything that happened to one order, in time order."""
        return ask(toolbox.get_case_timeline, order_id)

    return server
