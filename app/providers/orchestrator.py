from enum import StrEnum
import json
import logging
import re
from app.config import Settings
from app.models.response import StructuredDecision
from app.providers.adapters import create_provider
from app.providers.base import ModelProvider, ModelResult
logger = logging.getLogger(__name__)


def _parse_decision(text: str) -> StructuredDecision:
    cleaned = text.strip()
    fenced = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL)
    if fenced:
        cleaned = fenced.group(1).strip()
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start != -1 and end > start:
        cleaned = cleaned[start:end + 1]
    return StructuredDecision.model_validate(json.loads(cleaned))

class GenerationStatus(StrEnum):
    GENERATED = "generated"
    ESCALATED = "escalated"
    FAILED = "failed"


class GenerationResult:
    def __init__(
        self,
        status: GenerationStatus,
        decision: StructuredDecision | None = None,
        provider_results: tuple[ModelResult, ...] = (),
        regeneration_count: int = 0,
        error: str | None = None,
    ) -> None:
        self.status = status
        self.decision = decision
        self.provider_results = provider_results
        self.regeneration_count = regeneration_count
        self.error = error


class ModelOrchestrator:
    def __init__(
        self,
        settings: Settings,
        primary: ModelProvider | None = None,
        fallback: ModelProvider | None = None,
    ) -> None:
        self.settings = settings
        self.primary = primary
        self.fallback = fallback

    def generate(self, prompt: str) -> GenerationResult:
        provider_results: list[ModelResult] = []

        primary = self.primary or create_provider(
            self.settings,
            self.settings.primary_model_provider,
        )
        try:
            result = primary.generate(prompt, self.settings.model_timeout_seconds)
            provider_results.append(result)
            return GenerationResult(
                status=GenerationStatus.GENERATED,
                decision=_parse_decision(result.text),
                provider_results=tuple(provider_results),
            )
        except Exception as primary_error:
            logger.warning("Primary provide" \
            "r failed: %s: %s", type(primary_error).__name__, primary_error)
            try:
                fallback = self.fallback or create_provider(
                    self.settings,
                    self.settings.fallback_model_provider,
                )
                result = fallback.generate(prompt, self.settings.model_timeout_seconds)
                provider_results.append(result)
                return GenerationResult(
                    status=GenerationStatus.GENERATED,
                    decision=_parse_decision(result.text),
                    provider_results=tuple(provider_results),
                )
            except Exception as fallback_error:
                return GenerationResult(
                    status=GenerationStatus.FAILED,
                    provider_results=tuple(provider_results),
                    error=f"Primary and fallback generation failed: {primary_error}; {fallback_error}",
                )
