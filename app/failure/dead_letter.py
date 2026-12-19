from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4

import psycopg
from pydantic import BaseModel, ConfigDict, Field


class DeadLetterCategory(StrEnum):
    PROVIDER = "provider"
    RETRIEVAL = "retrieval"
    TOOL = "tool"
    GRAPH = "graph"
    VALIDATION = "validation"


class DeadLetterRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(default_factory=uuid4)
    request_id: str = Field(min_length=1, max_length=128)
    thread_id: str | None = Field(default=None, max_length=128)
    category: DeadLetterCategory
    safe_detail: str = Field(min_length=1, max_length=4000)
    replay_hint: str | None = Field(default=None, max_length=1000)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class DeadLetterRepository:
    def __init__(self, database_url: str) -> None:
        self.database_url = database_url

    def record(self, record: DeadLetterRecord) -> UUID:
        with psycopg.connect(self.database_url) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO dead_letters
                        (id, request_id, thread_id, category, safe_detail, replay_hint)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        record.id,
                        record.request_id,
                        record.thread_id,
                        record.category.value,
                        record.safe_detail,
                        record.replay_hint,
                    ),
                )
        return record.id
