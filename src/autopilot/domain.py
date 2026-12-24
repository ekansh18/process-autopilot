"""Shared vocabulary: what an order can be described by, and what can go wrong."""

from collections.abc import Mapping
from typing import Literal, get_args

from pydantic import BaseModel, ConfigDict

ProblemKind = Literal["paid_before_receipt", "duplicate_payment", "late_payment"]
PROBLEM_KINDS: tuple[str, ...] = get_args(ProblemKind)

AmountBand = Literal["low", "mid", "high"]


class Scope(BaseModel):
    """A slice of orders. Fields left empty match anything."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    supplier: str | None = None
    category: str | None = None
    amount_band: AmountBand | None = None
    priority: str | None = None
    channel: str | None = None
    approver: str | None = None

    def matches(self, attrs: Mapping[str, str]) -> bool:
        return all(attrs.get(key) == value for key, value in self.as_dict().items())

    def as_dict(self) -> dict[str, str]:
        return self.model_dump(exclude_none=True)


DIMENSIONS: tuple[str, ...] = tuple(Scope.model_fields)


def amount_band(amount: float) -> AmountBand:
    if amount < 1_000:
        return "low"
    return "mid" if amount < 10_000 else "high"
