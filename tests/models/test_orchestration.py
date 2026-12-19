import json

from app.config import Settings
from app.providers.base import ModelProvider, ModelResult
from app.providers.orchestrator import GenerationStatus, ModelOrchestrator


class FakeProvider(ModelProvider):
    def __init__(self, payload: dict[str, object] | None = None, error: Exception | None = None) -> None:
        self.payload = payload
        self.error = error

    def generate(self, prompt: str, timeout_seconds: float) -> ModelResult:
        if self.error is not None:
            raise self.error
        assert self.payload is not None
        return ModelResult(
            text=json.dumps(self.payload),
            provider="fake",
            model="fake-model",
            input_tokens=10,
            output_tokens=20,
        )


def valid_payload() -> dict[str, object]:
    return {
        "decision": "approve",
        "reasoning": {"summary": "The refund is supported.", "plan": ["Check policy", "Return decision"]},
        "citations": [],
        "tool_evidence": [],
        "confidence": 0.9,
        "risk_level": "low",
        "approval_status": "not_required",
        "request_id": "12345678-1234-5678-1234-567812345678",
        "status": "completed",
    }


def test_primary_failure_uses_fallback_provider() -> None:
    settings = Settings(_env_file=None)
    orchestrator = ModelOrchestrator(
        settings,
        primary=FakeProvider(error=RuntimeError("primary unavailable")),
        fallback=FakeProvider(payload=valid_payload()),
    )

    result = orchestrator.generate("Generate a refund decision")

    assert result.status == GenerationStatus.GENERATED
    assert result.decision is not None
    assert len(result.provider_results) == 1


def test_primary_success_does_not_call_fallback() -> None:
    settings = Settings(_env_file=None)
    orchestrator = ModelOrchestrator(
        settings,
        primary=FakeProvider(payload=valid_payload()),
        fallback=FakeProvider(error=RuntimeError("fallback should not run")),
    )

    result = orchestrator.generate("Generate a refund decision")

    assert result.status == GenerationStatus.GENERATED
    assert len(result.provider_results) == 1


def test_both_provider_failures_return_failed_result() -> None:
    settings = Settings(_env_file=None)
    orchestrator = ModelOrchestrator(
        settings,
        primary=FakeProvider(error=RuntimeError("primary unavailable")),
        fallback=FakeProvider(error=RuntimeError("fallback unavailable")),
    )

    result = orchestrator.generate("Generate a refund decision")

    assert result.status == GenerationStatus.FAILED
    assert result.error is not None
