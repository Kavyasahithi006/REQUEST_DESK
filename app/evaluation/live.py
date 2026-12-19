import os

from app.config import Settings
from app.failure.dead_letter import DeadLetterRepository
from app.graph.dependencies import WorkflowServices, load_default_policy_chunks
from app.providers.orchestrator import ModelOrchestrator
from app.providers.grounding import DeterministicGroundingJudge
from app.rag.embeddings import create_embedding_client
from app.rag.postgres import PostgresPolicyRepository
from app.tools.mock import MockTools


class LiveEvaluationError(RuntimeError):
    pass


def validate_live_environment(settings: Settings) -> None:
    if os.getenv("GITHUB_ACTIONS") == "true" or os.getenv("CI") == "true" or os.getenv("CONTINUOUS_INTEGRATION") == "true":
        raise LiveEvaluationError("Live evaluation is prohibited in CI. Run it locally with provider keys.")

    if settings.primary_model_provider == "anthropic" and (
        settings.anthropic_api_key is None or not settings.anthropic_api_key.get_secret_value().strip()
    ):
        raise LiveEvaluationError("ANTHROPIC_API_KEY is required for live Anthropic evaluation")
    if settings.primary_model_provider == "gemini" and (
        settings.google_api_key is None or not settings.google_api_key.get_secret_value().strip()
    ):
        raise LiveEvaluationError("GOOGLE_API_KEY is required for live Gemini evaluation")
    if settings.primary_model_provider == "groq" and (
        settings.groq_api_key is None or not settings.groq_api_key.get_secret_value().strip()
    ):
        raise LiveEvaluationError("GROQ_API_KEY is required for live Groq evaluation")

    if settings.fallback_model_provider == "gemini" and (
        settings.google_api_key is None or not settings.google_api_key.get_secret_value().strip()
    ):
        raise LiveEvaluationError("GOOGLE_API_KEY is required for live Gemini fallback")
    if settings.fallback_model_provider == "groq" and (
        settings.groq_api_key is None or not settings.groq_api_key.get_secret_value().strip()
    ):
        raise LiveEvaluationError("GROQ_API_KEY is required for live Groq fallback")

    if settings.embedding_provider == "gemini" and (
        settings.google_api_key is None or not settings.google_api_key.get_secret_value().strip()
    ):
        raise LiveEvaluationError("GOOGLE_API_KEY is required for live Gemini embeddings")


def create_live_services(settings: Settings, failing_tool: str | None = None) -> WorkflowServices:
    validate_live_environment(settings)

    chunks = load_default_policy_chunks()
    embedding_client = create_embedding_client(settings)
    repository = PostgresPolicyRepository(settings.database_url, embedding_client)
    repository.upsert(chunks)

    tools = MockTools(
        timeout_seconds=settings.tool_timeout_seconds,
        retry_count=settings.tool_retry_count,
        backoff_seconds=settings.tool_backoff_seconds,
    )
    if failing_tool is not None:
        tools.fail_permanently(failing_tool)
    dead_letter_repository = DeadLetterRepository(settings.database_url)

    return WorkflowServices(
        policy_search=repository,
        tools=tools,
        decision_generator=ModelOrchestrator(settings),
        grounding_judge=DeterministicGroundingJudge(),
        dead_letter_writer=dead_letter_repository.record,
        rag_top_k=settings.rag_top_k,
    )
