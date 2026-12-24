"""The one tool of the repair agent: test a set of rules on the simulated company."""

from collections.abc import Callable, Sequence
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from autopilot.sim.policy import PolicyChange
from autopilot.sim.repair import MAX_RULES


def build_rules_server(test: Callable[[Sequence[PolicyChange]], dict]) -> FastMCP:
    server = FastMCP("repair", instructions="Tests company rules on a simulation.")

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True))
    def test_rules(
        rules: Annotated[
            list[PolicyChange],
            Field(min_length=1, max_length=MAX_RULES, description="The rules, tested together."),
        ],
    ) -> dict:
        """Run the same six months again with these rules, and see what they solve and what they
        cost. Nothing is changed in the company."""
        try:
            return test(rules)
        except ValueError as error:
            raise ToolError(str(error)) from error

    return server
