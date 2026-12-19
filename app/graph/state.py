from datetime import UTC, datetime
from enum import StrEnum
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from app.domain.models import RequestInterpretation
from app.failure.dead_letter import DeadLetterCategory
from app.models.response import Decision, StructuredDecision
from app.providers.grounding import GroundingVerdict
from app.rag.models import RetrievedCitation
from app.tools.models import ToolEvidence


class WorkflowStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    PENDING_APPROVAL = "pending_approval"
    REJECTED = "rejected"
    ESCALATED = "escalated"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"
    MAX_STEPS_EXCEEDED = "max_steps_exceeded"


class ApprovalStatus(StrEnum):
    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class RequestGraphState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: str = Field(default_factory=lambda: str(uuid4()))
    thread_id: str = Field(default_factory=lambda: str(uuid4()))
    user_id: str = Field(min_length=1, max_length=128)
    request_text: str = Field(min_length=10, max_length=4_000)
    max_steps: int = Field(default=12, ge=1, le=100)
    step_count: int = Field(default=0, ge=0)
    interpretation: RequestInterpretation | None = None
    retrieved_citations: tuple[RetrievedCitation, ...] = ()
    tool_evidence: tuple[ToolEvidence, ...] = ()
    draft: StructuredDecision | None = None
    agent_recommendation: Decision | None = None
    estimated_cost_usd: float = Field(default=0, ge=0)
    validation_verdict: GroundingVerdict | None = None
    regeneration_count: int = Field(default=0, ge=0, le=1)
    model_usage: tuple[dict[str, object], ...] = ()
    grounding_escalated: bool = False
    status: WorkflowStatus = WorkflowStatus.RUNNING
    approval_status: ApprovalStatus = ApprovalStatus.NOT_REQUIRED
    approval_subject: str | None = None
    approval_comment: str | None = None
    error_category: DeadLetterCategory | None = None
    error: str | None = None
    dlq_record_id: str | None = None
    final_response: StructuredDecision | None = None
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
