import asyncio

import httpx
from langgraph.checkpoint.memory import MemorySaver

from app.config import Settings
from app.graph.workflow import build_request_graph
from app.main import create_app
from tests.graph.fakes import make_services


services, _, _, _ = make_services()
test_graph = build_request_graph(MemorySaver(), services)
app = create_app(Settings(_env_file=None, environment="test"), database_checker=lambda: True, graph=test_graph)


def get_response(path: str) -> httpx.Response:
    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get(path)

    return asyncio.run(request())


def post_json(path: str, payload: dict[str, object]) -> httpx.Response:
    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(path, json=payload)

    return asyncio.run(request())


def test_health_reports_service_liveness() -> None:
    response = get_response("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_root_serves_request_workbench() -> None:
    response = get_response("/")

    assert response.status_code == 200
    assert "New business request" in response.text


def test_static_stylesheet_is_served() -> None:
    response = get_response("/static/styles.css")

    assert response.status_code == 200
    assert "--sidebar" in response.text


def test_readiness_reports_application_ready() -> None:
    response = get_response("/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"application": "ok", "database": "ok"},
    }


def test_request_endpoint_returns_interpretation() -> None:
    response = post_json("/v1/requests", {
        "user_id": "user-123",
        "text": "Please refund order ORD-42 because it arrived damaged.",
    })

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["request_id"]
    assert body["decision"] == "approve"
    assert body["citations"]
    assert body["tool_evidence"]
    assert body["confidence"] == 0.91


def test_high_risk_request_returns_pending_structured_purchase() -> None:
    response = post_json("/v1/requests", {
        "user_id": "buyer-1",
        "text": "Purchase a $1,200 laptop for engineering, cost center CC-10.",
    })

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "pending_approval"
    assert body["request_type"] == "purchase"
    assert body["approval_status"] == "pending"


def test_request_endpoint_rejects_short_text() -> None:
    response = post_json("/v1/requests", {
        "user_id": "user-123",
        "text": "refund",
    })

    assert response.status_code == 422
