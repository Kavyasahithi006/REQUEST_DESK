import pytest
from pydantic import ValidationError

from app.domain.interpreter import interpret_request
from app.domain.models import RequestInput, RequestType, RiskLevel


def test_refund_request_is_classified_and_planned() -> None:
    interpretation = interpret_request(RequestInput(
        user_id="user-123",
        text="Please refund order ORD-42 because the item arrived damaged.",
    ))

    assert interpretation.request_type == RequestType.REFUND
    assert interpretation.risk_level == RiskLevel.LOW
    assert interpretation.requires_approval is False
    assert len(interpretation.plan_steps) == 4


def test_high_value_purchase_always_requires_approval() -> None:
    interpretation = interpret_request(RequestInput(
        user_id="buyer-1",
        text="I need to purchase a $1,200 laptop for the engineering team.",
    ))

    assert interpretation.request_type == RequestType.PURCHASE
    assert interpretation.risk_level == RiskLevel.HIGH
    assert interpretation.requires_approval is True


@pytest.mark.parametrize("amount_text", ["10,000 laptop", "10000 laptop", "$10,000 laptop"])
def test_large_amount_before_item_is_high_risk(amount_text: str) -> None:
    interpretation = interpret_request(RequestInput(
        user_id="buyer-risk-test",
        text=f"Please refund for my {amount_text}.",
    ))

    assert interpretation.risk_level == RiskLevel.HIGH
    assert interpretation.requires_approval is True


def test_large_order_id_is_not_treated_as_amount() -> None:
    interpretation = interpret_request(RequestInput(
        user_id="buyer-risk-test",
        text="Please refund order ORD-10000 because it arrived damaged.",
    ))

    assert interpretation.risk_level == RiskLevel.LOW
    assert interpretation.requires_approval is False


def test_policy_override_is_high_risk() -> None:
    interpretation = interpret_request(RequestInput(
        user_id="buyer-2",
        text="Please approve this purchase with a policy exception and manual override.",
    ))

    assert interpretation.risk_level == RiskLevel.HIGH
    assert interpretation.requires_approval is True


def test_ambiguous_request_requires_medium_risk() -> None:
    interpretation = interpret_request(RequestInput(
        user_id="requester-1",
        text="Can you help decide what to do with this order?",
    ))

    assert interpretation.request_type == RequestType.AMBIGUOUS
    assert interpretation.risk_level == RiskLevel.MEDIUM


@pytest.mark.parametrize("text", ["short", "   ", "a" * 4_001])
def test_invalid_request_text_is_rejected(text: str) -> None:
    with pytest.raises(ValidationError):
        RequestInput(user_id="user-1", text=text)


def test_extra_request_fields_are_rejected() -> None:
    with pytest.raises(ValidationError):
        RequestInput.model_validate({
            "user_id": "user-1",
            "text": "Please process this refund request.",
            "secret": "not allowed",
        })
