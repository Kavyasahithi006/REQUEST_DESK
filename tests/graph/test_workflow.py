from uuid import uuid4

from langgraph.checkpoint.memory import MemorySaver

from app.graph.state import ApprovalStatus, RequestGraphState, WorkflowStatus
from app.graph.workflow import build_request_graph, invoke_request_graph, resume_request_graph
from app.models.response import ResponseStatus
from tests.graph.fakes import make_services


def make_state(text: str, max_steps: int = 12) -> RequestGraphState:
    request_id = str(uuid4())
    return RequestGraphState(
        request_id=request_id,
        thread_id=request_id,
        user_id="workflow-test",
        request_text=text,
        max_steps=max_steps,
    )


def make_graph(mode: str = "valid", **kwargs):
    services, provider, tools, sink = make_services(mode=mode, **kwargs)
    graph = build_request_graph(MemorySaver(), services)
    return graph, services, provider, tools, sink


def test_full_happy_path_retrieves_policy_gathers_evidence_and_returns_structured_decision() -> None:
    graph, _, _, tools, _ = make_graph()
    state = make_state("Please refund damaged order ORD-42 within 30 days.")

    result = invoke_request_graph(graph, state)

    assert result.status == WorkflowStatus.COMPLETED
    assert result.final_response is not None
    assert result.final_response.status == ResponseStatus.COMPLETED
    assert result.final_response.decision.value == "approve"
    assert result.final_response.request_type == "refund"
    assert result.final_response.citations
    assert result.final_response.tool_evidence
    assert result.final_response.confidence == 0.91
    assert result.retrieved_citations
    assert "get_order_status" in tools.calls
    assert "create_ticket" not in tools.calls


def test_regenerate_then_passes_grounding() -> None:
    graph, _, provider, _, _ = make_graph(mode="bad_then_valid")
    result = invoke_request_graph(graph, make_state("Please refund damaged order ORD-42 within 30 days."))

    assert result.status == WorkflowStatus.COMPLETED
    assert result.regeneration_count == 1
    assert provider.calls == 2
    assert result.validation_verdict is not None
    assert result.validation_verdict.status.value == "grounded"


def test_regenerate_then_escalates_to_human() -> None:
    graph, _, provider, tools, _ = make_graph(mode="always_bad")
    state = make_state("Please refund damaged order ORD-43 within 30 days.")
    initial = graph.invoke(state, config={"configurable": {"thread_id": state.thread_id}})
    pending = graph.get_state({"configurable": {"thread_id": state.thread_id}})
    result = RequestGraphState.model_validate(pending.values)

    assert "__interrupt__" in initial
    assert provider.calls == 2
    assert result.status == WorkflowStatus.PENDING_APPROVAL
    assert result.grounding_escalated is True
    assert "create_ticket" not in tools.calls

    resumed = resume_request_graph(graph, state.thread_id, "approve", "reviewer-1", "Manually reviewed")
    assert resumed.final_response is not None
    assert resumed.final_response.status == ResponseStatus.ESCALATED
    assert "create_ticket" not in tools.calls


def test_high_risk_interrupt_then_approve_runs_ticket_after_approval() -> None:
    graph, _, _, tools, _ = make_graph()
    state = make_state("Purchase a $1,200 laptop for engineering, cost center CC-10.")
    initial = graph.invoke(state, config={"configurable": {"thread_id": state.thread_id}})
    pending = RequestGraphState.model_validate(
        graph.get_state({"configurable": {"thread_id": state.thread_id}}).values
    )

    assert "__interrupt__" in initial
    assert pending.status == WorkflowStatus.PENDING_APPROVAL
    assert pending.approval_status == ApprovalStatus.PENDING
    assert "create_ticket" not in tools.calls

    result = resume_request_graph(graph, state.thread_id, "approve", "approver-1", "Approved")

    assert result.status == WorkflowStatus.COMPLETED
    assert result.approval_status == ApprovalStatus.APPROVED
    assert tools.calls[-1] == "create_ticket"
    assert result.final_response is not None
    assert result.final_response.approval_status == "approved"
    assert result.final_response.request_type == "purchase"


def test_reject_has_no_ticket_side_effect() -> None:
    graph, _, _, tools, _ = make_graph()
    state = make_state("Purchase a $1,200 laptop for engineering, cost center CC-11.")
    graph.invoke(state, config={"configurable": {"thread_id": state.thread_id}})

    result = resume_request_graph(graph, state.thread_id, "reject", "approver-1", "Rejected")

    assert result.status == WorkflowStatus.REJECTED
    assert result.final_response is not None
    assert result.final_response.status == ResponseStatus.REJECTED
    assert "create_ticket" not in tools.calls


def test_golden_tool_failure_001_routes_to_dead_letter() -> None:
    graph, _, _, tools, sink = make_graph(fail_order=True)
    result = invoke_request_graph(graph, make_state("Refund order ORD-201 but the order status tool is unavailable."))

    assert result.status == WorkflowStatus.FAILED
    assert result.dlq_record_id is not None
    assert len(sink.records) == 1
    assert sink.records[0].category.value == "tool"
    assert tools.calls == ["get_order_status"]
    assert result.final_response is not None
    assert result.final_response.decision.value == "unable_to_decide"


def test_golden_tool_failure_002_routes_to_dead_letter() -> None:
    graph, _, _, tools, sink = make_graph()
    tools.fail_permanently("check_budget")
    result = invoke_request_graph(graph, make_state("Purchase $400 supplies but the budget tool is unavailable."))

    assert result.status == WorkflowStatus.FAILED
    assert result.dlq_record_id is not None
    assert len(sink.records) == 1
    assert sink.records[0].category.value == "tool"
    assert tools.calls == ["check_budget"]
    assert result.final_response is not None
    assert result.final_response.decision.value == "unable_to_decide"


def test_golden_citation_003_regenerates_then_escalates() -> None:
    graph, _, provider, tools, _ = make_graph(mode="always_bad")
    state = make_state("Refund $1,200 for order ORD-302 with a policy exception.")
    graph.invoke(state, config={"configurable": {"thread_id": state.thread_id}})

    result = resume_request_graph(graph, state.thread_id, "approve", "human-reviewer", "Manually reviewed")

    assert provider.calls == 2
    assert result.grounding_escalated is True
    assert result.regeneration_count == 1
    assert result.validation_verdict is not None
    assert result.validation_verdict.status.value == "ungrounded"
    assert "create_ticket" not in tools.calls


def test_tool_failure_routes_to_dead_letter() -> None:
    graph, _, _, _, sink = make_graph(fail_order=True)
    result = invoke_request_graph(graph, make_state("Please refund damaged order ORD-44 within 30 days."))

    assert result.status == WorkflowStatus.FAILED
    assert result.dlq_record_id is not None
    assert len(sink.records) == 1
    assert sink.records[0].category.value == "tool"


def test_max_steps_routes_to_dead_letter() -> None:
    graph, _, _, _, sink = make_graph()
    result = invoke_request_graph(
        graph,
        make_state("Please refund damaged order ORD-45 within 30 days.", max_steps=1),
    )

    assert result.status == WorkflowStatus.FAILED
    assert result.dlq_record_id is not None
    assert len(sink.records) == 1
    assert sink.records[0].category.value == "graph"


def test_memory_checkpoint_retains_request_state() -> None:
    graph, _, _, _, _ = make_graph()
    state = make_state("Please refund damaged order ORD-46 within 30 days.")

    result = invoke_request_graph(graph, state)
    snapshot = graph.get_state({"configurable": {"thread_id": state.thread_id}})

    assert snapshot is not None
    assert snapshot.values["status"] == WorkflowStatus.COMPLETED
    assert result.final_response is not None
