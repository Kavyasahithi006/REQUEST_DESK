from enum import StrEnum
from typing import Literal
from datetime import date
from pydantic import BaseModel, ConfigDict, Field

class ToolStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    NOT_RUN = "not_run"


class ToolErrorCode(StrEnum):
    TIMEOUT = "timeout"
    TRANSIENT = "transient"
    VALIDATION = "validation"
    PERMANENT = "permanent"


class ToolEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool_name: str
    status: ToolStatus
    reference_id: str | None = None
    summary: str
    attempt_count: int = Field(default=1, ge=1)


class OrderStatusInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: str = Field(min_length=1, max_length=128)

class OrderStatusOutput(BaseModel):
    order_id: str
    status: Literal["placed", "paid", "shipped", "delivered", "cancelled", "refunded"]
    delivered: bool
    delivered_on: date | None = None
    days_since_delivery: int | None = Field(default=None, ge=0)


class BudgetCheckInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cost_center: str = Field(min_length=1, max_length=128)
    amount: float = Field(gt=0)
    currency: Literal["USD"] = "USD"


class BudgetCheckOutput(BaseModel):
    cost_center: str
    available: bool
    remaining_budget: float = Field(ge=0)


class CreateTicketInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(min_length=1, max_length=128)
    category: Literal["refund", "purchase"]
    summary: str = Field(min_length=1, max_length=2000)


class CreateTicketOutput(BaseModel):
    ticket_id: str
    status: Literal["open", "duplicate"]
    request_id: str
