from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.tools.models import ToolEvidence


class Decision(StrEnum):
    APPROVE = "approve"
    DENY = "deny"
    NEEDS_HUMAN_REVIEW = "needs_human_review"
    UNABLE_TO_DECIDE = "unable_to_decide"


class ResponseStatus(StrEnum):
    COMPLETED = "completed"
    PENDING_APPROVAL = "pending_approval"
    REJECTED = "rejected"
    ESCALATED = "escalated"
    FAILED = "failed"


class Reasoning(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=4000)
    plan: tuple[str, ...] = Field(min_length=1, max_length=20)


class PolicyCitation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    citation_id: str = Field(min_length=1, max_length=128)
    document_id: str = Field(min_length=1, max_length=128)
    document_version: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=256)
    quote: str = Field(min_length=1, max_length=5000)
    page: int | None = Field(default=None, ge=1)


class StructuredDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Decision
    reasoning: Reasoning
    citations: tuple[PolicyCitation, ...] = ()
    tool_evidence: tuple[ToolEvidence, ...] = ()
    confidence: float = Field(ge=0, le=1)
    risk_level: Literal["low", "medium", "high"]
    approval_status: Literal["not_required", "pending", "approved", "rejected"]
    request_id: UUID
    status: ResponseStatus
    request_type: Literal["refund", "purchase", "ambiguous"] = "ambiguous"
