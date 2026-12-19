from app.graph.nodes import finalize_node, intake_node, plan_node
from app.graph.state import RequestGraphState, WorkflowStatus


def test_intake_node_interprets_request() -> None:
    state = RequestGraphState(
        user_id="user-123",
        request_text="Please refund damaged order ORD-42.",
    )

    result = intake_node(state)

    assert result.step_count == 1
    assert result.interpretation is not None
    assert result.interpretation.request_type.value == "refund"


def test_plan_node_preserves_validated_interpretation() -> None:
    intake = intake_node(RequestGraphState(
        user_id="user-123",
        request_text="Please refund damaged order ORD-42.",
    ))

    result = plan_node(intake)

    assert result.step_count == 2
    assert result.interpretation is not None


def test_missing_interpretation_is_dead_lettered() -> None:
    state = RequestGraphState(
        user_id="user-123",
        request_text="Please process this business request.",
    )

    result = plan_node(state)

    assert result.status == WorkflowStatus.FAILED
    assert result.error is not None


def test_max_steps_is_not_silent() -> None:
    state = RequestGraphState(
        user_id="user-123",
        request_text="Please refund damaged order ORD-42.",
        max_steps=1,
    )

    result = plan_node(intake_node(state))

    assert result.status == WorkflowStatus.MAX_STEPS_EXCEEDED
    assert result.error is not None


def test_finalize_completes_running_workflow() -> None:
    result = finalize_node(plan_node(intake_node(RequestGraphState(
        user_id="user-123",
        request_text="Please refund damaged order ORD-42.",
    ))))

    assert result.status == WorkflowStatus.COMPLETED
    assert result.completed_at is not None
    assert result.final_response is not None
