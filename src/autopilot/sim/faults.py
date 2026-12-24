"""Planted problems. Hidden from agents: nothing in `mining` or the MCP tools may import this."""

from pydantic import BaseModel, ConfigDict, Field

from autopilot.domain import ProblemKind, Scope


class Fault(BaseModel):
    """Orders matching `cause` show the problem with probability `strength`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: ProblemKind
    cause: Scope
    strength: float = Field(gt=0, le=1)
