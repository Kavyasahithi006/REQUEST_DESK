import pytest

from app.tools.mock import MockTools
from app.tools.models import (
    BudgetCheckInput,
    CreateTicketInput,
    OrderStatusInput,
    ToolStatus,
)


def test_get_order_status_success() -> None:
    tools = MockTools()

    output, evidence = tools.get_order_status(OrderStatusInput(order_id="ORD-42"))

    assert output is not None
    assert output.delivered is True
    assert evidence.status == ToolStatus.SUCCEEDED
    assert evidence.reference_id == "ORD-42"


def test_transient_failure_retries_with_backoff() -> None:
    sleeps: list[float] = []
    tools = MockTools(retry_count=2, backoff_seconds=0.25, sleeper=sleeps.append)
    tools.fail_next_transient("check_budget", count=2)

    output, evidence = tools.check_budget(BudgetCheckInput(
        cost_center="CC-100",
        amount=750.0,
        currency="USD",
    ))

    assert output is not None
    assert evidence.status == ToolStatus.SUCCEEDED
    assert evidence.attempt_count == 3
    assert sleeps == [0.25, 0.5]


def test_retry_exhaustion_returns_failed_evidence() -> None:
    tools = MockTools(retry_count=2, sleeper=lambda _: None)
    tools.fail_next_transient("get_order_status", count=3)

    output, evidence = tools.get_order_status(OrderStatusInput(order_id="ORD-99"))

    assert output is None
    assert evidence.status == ToolStatus.FAILED
    assert evidence.attempt_count == 3


def test_timeout_returns_failed_evidence() -> None:
    tools = MockTools(retry_count=1, sleeper=lambda _: None)
    tools.fail_with_timeout("check_budget")

    output, evidence = tools.check_budget(BudgetCheckInput(
        cost_center="CC-200",
        amount=100.0,
    ))

    assert output is None
    assert evidence.status == ToolStatus.FAILED
    assert evidence.attempt_count == 2


def test_permanent_failure_is_not_retried() -> None:
    tools = MockTools(retry_count=3, sleeper=lambda _: None)
    tools.fail_permanently("get_order_status")

    output, evidence = tools.get_order_status(OrderStatusInput(order_id="ORD-1"))

    assert output is None
    assert evidence.status == ToolStatus.FAILED
    assert evidence.attempt_count == 1


def test_duplicate_ticket_create_is_idempotent() -> None:
    tools = MockTools()
    request = CreateTicketInput(
        request_id="REQ-12345678",
        category="refund",
        summary="Damaged order requires refund review.",
    )

    first, first_evidence = tools.create_ticket(request)
    duplicate, duplicate_evidence = tools.create_ticket(request)

    assert first is not None
    assert first.status == "open"
    assert duplicate is not None
    assert duplicate.status == "duplicate"
    assert duplicate.ticket_id == first.ticket_id
    assert first_evidence.status == ToolStatus.SUCCEEDED
    assert duplicate_evidence.status == ToolStatus.SUCCEEDED


@pytest.mark.parametrize("amount", [0, -1])
def test_budget_schema_rejects_non_positive_amount(amount: float) -> None:
    with pytest.raises(ValueError):
        BudgetCheckInput(cost_center="CC-1", amount=amount)
