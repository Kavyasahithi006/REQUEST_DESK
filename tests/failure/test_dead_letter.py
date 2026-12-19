import psycopg

from app.config import Settings
from app.failure.dead_letter import DeadLetterCategory, DeadLetterRecord, DeadLetterRepository


def test_dead_letter_repository_persists_record() -> None:
    settings = Settings(_env_file=None)
    record = DeadLetterRecord(
        request_id="request-phase-9",
        thread_id="thread-phase-9",
        category=DeadLetterCategory.TOOL,
        safe_detail="Tool retry budget exhausted",
        replay_hint="Correct tool availability and replay the request",
    )

    record_id = DeadLetterRepository(settings.database_url).record(record)

    with psycopg.connect(settings.database_url) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT safe_detail FROM dead_letters WHERE id = %s", (record_id,))
            row = cursor.fetchone()

    assert row is not None
    assert row[0] == "Tool retry budget exhausted"
