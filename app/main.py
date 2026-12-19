from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import psycopg
from pydantic import BaseModel

from app.approval.models import ApprovalDecision, ApprovalRequest, PendingApproval
from app.config import Settings, get_settings
from app.domain.models import RequestInput
from app.graph.dependencies import WorkflowServices, create_workflow_services
from app.graph.postgres import postgres_workflow_checkpointer
from app.graph.state import RequestGraphState, WorkflowStatus
from app.graph.workflow import (
    build_request_graph,
    invoke_request_graph,
    read_request_state,
    resume_request_graph,
)
from app.models.response import ResponseStatus, StructuredDecision


class HealthResponse(BaseModel):
    status: Literal["ok"]


class ReadinessResponse(BaseModel):
    status: Literal["ready"]
    checks: dict[str, Literal["ok"]]


def _response_for_state(state: RequestGraphState) -> StructuredDecision:
    if state.final_response is not None:
        return state.final_response
    if state.draft is not None and state.status == WorkflowStatus.PENDING_APPROVAL:
        return state.draft.model_copy(update={
            "approval_status": "pending",
            "status": ResponseStatus.PENDING_APPROVAL,
            "tool_evidence": state.tool_evidence,
            "request_type": state.interpretation.request_type.value if state.interpretation else "ambiguous",
        })
    raise HTTPException(status_code=500, detail="Workflow did not produce a structured response")


def create_app(
    settings: Settings | None = None,
    database_checker: Callable[[], bool] | None = None,
    graph: object | None = None,
    workflow_services: WorkflowServices | None = None,
) -> FastAPI:
    active_settings = settings or get_settings()
    static_dir = Path(__file__).parent / "static"

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        if graph is not None:
            application.state.workflow_graph = graph
            yield
            return

        services = workflow_services or create_workflow_services(active_settings)
        with postgres_workflow_checkpointer(active_settings.database_url) as checkpointer:
            application.state.workflow_graph = build_request_graph(checkpointer, services)
            yield

    application = FastAPI(title=active_settings.app_name, version="0.1.0", lifespan=lifespan)
    if graph is not None:
        application.state.workflow_graph = graph
    application.mount("/static", StaticFiles(directory=static_dir), name="static")

    @application.get("/", include_in_schema=False)
    def home() -> FileResponse:
        return FileResponse(static_dir / "index.html")

    @application.get("/reports/eval_latest.json", include_in_schema=False)
    def evaluation_json() -> FileResponse:
        report = Path(__file__).parents[1] / "reports" / "eval_latest.json"
        if not report.exists():
            raise HTTPException(status_code=404, detail="Evaluation report not found")
        return FileResponse(report, media_type="application/json")

    @application.get("/reports/eval_latest.md", include_in_schema=False)
    def evaluation_markdown() -> FileResponse:
        report = Path(__file__).parents[1] / "reports" / "eval_latest.md"
        if not report.exists():
            raise HTTPException(status_code=404, detail="Evaluation report not found")
        return FileResponse(report, media_type="text/markdown")

    @application.get("/health", response_model=HealthResponse, tags=["operations"])
    def health() -> HealthResponse:
        return HealthResponse(status="ok")

    def check_database() -> Literal["ok"]:
        if database_checker is not None:
            if database_checker() is not True:
                raise RuntimeError("Database readiness check failed")
            return "ok"
        with psycopg.connect(active_settings.database_url, connect_timeout=2) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
        return "ok"

    @application.get("/ready", response_model=ReadinessResponse, tags=["operations"])
    def readiness() -> ReadinessResponse:
        try:
            check_database()
            return ReadinessResponse(status="ready", checks={"application": "ok", "database": "ok"})
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Service is not ready") from exc

    @application.post("/v1/requests", response_model=StructuredDecision, tags=["requests"])
    def create_request(request: RequestInput) -> StructuredDecision:
        request_id = str(uuid4())
        state = RequestGraphState(
            request_id=request_id,
            thread_id=request_id,
            user_id=request.user_id,
            request_text=request.text,
            max_steps=active_settings.max_graph_steps,
        )
        workflow_graph = getattr(application.state, "workflow_graph", None)
        if workflow_graph is None:
            raise HTTPException(status_code=503, detail="Workflow graph is not initialized")
        result = invoke_request_graph(workflow_graph, state)
        return _response_for_state(result)

    @application.get("/v1/requests/{request_id}/approval", response_model=PendingApproval, tags=["approval"])
    def get_approval(request_id: str) -> PendingApproval:
        workflow_graph = getattr(application.state, "workflow_graph", None)
        if workflow_graph is None:
            raise HTTPException(status_code=503, detail="Workflow graph is not initialized")
        try:
            state = read_request_state(workflow_graph, request_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Approval request not found") from exc
        if state.status != WorkflowStatus.PENDING_APPROVAL:
            raise HTTPException(status_code=409, detail="Request is not awaiting approval")
        recommendation = state.draft.decision.value if state.draft else "needs_human_review"
        return PendingApproval(
            request_id=request_id,
            status="pending",
            recommendation=recommendation,
        )

    def resolve_request_approval(
        request_id: str,
        request: ApprovalRequest,
        decision: ApprovalDecision,
    ) -> StructuredDecision:
        workflow_graph = getattr(application.state, "workflow_graph", None)
        if workflow_graph is None:
            raise HTTPException(status_code=503, detail="Workflow graph is not initialized")
        try:
            state = read_request_state(workflow_graph, request_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="Request not found") from exc
        if state.status != WorkflowStatus.PENDING_APPROVAL:
            expected_status = "approved" if decision == ApprovalDecision.APPROVE else "rejected"
            if state.approval_status.value == expected_status:
                return _response_for_state(state)
            raise HTTPException(status_code=409, detail="Request is not awaiting this decision")
        resumed = resume_request_graph(
            workflow_graph,
            request_id,
            decision.value,
            request.subject,
            request.comment,
        )
        return _response_for_state(resumed)

    @application.post("/v1/requests/{request_id}/approve", response_model=StructuredDecision, tags=["approval"])
    def approve_request(request_id: str, request: ApprovalRequest) -> StructuredDecision:
        return resolve_request_approval(request_id, request, ApprovalDecision.APPROVE)

    @application.post("/v1/requests/{request_id}/reject", response_model=StructuredDecision, tags=["approval"])
    def reject_request(request_id: str, request: ApprovalRequest) -> StructuredDecision:
        return resolve_request_approval(request_id, request, ApprovalDecision.REJECT)

    return application


app = create_app()
