"""What each agent must hand over."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from autopilot.domain import ProblemKind, Scope


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Claim(_Strict):
    statement: str = Field(description="One fact. Every number must appear in a cited answer.")
    evidence_ids: list[str] = Field(
        min_length=1, max_length=6, description="Every tool answer it uses, e.g. ['E4', 'E7']."
    )


class Finding(_Strict):
    """The investigator's conclusion."""

    conclusion: Literal["root_cause", "allowed", "no_single_cause"] = Field(
        description="root_cause: one group explains a real problem. allowed: one group stands out, "
        "but its notes show this was agreed, and nothing else is wrong. no_single_cause: no "
        "problem is clearly concentrated in one group."
    )
    problem: ProblemKind | None = Field(
        default=None, description="The problem it is about. Leave out for no_single_cause."
    )
    cause: Scope = Field(
        default=Scope(),
        description="The narrowest group that explains the problem, using only the dimensions "
        "that are needed. Leave empty for no_single_cause.",
    )
    summary: str = Field(description="Two plain sentences for a finance manager.")
    claims: list[Claim] = Field(min_length=1, max_length=6)

    @model_validator(mode="after")
    def _consistent(self) -> "Finding":
        has_cause = bool(self.cause.as_dict())
        if self.conclusion != "no_single_cause" and not (has_cause and self.problem):
            raise ValueError(f"{self.conclusion} needs both a problem and a cause.")
        if self.conclusion == "no_single_cause" and (has_cause or self.problem):
            raise ValueError("no_single_cause must not name a problem or cause.")
        return self


class Verdict(_Strict):
    """The critic's judgement."""

    agrees: bool
    reason: str = Field(description="One or two sentences.")
    missing_check: str | None = Field(
        default=None, description="If you disagree: the one comparison that would settle it."
    )
