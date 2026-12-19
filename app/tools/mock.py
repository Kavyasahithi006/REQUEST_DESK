from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import time
from typing import TypeVar
from datetime import date, timedelta

from app.tools.errors import ToolPermanentError, ToolTimeoutError, ToolTransientError
from app.tools.models import (
    BudgetCheckInput,
    BudgetCheckOutput,
    CreateTicketInput,
    CreateTicketOutput,
    OrderStatusInput,
    OrderStatusOutput,
    ToolEvidence,
    ToolStatus,
)


T = TypeVar("T")


class MockTools:
    def __init__(
        self,
        *,
        timeout_seconds: float = 5.0,
        retry_count: int = 2,
        backoff_seconds: float = 0.25,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.retry_count = retry_count
        self.backoff_seconds = backoff_seconds
        self.sleeper = sleeper
        self._transient_failures: dict[str, int] = {}
        self._timeouts: set[str] = set()
        self._permanent_failures: set[str] = set()
        self._tickets: dict[str, CreateTicketOutput] = {}

    def fail_next_transient(self, operation: str, count: int = 1) -> None:
        self._transient_failures[operation] = count

    def fail_with_timeout(self, operation: str) -> None:
        self._timeouts.add(operation)

    def fail_permanently(self, operation: str) -> None:
        self._permanent_failures.add(operation)

    def _run(self, operation: str, function: Callable[[], T]) -> tuple[T | None, ToolEvidence]:
        attempts = 0
        for attempt in range(self.retry_count + 1):
            attempts = attempt + 1
            try:
                if operation in self._permanent_failures:
                    raise ToolPermanentError(f"Mock {operation} is permanently unavailable")
                if operation in self._timeouts:
                    raise ToolTimeoutError(f"Mock {operation} timed out")
                if self._transient_failures.get(operation, 0) > 0:
                    self._transient_failures[operation] -= 1
                    raise ToolTransientError(f"Mock {operation} has a transient failure")

                with ThreadPoolExecutor(max_workers=1) as executor:
                    future = executor.submit(function)
                    try:
                        return future.result(timeout=self.timeout_seconds), ToolEvidence(
                            tool_name=operation,
                            status=ToolStatus.SUCCEEDED,
                            attempt_count=attempts,
                            summary=f"Mock {operation} succeeded",
                        )
                    except FuturesTimeoutError as exc:
                        raise ToolTimeoutError(f"Mock {operation} timed out") from exc
            except ToolPermanentError as exc:
                return None, ToolEvidence(
                    tool_name=operation,
                    status=ToolStatus.FAILED,
                    attempt_count=attempts,
                    summary=str(exc),
                )
            except (ToolTransientError, ToolTimeoutError):
                if attempt >= self.retry_count:
                    break
                self.sleeper(self.backoff_seconds * (2**attempt))

        return None, ToolEvidence(
            tool_name=operation,
            status=ToolStatus.FAILED,
            attempt_count=attempts,
            summary=f"Mock {operation} failed after bounded retries",
        )

    def get_order_status(self, request: OrderStatusInput) -> tuple[OrderStatusOutput | None, ToolEvidence]:
        def call() -> OrderStatusOutput:
            # Deterministic per order ID: 1 to 45 days, so some orders fall outside the 30-day window
            days = sum(ord(ch) for ch in request.order_id) % 45 + 1
            return OrderStatusOutput(
                order_id=request.order_id,
                status="delivered",
                delivered=True,
                delivered_on=date.today() - timedelta(days=days),
                days_since_delivery=days,
            )

        output, evidence = self._run("get_order_status", call)
        if evidence.status == ToolStatus.SUCCEEDED and output is not None:
            evidence.reference_id = request.order_id
            evidence.summary = (
                f"Order {request.order_id} was delivered {output.days_since_delivery} days ago"
            )
        return output, evidence
    def check_budget(self, request: BudgetCheckInput) -> tuple[BudgetCheckOutput | None, ToolEvidence]:
        def call() -> BudgetCheckOutput:
            remaining = max(0.0, 5_000.0 - request.amount)
            return BudgetCheckOutput(
                cost_center=request.cost_center,
                available=request.amount <= 5_000.0,
                remaining_budget=remaining,
            )

        output, evidence = self._run("check_budget", call)
        if evidence.status == ToolStatus.SUCCEEDED:
            evidence.reference_id = request.cost_center
            evidence.summary = f"Budget was checked for {request.cost_center}"
        return output, evidence

    def create_ticket(self, request: CreateTicketInput) -> tuple[CreateTicketOutput | None, ToolEvidence]:
        def call() -> CreateTicketOutput:
            existing = self._tickets.get(request.request_id)
            if existing is not None:
                return existing.model_copy(update={"status": "duplicate"})

            ticket = CreateTicketOutput(
                ticket_id=f"TKT-{request.request_id[-8:]}",
                status="open",
                request_id=request.request_id,
            )
            self._tickets[request.request_id] = ticket
            return ticket

        output, evidence = self._run("create_ticket", call)
        if evidence.status == ToolStatus.SUCCEEDED and output is not None:
            evidence.reference_id = output.ticket_id
            evidence.summary = f"Ticket {output.ticket_id} is {output.status}"
        return output, evidence
