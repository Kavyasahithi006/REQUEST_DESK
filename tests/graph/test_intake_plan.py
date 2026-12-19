from app.domain.interpreter import interpret_request
from app.domain.models import RequestInput, RequestType, RiskLevel


def test_intake_produces_request_plan_and_low_risk_result() -> None:
    interpretation = interpret_request(RequestInput(
        user_id="user-123",
        text="Please refund order ORD-42 because the item arrived damaged.",
    ))

    assert interpretation.request_type == RequestType.REFUND
    assert interpretation.risk_level == RiskLevel.LOW
    assert interpretation.requires_approval is False
    assert len(interpretation.plan_steps) == 4
