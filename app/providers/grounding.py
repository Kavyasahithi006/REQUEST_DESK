from abc import ABC, abstractmethod
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.models.response import StructuredDecision
from app.rag.models import RetrievedCitation


class GroundingStatus(StrEnum):
    GROUNDED = "grounded"
    UNGROUNDED = "ungrounded"


class GroundingVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: GroundingStatus
    reason: str = Field(min_length=1, max_length=4000)


class GroundingJudge(ABC):
    @abstractmethod
    def judge(
        self,
        decision: StructuredDecision,
        retrieved: tuple[RetrievedCitation, ...],
    ) -> GroundingVerdict:
        raise NotImplementedError


class DeterministicGroundingJudge(GroundingJudge):
    def judge(
        self,
        decision: StructuredDecision,
        retrieved: tuple[RetrievedCitation, ...],
    ) -> GroundingVerdict:
        by_id = {item.chunk.chunk_id: item.chunk for item in retrieved}
        if not decision.citations:
            return GroundingVerdict(
                status=GroundingStatus.GROUNDED,
                reason="No policy claims were cited; grounding has no citation mismatch.",
            )

        for citation in decision.citations:
            chunk = by_id.get(citation.citation_id)
            if chunk is None:
                return GroundingVerdict(
                    status=GroundingStatus.UNGROUNDED,
                    reason=f"Citation {citation.citation_id} was not retrieved.",
                )
            if (
                chunk.document_id != citation.document_id
                or chunk.document_version != citation.document_version
                or chunk.text != citation.quote
                or chunk.page != citation.page
            ):
                return GroundingVerdict(
                    status=GroundingStatus.UNGROUNDED,
                    reason=f"Citation {citation.citation_id} does not match the retrieved chunk.",
                )

        return GroundingVerdict(
            status=GroundingStatus.GROUNDED,
            reason="All policy citations match retrieved chunk metadata and text.",
        )
