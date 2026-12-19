import json
from typing import Literal

from app.config import Settings
from app.failure.dead_letter import DeadLetterRecord
from app.graph.dependencies import WorkflowServices
from app.providers.base import ModelProvider, ModelResult
from app.providers.grounding import DeterministicGroundingJudge
from app.providers.orchestrator import ModelOrchestrator
from app.rag.models import PolicyChunk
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


class ScriptedDecisionProvider(ModelProvider):
    def __init__(self, mode: Literal["valid", "bad_then_valid", "always_bad"] = "valid") -> None:
        self.mode = mode
        self.calls = 0

    def generate(self, prompt: str, timeout_seconds: float) -> ModelResult:
        self.calls += 1
        context = json.loads(prompt)
        chunks = context["retrieved_chunks"]
        chunk = chunks[0]
        if self.mode == "always_bad" or (self.mode == "bad_then_valid" and self.calls == 1):
            citation_id = "fabricated-policy-chunk"
        else:
            citation_id = chunk["chunk_id"]

        requires_approval = context["requires_approval"]
        payload = {
            "decision": "approve",
            "reasoning": {
                "summary": "The request is supported by retrieved policy and tool evidence.",
                "plan": context["plan_steps"],
            },
            "citations": [{
                "citation_id": citation_id,
                "document_id": chunk["document_id"],
                "document_version": chunk["document_version"],
                "title": chunk["title"],
                "quote": chunk["text"],
                "page": chunk.get("page"),
            }],
            "tool_evidence": context["tool_evidence"],
            "confidence": 0.91,
            "risk_level": context["risk_level"],
            "approval_status": "pending" if requires_approval else "not_required",
            "request_id": context["request_id"],
            "status": "pending_approval" if requires_approval else "completed",
        }
        return ModelResult(
            text=json.dumps(payload),
            provider="test-fake",
            model="scripted",
            input_tokens=12,
            output_tokens=20,
        )


class RecordingTools(MockTools):
    def __init__(self, fail_order: bool = False, fail_ticket: bool = False) -> None:
        super().__init__(retry_count=0, sleeper=lambda _: None)
        self.calls: list[str] = []
        if fail_order:
            self.fail_permanently("get_order_status")
        if fail_ticket:
            self.fail_permanently("create_ticket")

    def get_order_status(self, request: OrderStatusInput) -> tuple[OrderStatusOutput | None, ToolEvidence]:
        self.calls.append("get_order_status")
        return super().get_order_status(request)

    def check_budget(self, request: BudgetCheckInput) -> tuple[BudgetCheckOutput | None, ToolEvidence]:
        self.calls.append("check_budget")
        return super().check_budget(request)

    def create_ticket(self, request: CreateTicketInput) -> tuple[CreateTicketOutput | None, ToolEvidence]:
        self.calls.append("create_ticket")
        return super().create_ticket(request)


class MemoryDeadLetterSink:
    def __init__(self) -> None:
        self.records: list[DeadLetterRecord] = []

    def record(self, record: DeadLetterRecord) -> str:
        self.records.append(record)
        return str(record.id)


def make_services(
    mode: Literal["valid", "bad_then_valid", "always_bad"] = "valid",
    fail_order: bool = False,
    fail_ticket: bool = False,
    chunks: tuple[PolicyChunk, ...] | None = None,
) -> tuple[WorkflowServices, ScriptedDecisionProvider, RecordingTools, MemoryDeadLetterSink]:
    settings = Settings(_env_file=None, environment="test")
    if chunks is None:
        from app.graph.dependencies import load_default_policy_chunks
        chunks = load_default_policy_chunks()
    retriever = PolicyRetriever(chunks)
    tools = RecordingTools(fail_order=fail_order, fail_ticket=fail_ticket)
    provider = ScriptedDecisionProvider(mode)
    orchestrator = ModelOrchestrator(settings, primary=provider, fallback=provider)
    sink = MemoryDeadLetterSink()
    services = WorkflowServices(
        policy_search=retriever,
        tools=tools,
        decision_generator=orchestrator,
        grounding_judge=DeterministicGroundingJudge(),
        dead_letter_writer=sink.record,
        rag_top_k=5,
    )
    return services, provider, tools, sink
