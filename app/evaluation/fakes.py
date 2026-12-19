import json
from typing import Literal

from app.config import Settings
from app.evaluation.models import GoldenCase
from app.failure.dead_letter import DeadLetterRecord
from app.graph.dependencies import WorkflowServices, load_default_policy_chunks
from app.providers.base import ModelProvider, ModelResult
from app.providers.grounding import DeterministicGroundingJudge
from app.providers.orchestrator import ModelOrchestrator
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


class EvaluationProvider(ModelProvider):
    def __init__(self, mode: Literal["valid", "bad_then_valid", "always_bad"]) -> None:
        self.mode = mode
        self.calls = 0

    def generate(self, prompt: str, timeout_seconds: float) -> ModelResult:
        self.calls += 1
        context = json.loads(prompt)
        chunk = context["retrieved_chunks"][0]
        if self.mode == "always_bad" or (self.mode == "bad_then_valid" and self.calls == 1):
            citation_id = "fabricated-policy-chunk"
        else:
            citation_id = chunk["chunk_id"]
        requires_approval = context["requires_approval"]
        payload = {
            "decision": "unable_to_decide" if context["request_type"] == "ambiguous" else "approve",
            "reasoning": {
                "summary": "The recommendation uses retrieved policy and tool evidence.",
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
            "confidence": 0.88,
            "risk_level": context["risk_level"],
            "approval_status": "pending" if requires_approval else "not_required",
            "request_id": context["request_id"],
            "status": "pending_approval" if requires_approval else "completed",
        }
        return ModelResult(
            text=json.dumps(payload),
            provider="evaluation-fake",
            model="deterministic-eval",
            input_tokens=0,
            output_tokens=0,
        )


class EvaluationTools(MockTools):
    def __init__(self, failing_tool: str | None) -> None:
        super().__init__(retry_count=0, sleeper=lambda _: None)
        self.calls: list[str] = []
        if failing_tool is not None:
            self.fail_permanently(failing_tool)

    def get_order_status(self, request: OrderStatusInput) -> tuple[OrderStatusOutput | None, ToolEvidence]:
        self.calls.append("get_order_status")
        return super().get_order_status(request)

    def check_budget(self, request: BudgetCheckInput) -> tuple[BudgetCheckOutput | None, ToolEvidence]:
        self.calls.append("check_budget")
        return super().check_budget(request)

    def create_ticket(self, request: CreateTicketInput) -> tuple[CreateTicketOutput | None, ToolEvidence]:
        self.calls.append("create_ticket")
        return super().create_ticket(request)


class EvaluationDeadLetters:
    def __init__(self) -> None:
        self.records: list[DeadLetterRecord] = []

    def record(self, record: DeadLetterRecord) -> str:
        self.records.append(record)
        return str(record.id)


def services_for_case(case: GoldenCase) -> tuple[WorkflowServices, EvaluationTools, EvaluationDeadLetters]:
    failing_tool = case.expected_tool if case.expect_tool_failure else None
    tools = EvaluationTools(failing_tool)
    dead_letters = EvaluationDeadLetters()
    provider = EvaluationProvider(case.grounding_mode)
    settings = Settings(_env_file=None, environment="test")
    services = WorkflowServices(
        policy_search=PolicyRetriever(load_default_policy_chunks()),
        tools=tools,
        decision_generator=ModelOrchestrator(settings, primary=provider, fallback=provider),
        grounding_judge=DeterministicGroundingJudge(),
        dead_letter_writer=dead_letters.record,
        rag_top_k=5,
    )
    return services, tools, dead_letters
