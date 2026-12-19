from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import UUID
import json
import logging

logger = logging.getLogger(__name__)
from app.config import Settings
from app.failure.dead_letter import DeadLetterRecord, DeadLetterRepository
from app.providers.demo import DemoDecisionProvider
from app.providers.grounding import DeterministicGroundingJudge, GroundingJudge
from app.providers.orchestrator import ModelOrchestrator
from app.rag.embeddings import create_embedding_client
from app.rag.models import PolicyChunk, RetrievedCitation
from app.rag.postgres import PostgresPolicyRepository
from app.rag.service import PolicyRetriever
from app.tools.mock import MockTools
from app.tools.models import (
    BudgetCheckInput,
    BudgetCheckOutput,
    CreateTicketInput,
    CreateTicketOutput,
    OrderStatusInput,
    OrderStatusOutput,
    ToolEvidence,
)


class PolicySearch(Protocol):
    def retrieve(self, query: str, top_k: int = 5) -> list[RetrievedCitation]: ...


class ToolAdapter(Protocol):
    def get_order_status(self, request: OrderStatusInput) -> tuple[OrderStatusOutput | None, ToolEvidence]: ...
    def check_budget(self, request: BudgetCheckInput) -> tuple[BudgetCheckOutput | None, ToolEvidence]: ...
    def create_ticket(self, request: CreateTicketInput) -> tuple[CreateTicketOutput | None, ToolEvidence]: ...


class DecisionGenerator(Protocol):
    def generate(self, prompt: str): ...


DeadLetterWriter = Callable[[DeadLetterRecord], UUID | str]


@dataclass(frozen=True)
class WorkflowServices:
    policy_search: PolicySearch
    tools: ToolAdapter
    decision_generator: DecisionGenerator
    grounding_judge: GroundingJudge
    dead_letter_writer: DeadLetterWriter
    rag_top_k: int = 5


def load_default_policy_chunks() -> tuple[PolicyChunk, ...]:
    policy_path = Path(__file__).parents[1] / "rag" / "default_policy.json"
    raw_chunks = json.loads(policy_path.read_text(encoding="utf-8"))
    return tuple(PolicyChunk.model_validate(item) for item in raw_chunks)


def create_workflow_services(
    settings: Settings,
    *,
    policy_search: PolicySearch | None = None,
    tools: ToolAdapter | None = None,
    decision_generator: DecisionGenerator | None = None,
    grounding_judge: GroundingJudge | None = None,
    dead_letter_writer: DeadLetterWriter | None = None,
) -> WorkflowServices:
    chunks = load_default_policy_chunks()
    if policy_search is None:
        if settings.environment == "production":
            embedding_client = create_embedding_client(settings)
            repository = PostgresPolicyRepository(settings.database_url, embedding_client)
            repository.upsert(chunks)
            policy_search = repository
        else:
            policy_search = PolicyRetriever(chunks)

    if tools is None:
        tools = MockTools(
            timeout_seconds=settings.tool_timeout_seconds,
            retry_count=settings.tool_retry_count,
            backoff_seconds=settings.tool_backoff_seconds,
        )

        if decision_generator is None:
            if settings.use_demo_provider:
                logger.warning("Demo decision provider is active; responses are not model-generated.")
                demo_provider = DemoDecisionProvider()
                decision_generator = ModelOrchestrator(settings, primary=demo_provider, fallback=demo_provider)
            else:
                decision_generator = ModelOrchestrator(settings)

    if grounding_judge is None:
        grounding_judge = DeterministicGroundingJudge()

    if dead_letter_writer is None:
        repository = DeadLetterRepository(settings.database_url)
        dead_letter_writer = repository.record

    return WorkflowServices(
        policy_search=policy_search,
        tools=tools,
        decision_generator=decision_generator,
        grounding_judge=grounding_judge,
        dead_letter_writer=dead_letter_writer,
        rag_top_k=settings.rag_top_k,
    )
