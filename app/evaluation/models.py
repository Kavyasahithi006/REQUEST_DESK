from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class GoldenCategory(StrEnum):
    REFUND = "refund"
    PURCHASE = "purchase"
    POLICY_EDGE = "policy_edge"
    TOOL_FAILURE = "tool_failure"
    CITATION = "citation"
    APPROVAL = "approval"


class GoldenCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(min_length=1, max_length=128)
    category: GoldenCategory
    text: str = Field(min_length=10, max_length=4000)
    expected_request_type: str
    expected_risk: str
    expected_approval: bool
    expected_policy_chunk: str | None = None
    expected_tool: str | None = None
    human_decision: str | None = None
    agent_decision: str | None = None
    expect_tool_failure: bool = False
    grounding_mode: Literal["valid", "bad_then_valid", "always_bad"] = "valid"


class CaseResult(BaseModel):
    case_id: str
    expected_decision: str
    actual_decision: str
    pass_: bool = Field(alias="pass")
    failure_reason: str | None = None
    retrieval_hit: bool
    groundedness: bool
    tool_accuracy: bool
    task_success: bool
    latency_ms: float = Field(ge=0)
    estimated_cost_usd: float = Field(ge=0)
    approval_override: bool | None = None
    model_names: tuple[str, ...] = ()
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class EvaluationSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_count: int = Field(ge=30)
    retrieval_hit_rate: float = Field(ge=0, le=1)
    groundedness_rate: float = Field(ge=0, le=1)
    tool_call_accuracy: float = Field(ge=0, le=1)
    task_success_rate: float = Field(ge=0, le=1)
    latency_median_ms: float = Field(ge=0)
    latency_p95_ms: float = Field(ge=0)
    estimated_cost_usd: float = Field(ge=0)
    approval_override_rate: float | None = Field(default=None, ge=0, le=1)
    approval_override_numerator: int = Field(default=0, ge=0)
    approval_override_denominator: int = Field(default=0, ge=0)
    human_decisions_simulated: bool = True
