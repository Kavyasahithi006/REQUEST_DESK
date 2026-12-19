from app.models.response import Decision, PolicyCitation, Reasoning, ResponseStatus, StructuredDecision
from app.providers.grounding import DeterministicGroundingJudge, GroundingStatus
from app.providers.regeneration import apply_grounding_gate
from app.rag.models import PolicyChunk, RetrievedCitation


def decision_payload(citation: PolicyCitation | None = None) -> StructuredDecision:
    citations = () if citation is None else (citation,)
    return StructuredDecision(
        decision=Decision.APPROVE,
        reasoning=Reasoning(summary="Supported by policy.", plan=("Check policy", "Return decision")),
        citations=citations,
        tool_evidence=(),
        confidence=0.9,
        risk_level="low",
        approval_status="not_required",
        request_id="12345678-1234-5678-1234-567812345678",
        status=ResponseStatus.COMPLETED,
    )


def retrieved() -> tuple[RetrievedCitation, ...]:
    chunk = PolicyChunk(
        chunk_id="refund-30-days",
        document_id="refund-policy",
        document_version="2026-01",
        title="Refund Policy",
        text="Refunds are available within 30 days.",
        page=3,
    )
    return (RetrievedCitation(chunk=chunk, score=0.95),)


def test_valid_citation_is_grounded() -> None:
    citation = PolicyCitation(
        citation_id="refund-30-days",
        document_id="refund-policy",
        document_version="2026-01",
        title="Refund Policy",
        quote="Refunds are available within 30 days.",
        page=3,
    )

    verdict = DeterministicGroundingJudge().judge(decision_payload(citation), retrieved())

    assert verdict.status == GroundingStatus.GROUNDED


def test_bad_citation_triggers_one_successful_regeneration() -> None:
    bad_citation = PolicyCitation(
        citation_id="missing-chunk",
        document_id="refund-policy",
        document_version="2026-01",
        title="Refund Policy",
        quote="Refunds are always allowed.",
        page=3,
    )
    bad_decision = decision_payload(bad_citation)
    judge = DeterministicGroundingJudge()

    def regenerate(_: StructuredDecision, __: object) -> StructuredDecision:
        good_citation = PolicyCitation(
            citation_id="refund-30-days",
            document_id="refund-policy",
            document_version="2026-01",
            title="Refund Policy",
            quote="Refunds are available within 30 days.",
            page=3,
        )
        return decision_payload(good_citation)

    result = apply_grounding_gate(bad_decision, retrieved(), judge, regenerate)

    assert result.escalated is False
    assert result.regeneration_count == 1
    assert result.decision is not None


def test_second_grounding_failure_escalates() -> None:
    bad_citation = PolicyCitation(
        citation_id="missing-chunk",
        document_id="refund-policy",
        document_version="2026-01",
        title="Refund Policy",
        quote="Refunds are always allowed.",
        page=3,
    )
    bad_decision = decision_payload(bad_citation)

    def regenerate(_: StructuredDecision, __: object) -> StructuredDecision:
        return bad_decision.model_copy(deep=True)

    result = apply_grounding_gate(
        bad_decision,
        retrieved(),
        DeterministicGroundingJudge(),
        regenerate,
    )

    assert result.escalated is True
    assert result.regeneration_count == 1
    assert result.decision is None
