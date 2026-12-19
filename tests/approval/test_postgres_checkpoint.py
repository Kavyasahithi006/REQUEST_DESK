from langgraph.types import Command
from uuid import uuid4

from app.config import Settings
from app.domain.interpreter import interpret_request
from app.domain.models import RequestInput
from app.graph.state import RequestGraphState
from app.graph.workflow import build_request_graph
from app.graph.postgres import postgres_workflow_checkpointer
from tests.graph.fakes import make_services


def test_postgres_checkpoint_preserves_interrupt_for_restart() -> None:
    settings = Settings(_env_file=None)
    interpretation = interpret_request(RequestInput(
        user_id="buyer-1",
        text="Purchase a $1,200 laptop for the engineering team.",
    ))
    state = RequestGraphState(
        user_id="buyer-1",
        request_text="Purchase a $1,200 laptop for the engineering team.",
        interpretation=interpretation,
        thread_id=f"thread-{uuid4()}",
    )
    services, _, _, _ = make_services()

    with postgres_workflow_checkpointer(settings.database_url) as checkpointer:
        graph = build_request_graph(checkpointer, services)
        initial = graph.invoke(
            state,
            config={"configurable": {"thread_id": state.thread_id}},
        )
        assert "__interrupt__" in initial

    with postgres_workflow_checkpointer(settings.database_url) as checkpointer:
        graph = build_request_graph(checkpointer, services)
        snapshot = graph.get_state({"configurable": {"thread_id": state.thread_id}})

        assert snapshot is not None
        assert snapshot.next == ("await_human",)

        resumed = graph.invoke(
            Command(resume={"decision": "reject", "subject": "approver-1", "comment": "Rejected after restart"}),
            config={"configurable": {"thread_id": state.thread_id}},
        )
        result = RequestGraphState.model_validate(resumed)

        assert result.approval_status.value == "rejected"
