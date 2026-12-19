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
_ORDER_ID = re.compile(
    r"\bORD[-_]?\d[A-Z0-9-]*\b"
    r"|\border\s*(?:id|number|no\.?|#)?\s*[:#]?\s*([A-Z0-9-]*\d[A-Z0-9-]*)\b",
    re.IGNORECASE,
)
_VERB_AMOUNT_PATTERN = re.compile(
    r"\b(?:refund|reimburse|purchase|buy)\s+(?:of\s+)?([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)\b",
    re.IGNORECASE,
)


def extract_order_id(text: str) -> str | None:
    match = _ORDER_ID.search(text)
    if match is None:
        return None
    return match.group(1) or match.group(0)

def _extract_max_amount(text: str) -> float | None:
    matches = re.findall(
        r"(?:[$]|usd\s*)\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]{1,2})?)",
        text.lower(),
    )
    matches.extend(_ITEM_AMOUNT_PATTERN.findall(text))
    matches.extend(_VERB_AMOUNT_PATTERN.findall(text))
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
    order_id = extract_order_id(request.text)
    focus = " · ".join(
        part for part in (
            f"order {order_id}" if order_id else None,
            f"${amount:,.2f}" if amount is not None else None,
        ) if part
    )
    focus_suffix = f" ({focus})" if focus else ""
    if request_type == RequestType.REFUND:
        evidence_step = "Check the order delivery date and status."
    elif request_type == RequestType.PURCHASE:
        evidence_step = "Check budget availability for the cost center."
    else:
        evidence_step = "Check order, budget, and other available evidence."
    plan_steps = (
        f"Identify the request type and the exact business outcome{focus_suffix}.",
        "Retrieve the applicable refund or purchase policy passages.",
        evidence_step,
        final_plan_step,
    )

    return RequestInterpretation(
        request_type=request_type,
        risk_level=risk_level,
        requires_approval=risk_level == RiskLevel.HIGH,
        plan_steps=plan_steps,
    )
