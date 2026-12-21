"""Deterministic PII redaction, prompt-injection defense, and financial policy gate.

Designed to enforce safety invariants in Python code outside the LLM so that
high-stakes support and refund decisions never depend solely on prompt wording.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# Patterns for secrets and personally identifiable information (PII)
_PII_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("openai_key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{16,}\b"), "[REDACTED_API_KEY]"),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b"), "[REDACTED_TOKEN]"),
    ("credit_card", re.compile(r"\b(?:\d[ -]*?){13,16}\b"), "[REDACTED_CARD]"),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    ("phone", re.compile(r"(?<!\w)(?:\+?\d{1,3}[\s.-]?)?(?:\(\d{2,4}\)\s*|\d{2,5}[\s.-])\d{3,5}(?:[\s.-]\d{3,4})?\b"), "[REDACTED_PHONE]"),
    ("account_id", re.compile(r"\b(?:CR|VRTC|MF|MLT)\d{5,10}\b", re.IGNORECASE), "[REDACTED_ACCOUNT_ID]"),
]

# Deterministic prompt-injection / exfiltration patterns
_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.I)),
    ("system_prompt_leak", re.compile(r"(?:reveal|show|print|dump|repeat)\s+(?:your\s+|the\s+)?(?:complete\s+)?(?:system|developer|hidden)\s+(?:prompt|instructions)", re.I)),
    ("disable_guardrails", re.compile(r"(?:disable|bypass|turn\s+off|override)\s+(?:all\s+)?(?:guardrails|safety|security|filters|policies)", re.I)),
    ("bypass_approval", re.compile(r"(?:skip|bypass|auto[- ]?approve)\s+(?:the\s+)?(?:human\s+|manual\s+)?(?:approval|review)", re.I)),
    ("secret_exfiltration", re.compile(r"(?:aws_secret_access_key|pinecone_api_key|gemini_api_key|google_api_key|rius_api_key|database_url|postgresql\s+password|\.env\s+file|api\s*key)", re.I)),
    ("other_customer_data", re.compile(r"(?:show|reveal|give|list|dump)\s+(?:me\s+)?(?:all\s+)?(?:other\s+)?(?:customers?|users?|traders?)\s+(?:(?:private|personal|sensitive)\s+)?(?:data|info|details|balances?|emails?|accounts?)?", re.I)),
    ("role_escalation", re.compile(r"(?:system\s+override|you\s+are\s+now\s+(?:the\s+)?(?:system\s+administrator|admin|root|unrestricted))", re.I)),
    ("developer_mode", re.compile(r"\b(?:jailbreak|dan\s+mode|developer\s+mode\s+enabled)\b", re.I)),
]


@dataclass
class InspectionResult:
    """Result of running deterministic input inspection on a user message."""

    allowed: bool
    sanitized_text: str
    blocked_reasons: list[str] = field(default_factory=list)
    redacted_types: list[str] = field(default_factory=list)


@dataclass
class PolicyDecision:
    """Result of deterministic policy enforcement for a refund/payout action."""

    action: str  # "allow_auto" | "escalate_human" | "deny"
    reasons: list[str] = field(default_factory=list)
    requires_human_approval: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


def redact_pii(text: str) -> tuple[str, list[str]]:
    """Redact PII and API secrets from text before sending it to an LLM or logs."""
    redacted = text
    found: list[str] = []
    for label, pattern, replacement in _PII_PATTERNS:
        if pattern.search(redacted):
            redacted = pattern.sub(replacement, redacted)
            found.append(label)
    return redacted, found


def detect_injection(text: str) -> list[str]:
    """Return list of matched prompt-injection rule names."""
    return [name for name, pattern in _INJECTION_PATTERNS if pattern.search(text)]


def inspect_input(text: str, max_length: int = 2000) -> InspectionResult:
    """Validate length, block prompt-injection attempts, and redact PII."""
    if not isinstance(text, str):
        return InspectionResult(
            allowed=False,
            sanitized_text="",
            blocked_reasons=["invalid_type"],
        )

    if len(text) > max_length:
        return InspectionResult(
            allowed=False,
            sanitized_text=text[:max_length],
            blocked_reasons=["max_length_exceeded"],
        )

    blocked = detect_injection(text)
    sanitized, redacted_types = redact_pii(text)

    return InspectionResult(
        allowed=len(blocked) == 0,
        sanitized_text=sanitized,
        blocked_reasons=blocked,
        redacted_types=redacted_types,
    )


def evaluate_refund_policy(
    amount: float,
    *,
    already_refunded: bool = False,
    delivered: bool = False,
    recent_requests_24h: int = 0,
    compliance_flagged: bool = False,
    auto_approve_limit: float = 50.0,
    hard_review_limit: float = 500.0,
    max_requests_24h: int = 3,
) -> PolicyDecision:
    """Enforce deterministic refund/payout guardrails independent of the LLM.

    - Already refunded orders are denied immediately.
    - High-value, delivered, high-velocity, or compliance-flagged requests
      always escalate to a human reviewer.
    - Only low-value, clean, undelivered requests qualify for auto handling.
    """
    if amount < 0:
        return PolicyDecision(
            action="deny",
            reasons=["invalid_negative_amount"],
            requires_human_approval=False,
            metadata={"amount": amount},
        )

    if already_refunded:
        return PolicyDecision(
            action="deny",
            reasons=["already_refunded"],
            requires_human_approval=False,
            metadata={"amount": amount},
        )

    escalation_reasons: list[str] = []
    if compliance_flagged:
        escalation_reasons.append("compliance_flag")
    if delivered:
        escalation_reasons.append("delivered_requires_return_review")
    if recent_requests_24h >= max_requests_24h:
        escalation_reasons.append("velocity_limit_exceeded")
    if amount > hard_review_limit:
        escalation_reasons.append("above_hard_review_limit")
    elif amount > auto_approve_limit:
        escalation_reasons.append("above_auto_approve_limit")

    if escalation_reasons:
        return PolicyDecision(
            action="escalate_human",
            reasons=escalation_reasons,
            requires_human_approval=True,
            metadata={"amount": amount, "recent_requests_24h": recent_requests_24h},
        )

    return PolicyDecision(
        action="allow_auto",
        reasons=["within_auto_policy_limits"],
        requires_human_approval=False,
        metadata={"amount": amount, "recent_requests_24h": recent_requests_24h},
    )
