from typing import Literal

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from app.graph.dependencies import WorkflowServices
from app.graph.nodes import (
    approval_gate_node,
    await_human_node,
    dead_letter_node,
    draft_decision_node,
    execute_tools_node,
    finalize_node,
    gather_evidence_node,
    human_escalation_node,
    intake_node,
    plan_node,
    regenerate_node,
    retrieve_policy_node,
    route_after_approval_gate,
    route_after_human,
    tool_failure_node,
    validate_grounding_node,
)
from app.graph.state import (
    RequestGraphState,
    WorkflowStatus,
)


Route = Literal["next", "tool_failure", "dead_letter", "regenerate", "human_escalation", "approval_gate", "await_human", "execute_tools", "finalize"]


def _route_failure(state: RequestGraphState, success_route: Route) -> Route:
    if state.status == WorkflowStatus.MAX_STEPS_EXCEEDED:
        return "dead_letter"
    if state.status in (WorkflowStatus.FAILED, WorkflowStatus.DEAD_LETTER):
        if state.error_category and state.error_category.value == "tool":
            return "tool_failure"
        return "dead_letter"
    return success_route


def route_after_intake(state: RequestGraphState) -> Route:
    return _route_failure(state, "next")


def route_after_plan(state: RequestGraphState) -> Route:
    return _route_failure(state, "next")


def route_after_retrieval(state: RequestGraphState) -> Route:
    return _route_failure(state, "next")


def route_after_gather(state: RequestGraphState) -> Route:
    return _route_failure(state, "next")


def route_after_draft(state: RequestGraphState) -> Route:
    return _route_failure(state, "next")


def route_after_grounding(state: RequestGraphState) -> Route:
    failure_route = _route_failure(state, "next")
    if failure_route != "next":
        return failure_route
    if state.validation_verdict is None:
        return "dead_letter"
    if state.validation_verdict.status.value == "grounded":
        return "approval_gate"
    return "human_escalation" if state.regeneration_count >= 1 else "regenerate"


def route_after_regeneration(state: RequestGraphState) -> Route:
    failure_route = _route_failure(state, "next")
    return "validate_grounding" if failure_route == "next" else failure_route


def route_after_escalation(state: RequestGraphState) -> Route:
    if state.status == WorkflowStatus.PENDING_APPROVAL:
        return "await_human"
    return _route_failure(state, "finalize")


def route_after_human(state: RequestGraphState) -> Route:
    if state.status in (WorkflowStatus.FAILED, WorkflowStatus.MAX_STEPS_EXCEEDED):
        return "dead_letter"
    if state.status == WorkflowStatus.REJECTED or state.grounding_escalated:
        return "finalize"
    return "execute_tools"


def route_after_execute(state: RequestGraphState) -> Route:
    failure_route = _route_failure(state, "finalize")
    return failure_route


def route_after_dead_letter(state: RequestGraphState) -> Route:
    return "finalize"


def build_request_graph(
    checkpointer: BaseCheckpointSaver,
    services: WorkflowServices,
):
    graph = StateGraph(RequestGraphState)
    graph.add_node("intake", intake_node)
    graph.add_node("plan", plan_node)
    graph.add_node("retrieve_policy", lambda state: retrieve_policy_node(state, services))
    graph.add_node("gather_evidence", lambda state: gather_evidence_node(state, services))
    graph.add_node("draft_decision", lambda state: draft_decision_node(state, services))
    graph.add_node("validate_grounding", lambda state: validate_grounding_node(state, services))
    graph.add_node("regenerate", lambda state: regenerate_node(state, services))
    graph.add_node("human_escalation", human_escalation_node)
    graph.add_node("await_human", await_human_node)
    graph.add_node("approval_gate", approval_gate_node)
    graph.add_node("execute_tools", lambda state: execute_tools_node(state, services))
    graph.add_node("tool_failure", tool_failure_node)
    graph.add_node("dead_letter", lambda state: dead_letter_node(state, services))
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "intake")
    graph.add_conditional_edges("intake", route_after_intake, {
        "next": "plan",
        "tool_failure": "tool_failure",
        "dead_letter": "dead_letter",
    })
    graph.add_conditional_edges("plan", route_after_plan, {
        "next": "retrieve_policy",
        "tool_failure": "tool_failure",
        "dead_letter": "dead_letter",
    })
    graph.add_conditional_edges("retrieve_policy", route_after_retrieval, {
        "next": "gather_evidence",
        "tool_failure": "tool_failure",
        "dead_letter": "dead_letter",
    })
    graph.add_conditional_edges("gather_evidence", route_after_gather, {
        "next": "draft_decision",
        "tool_failure": "tool_failure",
        "dead_letter": "dead_letter",
    })
    graph.add_conditional_edges("draft_decision", route_after_draft, {
        "next": "validate_grounding",
        "tool_failure": "tool_failure",
        "dead_letter": "dead_letter",
    })
    graph.add_conditional_edges("validate_grounding", route_after_grounding, {
        "approval_gate": "approval_gate",
        "regenerate": "regenerate",
        "human_escalation": "human_escalation",
        "tool_failure": "tool_failure",
        "dead_letter": "dead_letter",
    })
    graph.add_conditional_edges("regenerate", route_after_regeneration, {
        "validate_grounding": "validate_grounding",
        "tool_failure": "tool_failure",
        "dead_letter": "dead_letter",
    })
    graph.add_conditional_edges("human_escalation", route_after_escalation, {
        "await_human": "await_human",
        "finalize": "finalize",
        "dead_letter": "dead_letter",
    })
    graph.add_conditional_edges("approval_gate", route_after_approval_gate, {
        "await_human": "await_human",
        "execute_tools": "execute_tools",
        "dead_letter": "dead_letter",
    })
    graph.add_conditional_edges("await_human", route_after_human, {
        "execute_tools": "execute_tools",
        "finalize": "finalize",
        "dead_letter": "dead_letter",
    })
    graph.add_conditional_edges("execute_tools", route_after_execute, {
        "finalize": "finalize",
        "tool_failure": "tool_failure",
        "dead_letter": "dead_letter",
    })
    graph.add_edge("tool_failure", "dead_letter")
    graph.add_conditional_edges("dead_letter", route_after_dead_letter, {"finalize": "finalize"})
    graph.add_edge("finalize", END)

    return graph.compile(checkpointer=checkpointer)


def _config(thread_id: str) -> dict[str, dict[str, str]]:
    return {"configurable": {"thread_id": thread_id}}


def read_request_state(graph, thread_id: str) -> RequestGraphState:
    snapshot = graph.get_state(_config(thread_id))
    if snapshot is None or not snapshot.values:
        raise KeyError(f"No graph state exists for request {thread_id}")
    return RequestGraphState.model_validate(snapshot.values)


def invoke_request_graph(graph, state: RequestGraphState) -> RequestGraphState:
    graph.invoke(state, config=_config(state.thread_id))
    return read_request_state(graph, state.thread_id)


def resume_request_graph(
    graph,
    thread_id: str,
    decision: str,
    subject: str,
    comment: str | None = None,
) -> RequestGraphState:
    graph.invoke(
        Command(resume={"decision": decision, "subject": subject, "comment": comment}),
        config=_config(thread_id),
    )
    return read_request_state(graph, thread_id)
