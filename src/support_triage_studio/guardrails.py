"""Guardrails: PII redaction, disallowed topics, reply length caps.

Redaction runs on anything logged or stored — never on the identifiers
the agent itself extracted (those are needed to call tools).
"""
from __future__ import annotations

import re

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_PHONE = re.compile(r"\+\d[\d\s-]{7,14}\d")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")


def redact_pii(text: str) -> str:
    """Replace emails, card-like numbers, SSNs and phone numbers."""
    text = _EMAIL.sub("[EMAIL]", text)
    text = _SSN.sub("[SSN]", text)
    text = _CARD.sub("[CARD]", text)

    def _mask_phone(m: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        return f"[PHONE ending {digits[-2:]}]" if len(digits) >= 4 else "[PHONE]"

    return _PHONE.sub(_mask_phone, text)


def contains_disallowed(text: str, topics: list[str]) -> list[str]:
    lowered = text.lower()
    return [t for t in topics if t.lower() in lowered]


def enforce_reply_length(reply: str, max_chars: int) -> str:
    if len(reply) <= max_chars:
        return reply
    cut = reply[:max_chars].rsplit(" ", 1)[0]
    return cut.rstrip() + "\n\n[Reply truncated to configured maximum length.]"
