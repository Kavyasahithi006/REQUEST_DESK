import json
from uuid import UUID

from app.providers.base import ModelProvider, ModelResult


class DemoDecisionProvider(ModelProvider):
    def generate(self, prompt: str, timeout_seconds: float) -> ModelResult:
        context = json.loads(prompt)
        chunks = context.get("retrieved_chunks", [])
        citations = []
        if chunks:
            chunk = chunks[0]
            citations.append({
                "citation_id": chunk["chunk_id"],
                "document_id": chunk["document_id"],
                "document_version": chunk["document_version"],
                "title": chunk["title"],
                "quote": chunk["text"],
                "page": chunk.get("page"),
            })

        requires_approval = context["requires_approval"]
        response = {
            "decision": "approve" if context["request_type"] != "ambiguous" else "unable_to_decide",
            "reasoning": {
                "summary": "The recommendation is based on the request classification, retrieved policy, and available tool evidence.",
                "plan": context["plan_steps"],
            },
            "citations": citations,
            "tool_evidence": context["tool_evidence"],
            "confidence": 0.82,
            "risk_level": context["risk_level"],
            "approval_status": "pending" if requires_approval else "not_required",
            "request_id": str(UUID(context["request_id"])),
            "status": "pending_approval" if requires_approval else "completed",
        }
        return ModelResult(
            text=json.dumps(response),
            provider="demo",
            model="deterministic-demo",
            input_tokens=0,
            output_tokens=0,
        )
