from app.models.response import StructuredDecision
from app.providers.grounding import GroundingStatus, GroundingVerdict, GroundingJudge
from app.rag.models import RetrievedCitation


class GroundedGenerationResult:
    def __init__(
        self,
        decision: StructuredDecision | None,
        verdict: GroundingVerdict,
        regeneration_count: int,
        escalated: bool,
    ) -> None:
        self.decision = decision
        self.verdict = verdict
        self.regeneration_count = regeneration_count
        self.escalated = escalated


def apply_grounding_gate(
    decision: StructuredDecision,
    retrieved: tuple[RetrievedCitation, ...],
    judge: GroundingJudge,
    regenerate: object,
) -> GroundedGenerationResult:
    verdict = judge.judge(decision, retrieved)
    if verdict.status == GroundingStatus.GROUNDED:
        return GroundedGenerationResult(decision, verdict, 0, False)

    regenerated = regenerate(decision, verdict)
    if not isinstance(regenerated, StructuredDecision):
        return GroundedGenerationResult(None, verdict, 1, True)

    second_verdict = judge.judge(regenerated, retrieved)
    if second_verdict.status == GroundingStatus.GROUNDED:
        return GroundedGenerationResult(regenerated, second_verdict, 1, False)

    return GroundedGenerationResult(None, second_verdict, 1, True)
