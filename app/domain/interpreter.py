import re

from app.domain.models import (
    RequestInput,
    RequestInterpretation,
    RequestType,
    RiskLevel,
)


_HIGH_RISK_TERMS = (
    "manual override",
    "bypass",
    "fraud",
    "chargeback",
    "legal action",
    "policy exception",
)
_ITEM_AMOUNT_PATTERN = re.compile(
    r"(?<![\w-])([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)\s+"
    r"(?=(?:laptops?|computers?|monitors?|servers?|phones?|tablets?|printers?|"
    r"equipment|hardware|licenses?|software|devices?|desktops?|workstations?)\b)",
    re.IGNORECASE,
)
_MEDIUM_RISK_TERMS = (
    "urgent",
    "expensive",
    "dispute",
    "exception",
    "escalate",
)


def _extract_max_amount(text: str) -> float | None:
    matches = re.findall(
        r"(?:[$]|usd\s*)\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)",
        text.lower(),
    )
    matches.extend(_ITEM_AMOUNT_PATTERN.findall(text))
    if not matches:
        return None
    return max(float(match.replace(",", "")) for match in matches)


def interpret_request(request: RequestInput) -> RequestInterpretation:
    normalized = request.text.lower()

    refund_markers = ("refund", "return", "reimburse", "money back", "credit back")
    purchase_markers = ("purchase", "buy", "buying", "expense", "procurement")
    is_refund = any(marker in normalized for marker in refund_markers)
    is_purchase = any(marker in normalized for marker in purchase_markers)

    if is_refund and not is_purchase:
        request_type = RequestType.REFUND
    elif is_purchase and not is_refund:
        request_type = RequestType.PURCHASE
    else:
        request_type = RequestType.AMBIGUOUS

    amount = _extract_max_amount(normalized)
    high_risk = (
        any(term in normalized for term in _HIGH_RISK_TERMS)
        or amount is not None
        and amount >= 1_000
    )
    medium_risk = (
        any(term in normalized for term in _MEDIUM_RISK_TERMS)
        or request_type == RequestType.AMBIGUOUS
    )

    if high_risk:
        risk_level = RiskLevel.HIGH
    elif medium_risk:
        risk_level = RiskLevel.MEDIUM
    else:
        risk_level = RiskLevel.LOW

    final_plan_step = (
        "Draft a grounded decision and escalate if required."
        if risk_level == RiskLevel.HIGH
        else "Draft a grounded decision from the policy and evidence."
    )
    plan_steps = (
        "Identify the request type and the exact business outcome.",
        "Retrieve the applicable refund or purchase policy passages.",
        "Check order, budget, and other available evidence.",
        final_plan_step,
    )

    return RequestInterpretation(
        request_type=request_type,
        risk_level=risk_level,
        requires_approval=risk_level == RiskLevel.HIGH,
        plan_steps=plan_steps,
    )
