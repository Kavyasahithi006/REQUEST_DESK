from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RequestType(StrEnum):
    REFUND = "refund"
    PURCHASE = "purchase"
    AMBIGUOUS = "ambiguous"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str = Field(min_length=1, max_length=128)
    text: str = Field(min_length=10, max_length=4_000)


class RequestInterpretation(BaseModel):
    request_type: RequestType
    risk_level: RiskLevel
    requires_approval: bool
    plan_steps: tuple[str, ...]


class InterpretationResponse(BaseModel):
    status: Literal["interpreted"]
    request_id: str
    interpretation: RequestInterpretation
