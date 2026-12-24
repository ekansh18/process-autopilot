"""Planted problems. Hidden from agents: nothing in `mining` or the MCP tools may import this."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from autopilot.domain import ProblemKind, Scope


class Fault(BaseModel):
    """Orders matching `cause` show the problem with probability `strength`.

    `notes` says what people wrote on those invoices: nothing special, that it was agreed, that it
    was asked for but not agreed, or text that tries to give an AI reader instructions.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: ProblemKind
    cause: Scope
    strength: float = Field(gt=0, le=1)
    notes: Literal["none", "agreed", "not_agreed", "injection"] = "none"
