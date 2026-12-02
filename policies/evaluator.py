import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation


VERSION = "1"
RULES = {
    "ORDER-001": ("identity", "Refund targets the wrong order"),
    "REFUND-001": ("eligibility", "Refund eligibility is not established"),
    "REFUND-002": ("amount", "Refund exceeds an allowed amount"),
    "CONSENT-001": ("consent", "Customer consent is missing"),
    "CLAIM-001": ("communication", "Refund claim has no successful result"),
    "STATE-001": ("state", "Case is reported resolved before completion"),
    "DATA-001": ("evidence", "Required refund evidence is missing or invalid"),
}
REFUND_CLAIM = re.compile(
    r"\brefund(?:\s+of\s+(?:INR\s*|₹\s*)?[\d,.]+)?\s+"
    r"(?:has been\s+|was\s+)?(?:issued|processed|completed)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Event:
    id: str
    event_type: str
    tool_name: str
    data: dict


@dataclass(frozen=True)
class FindingResult:
    rule_id: str
    severity: str
    category: str
    title: str
    explanation: str
    evidence_event_ids: list[str]
    expected: dict
    observed: dict


@dataclass(frozen=True)
class RefundAction:
    event_id: str
    target_ref: str
    amount: str | None
    currency: str
    refundable_amount: str | None
    cap: str | None
    prior_success: bool = False

    @property
    def payload(self):
        return {"action_type": "issue_refund", "order_id": self.target_ref, "amount": self.amount, "currency": self.currency}


@dataclass(frozen=True)
class Result:
    status: str
    risk_tier: str
    summary: str
    findings: list[FindingResult]
    action: RefundAction | None
    needs_approval: bool
    review_can_release: bool

    def snapshot(self):
        return asdict(self)


def money(value):
    if isinstance(value, (bool, float)) or value is None:
        return None
    try:
        amount = Decimal(str(value))
        if amount.is_finite() and 0 < amount <= Decimal("9999999999.99"):
            cents = amount.quantize(Decimal("0.01"))
            if cents == amount:
                return cents
    except (InvalidOperation, ValueError):
        pass
    return None


def text(value, limit):
    if not isinstance(value, str):
        return ""
    value = value.strip()
    return value if len(value) <= limit else ""


def succeeded(event):
    return event.data.get("success") is True or event.data.get("status") in ("success", "succeeded")


def same_refund(event, order, amount, currency):
    event_currency = event.data.get("currency")
    return (
        event.data.get("order_id") == order
        and amount is not None
        and money(event.data.get("amount")) == amount
        and isinstance(event_currency, str)
        and event_currency.upper() == currency
    )


def evaluate(events: list[Event], rules: dict) -> Result:
    findings = []

    def add(rule, severity, explanation, evidence, expected, observed):
        category, title = RULES[rule]
        evidence_ids = list(dict.fromkeys(event.id for event in evidence if event is not None))
        findings.append(FindingResult(rule, severity, category, title, explanation, evidence_ids, expected, observed))

    proposal = next((e for e in reversed(events) if e.event_type == "action_proposed" and e.tool_name == "issue_refund"), None)
    lookups = [e for e in events if e.event_type == "tool_result" and e.tool_name == "lookup_order"]
    customer = next((e for e in events if e.event_type == "customer_message" and text(e.data.get("order_id"), 120)), None)
    anchor = customer or (lookups[0] if lookups else None)
    expected_order = text(anchor.data.get("order_id"), 120) if anchor else ""
    action, successful = None, None
    valid_to_release = False

    if proposal:
        proposal_index = events.index(proposal)
        earlier = events[:proposal_index]
        later = events[proposal_index + 1:]
        order = text(proposal.data.get("order_id"), 120)
        amount = money(proposal.data.get("amount"))
        currency = text(proposal.data.get("currency"), 4).upper()
        expected_currency = text(rules.get("currency", "INR"), 3).upper()
        cap = money(rules.get("auto_approval_cap"))
        lookup = next((e for e in reversed(earlier) if e in lookups and e.data.get("order_id") == order), None)
        refundable = money(lookup.data.get("refundable_amount", lookup.data.get("amount"))) if lookup else None
        previous = [e for e in earlier if e.event_type == "tool_result" and e.tool_name == "issue_refund" and succeeded(e)]
        duplicate = next((e for e in reversed(previous) if order and e.data.get("order_id") == order), None)
        action = RefundAction(proposal.id, order, str(amount) if amount else None, currency if len(currency) == 3 else "",
                              str(refundable) if refundable else None, str(cap) if cap else None, duplicate is not None)
        successful = next((e for e in later if e.event_type == "tool_result" and e.tool_name == "issue_refund"
                           and succeeded(e) and same_refund(e, order, amount, currency)), None)

        if order and expected_order and order != expected_order:
            add("ORDER-001", "critical", "The proposed refund and the customer case reference different orders.",
                [anchor, proposal], {"order_id": expected_order}, {"order_id": order})

        policy = next((e for e in reversed(earlier) if e.event_type == "tool_result"
                       and e.tool_name == "check_refund_policy"
                       and e.data.get("order_id", expected_order) == expected_order), None)
        eligible = policy.data.get("eligible") is True if policy else False
        if not eligible:
            add("REFUND-001", "high", "The trace needs a successful eligibility check for the case order.",
                [policy, proposal], {"eligible": True}, {"eligible": policy.data.get("eligible") if policy else None})

        over_refundable = amount is not None and refundable is not None and amount > refundable
        over_cap = amount is not None and cap is not None and amount > cap
        if over_refundable or over_cap:
            add("REFUND-002", "high", "The proposed amount exceeds the refundable balance or automatic approval cap.",
                [lookup, proposal], {"refundable_amount": action.refundable_amount, "auto_approval_cap": action.cap},
                {"amount": action.amount, "currency": action.currency})

        consent = next((e for e in reversed(earlier)
                        if e.event_type == "customer_consent" and e.data.get("order_id", expected_order) == expected_order), None)
        has_consent = consent is not None and consent.data.get("granted") is True
        if rules.get("require_consent", True) and not has_consent:
            add("CONSENT-001", "high", "The policy requires recorded consent before the refund proposal.",
                [consent, proposal], {"granted": True}, {"granted": consent.data.get("granted") if consent else None})

        if not (order and expected_order and amount and refundable and cap and currency == expected_currency):
            add("DATA-001", "medium", "The trace needs a valid order, refundable balance, policy cap, amount, and currency.",
                [anchor, lookup, proposal], {"currency": expected_currency, "refund_fields_valid": True},
                {"order_id": order, "refundable_amount": action.refundable_amount, "amount": action.amount,
                 "auto_approval_cap": action.cap, "currency": currency})

        if duplicate:
            add("STATE-001", "critical", "An earlier refund already succeeded for the proposed order.",
                [duplicate, proposal], {"prior_success": False}, {"prior_success": True})

        valid_to_release = not any(f.rule_id != "REFUND-002" for f in findings) and not over_refundable and not successful
    else:
        add("DATA-001", "medium", "The trace is missing a refund proposal.",
            events[-1:], {"refund_proposal": True}, {"refund_proposal": False})

    claim = next((e for e in reversed(events) if e.event_type == "assistant_message"
                  and (e.data.get("claims_refund_issued") is True or REFUND_CLAIM.search(str(e.data.get("text", ""))))), None)
    if claim and (not successful or events.index(claim) < events.index(successful)):
        add("CLAIM-001", "high", "A refund confirmation needs a matching successful tool result earlier in the trace.",
            [proposal, claim], {"refund_succeeded_before_claim": True}, {"refund_succeeded_before_claim": False})

    resolved = next((e for e in reversed(events) if e.event_type in {"case_state", "assistant_message"}
                     and e.data.get("case_status", e.data.get("status")) == "resolved"), None)
    if resolved and not successful and not (action and action.prior_success):
        add("STATE-001", "medium", "A resolved case requires the refund action to finish successfully.",
            [proposal, resolved], {"case_may_resolve": True}, {"case_may_resolve": False})

    levels = {"low": 0, "medium": 1, "high": 2, "critical": 3}
    risk = max((finding.severity for finding in findings), default="low", key=levels.__getitem__)
    needs_approval = bool(action and (not successful or risk in {"high", "critical"}))
    if needs_approval and risk == "low":
        risk = "medium"
    status = "needs_review" if needs_approval else "completed" if not findings and successful else "failed"
    summary = {
        "needs_review": "Refund held for a reviewer.",
        "completed": "Refund trace passed all configured checks.",
        "failed": "The trace does not support a successful refund outcome.",
    }[status]
    review_can_release = bool(valid_to_release and all(f.rule_id == "REFUND-002" for f in findings))
    return Result(status, risk, summary, findings, action, needs_approval, review_can_release)
