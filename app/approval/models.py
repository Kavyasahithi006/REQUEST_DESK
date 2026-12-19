from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ApprovalDecision(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject: str = Field(min_length=1, max_length=128)
    comment: str | None = Field(default=None, max_length=2000)


class ApprovalResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    decision: ApprovalDecision
    subject: str
    comment: str | None = None


class PendingApproval(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str
    status: Literal["pending", "approved", "rejected"] = "pending"
    recommendation: str
