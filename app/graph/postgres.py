from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer


_ALLOWED_CHECKPOINT_TYPES = [
    ("app.domain.models", "RequestInterpretation"),
    ("app.domain.models", "RequestType"),
    ("app.domain.models", "RiskLevel"),
    ("app.failure.dead_letter", "DeadLetterCategory"),
    ("app.graph.state", "ApprovalStatus"),
    ("app.graph.state", "WorkflowStatus"),
    ("app.models.response", "Decision"),
    ("app.models.response", "ResponseStatus"),
    ("app.models.response", "StructuredDecision"),
    ("app.providers.grounding", "GroundingStatus"),
    ("app.providers.grounding", "GroundingVerdict"),
    ("app.rag.models", "RetrievedCitation"),
    ("app.tools.models", "ToolEvidence"),
    ("app.tools.models", "ToolStatus"),
]


@contextmanager
def postgres_workflow_checkpointer(database_url: str) -> Iterator[PostgresSaver]:
    serde = JsonPlusSerializer(allowed_msgpack_modules=_ALLOWED_CHECKPOINT_TYPES)
    with psycopg.connect(
        database_url,
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
    ) as connection:
        checkpointer = PostgresSaver(connection, serde=serde)
        checkpointer.setup()
        yield checkpointer
