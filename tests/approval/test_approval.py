import asyncio

import httpx

from app.approval.models import ApprovalDecision, ApprovalRequest
from app.approval.service import allow_side_effect, resolve_approval
from app.config import Settings
from app.domain.models import RequestInput
from app.domain.interpreter import interpret_request
from app.graph.state import ApprovalStatus, RequestGraphState, WorkflowStatus
from app.graph.workflow import build_request_graph
from app.main import create_app
from langgraph.checkpoint.memory import MemorySaver
from tests.graph.fakes import make_services


services, _, _, _ = make_services()
test_graph = build_request_graph(MemorySaver(), services)
api_app = create_app(Settings(_env_file=None, environment="test"), graph=test_graph)


def post_json(path: str, payload: dict[str, object]) -> httpx.Response:
    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=api_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(path, json=payload)

    return asyncio.run(request())


def get_json(path: str) -> httpx.Response:
    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=api_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path)

    return asyncio.run(request())


def high_risk_state() -> RequestGraphState:
    interpretation = interpret_request(RequestInput(
        user_id="buyer-1",
        text="Purchase a $1,200 laptop for the engineering team.",
    ))
    return RequestGraphState(
        user_id="buyer-1",
        request_text="Purchase a $1,200 laptop for the engineering team.",
        interpretation=interpretation,
        status=WorkflowStatus.PENDING_APPROVAL,
        approval_status=ApprovalStatus.PENDING,
    )


def test_high_risk_request_is_pending_and_requires_approval() -> None:
    state = high_risk_state()

    assert state.interpretation is not None
    assert state.interpretation.requires_approval is True
    assert state.status == WorkflowStatus.PENDING_APPROVAL
    assert allow_side_effect(state) is False


def test_approval_allows_side_effect_and_records_actor() -> None:
    state = resolve_approval(
        high_risk_state(),
        ApprovalRequest(subject="approver-1", comment="Approved for budget review"),
        ApprovalDecision.APPROVE,
    )

    assert state.approval_status == ApprovalStatus.APPROVED
    assert state.approval_subject == "approver-1"
    assert allow_side_effect(state) is True


def test_rejection_blocks_side_effect() -> None:
    state = resolve_approval(
        high_risk_state(),
        ApprovalRequest(subject="approver-1", comment="Not approved"),
        ApprovalDecision.REJECT,
    )

    assert state.status == WorkflowStatus.REJECTED
    assert state.approval_status == ApprovalStatus.REJECTED
    assert allow_side_effect(state) is False


def test_approval_api_is_pending_then_conflicts_after_rejection() -> None:
    created = post_json("/v1/requests", {
        "user_id": "buyer-1",
        "text": "Purchase a $1,200 laptop for the engineering team.",
    })
    assert created.status_code == 200
    request_id = created.json()["request_id"]

    pending = get_json(f"/v1/requests/{request_id}/approval")
    assert pending.status_code == 200
    assert pending.json()["status"] == "pending"

    rejected = post_json(f"/v1/requests/{request_id}/reject", {
        "subject": "approver-1",
        "comment": "Budget unavailable",
    })
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"

    approved = post_json(f"/v1/requests/{request_id}/approve", {
        "subject": "approver-2",
    })
    assert approved.status_code == 409


def test_repeated_rejection_is_stable() -> None:
    first = resolve_approval(
        high_risk_state(),
        ApprovalRequest(subject="approver-1"),
        ApprovalDecision.REJECT,
    )
    second = resolve_approval(
        first,
        ApprovalRequest(subject="approver-1"),
        ApprovalDecision.REJECT,
    )

    assert second.status == WorkflowStatus.REJECTED
    assert second.approval_status == ApprovalStatus.REJECTED
