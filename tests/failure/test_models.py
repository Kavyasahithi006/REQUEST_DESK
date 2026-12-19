import pytest

from app.failure.dead_letter import DeadLetterCategory, DeadLetterRecord


def test_dead_letter_record_rejects_empty_detail() -> None:
    with pytest.raises(ValueError):
        DeadLetterRecord(
            request_id="request-1",
            category=DeadLetterCategory.TOOL,
            safe_detail="",
        )
