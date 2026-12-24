"""Company rules the ERP follows. Agents may read these and propose changes to them."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from autopilot.domain import AmountBand, Scope

Approver = Literal["Approver A", "Approver B", "Approver C", "Approver D"]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RequireGoodsReceipt(_Frozen):
    """Block payment until the goods are received, for orders in scope."""

    type: Literal["require_goods_receipt"] = "require_goods_receipt"
    scope: Scope


class EnableDuplicateCheck(_Frozen):
    """Block an invoice whose reference was already received, for orders in scope."""

    type: Literal["enable_duplicate_check"] = "enable_duplicate_check"
    scope: Scope


class ReassignApprovers(_Frozen):
    """Replace who approves invoices in one amount band."""

    type: Literal["reassign_approvers"] = "reassign_approvers"
    amount_band: AmountBand
    approvers: tuple[Approver, ...] = Field(min_length=1)


PolicyChange = Annotated[
    RequireGoodsReceipt | EnableDuplicateCheck | ReassignApprovers, Field(discriminator="type")
]


class Policy(_Frozen):
    goods_receipt_required: tuple[Scope, ...] = ()
    duplicate_check: tuple[Scope, ...] = ()
    approvers: dict[AmountBand, tuple[Approver, ...]] = {
        "low": ("Approver A", "Approver B"),
        "mid": ("Approver A", "Approver B", "Approver C"),
        "high": ("Approver B", "Approver C", "Approver D"),
    }

    def with_change(self, change: PolicyChange) -> "Policy":
        if isinstance(change, ReassignApprovers):
            approvers = {**self.approvers, change.amount_band: change.approvers}
            return self.model_copy(update={"approvers": approvers})
        field = (
            "goods_receipt_required"
            if isinstance(change, RequireGoodsReceipt)
            else "duplicate_check"
        )
        scopes = getattr(self, field)
        if change.scope in scopes:
            return self
        return self.model_copy(update={field: (*scopes, change.scope)})
