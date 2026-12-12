"""Triage orchestrator: extract -> categorise -> tools -> decide -> draft.

Decision rules (in order):
1. Disallowed topic in the ticket -> handover.
2. Category escalation_rule == "handover" (e.g. billing, abuse) -> handover.
3. Low categorisation confidence (uncertain / tiny margin) -> handover.
4. escalation_rule == "handover_if_no_evidence" and no tool returned evidence -> handover.
5. Otherwise -> grounded answer, drafted only from tool evidence.
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import StudioConfig
from .guardrails import contains_disallowed, enforce_reply_length, redact_pii
from .identifiers import extract_identifiers, identifiers_by_name
from .llm import MockLLM
from .logging_setup import log_triage, new_trace_id, setup_logging
from .taxonomy import TaxonomyClassifier
from .tools import ToolRegistry
from .tracing import record_trace

logger = setup_logging()


@dataclass
class TriageResult:
    trace_id: str
    category: str
    category_scores: list[dict]
    margin: float
    uncertain: bool
    identifiers: dict[str, list[str]]
    tools_tried: list[str]
    evidence: list[dict]
    outcome: str  # "answer" | "handover"
    reply: str
    handover_reason: str | None = None
    redacted_ticket: str = ""

    def to_dict(self) -> dict:
        return {
            "trace_id": self.trace_id, "category": self.category,
            "category_scores": self.category_scores, "margin": round(self.margin, 4),
            "uncertain": self.uncertain, "identifiers": self.identifiers,
            "tools_tried": self.tools_tried, "evidence": self.evidence,
            "outcome": self.outcome, "reply": self.reply,
            "handover_reason": self.handover_reason,
        }


class TriageAgent:
    def __init__(self, config: StudioConfig, use_mock: bool = True):
        self.config = config
        self.classifier = TaxonomyClassifier(config)
        self.tools = ToolRegistry(config)
        self.llm = MockLLM() if use_mock else None
        self.use_mock = use_mock

    def triage(self, ticket_text: str, use_mock: bool | None = None) -> TriageResult:
        use_mock = self.use_mock if use_mock is None else use_mock
        trace_id = new_trace_id()
        redacted = (redact_pii(ticket_text)
                    if self.config.guardrails.redact_pii_in_logs else ticket_text)
        extracted = extract_identifiers(ticket_text, self.config)
        ident_map = identifiers_by_name(extracted)
        cat = self.classifier.categorise(ticket_text)
        category = next(c for c in self.config.categories if c.name == cat.top)

        selected = self.tools.select_tools(cat.top, ident_map)
        evidence, tools_tried = [], []
        for tool in selected:
            result = self.tools.execute(tool, ident_map, use_mock=use_mock)
            tools_tried.append(tool.name)
            if result.ok:
                evidence.append(result.to_dict())

        reason: str | None = None
        disallowed = contains_disallowed(ticket_text, self.config.guardrails.disallowed_topics)
        if disallowed:
            reason = f"disallowed topic mentioned: {', '.join(disallowed)}"
        elif category.escalation_rule == "handover":
            reason = f"category {category.name!r} always hands over (severity {category.severity})"
        elif cat.uncertain:
            reason = (f"low categorisation confidence (margin {cat.margin:.3f}, "
                      f"top score {cat.top_score:.3f})")
        elif category.escalation_rule == "handover_if_no_evidence" and not evidence:
            reason = "no tool evidence available to ground an answer"

        llm = self.llm if use_mock else self.llm
        if reason:
            outcome, reply = "handover", (llm.draft_handover(
                category=cat.top, identifiers=ident_map, tools_tried=tools_tried,
                evidence=evidence, reason=reason) if llm else reason)
        else:
            outcome = "answer"
            reply = llm.draft_reply(category=cat.top, identifiers=ident_map,
                                    evidence=evidence, ticket_text=ticket_text) if llm else ""
        reply = enforce_reply_length(reply, self.config.guardrails.max_reply_chars)
        result = TriageResult(trace_id, cat.top, [s.to_dict() for s in cat.ranked],
                              cat.margin, cat.uncertain, ident_map, tools_tried,
                              evidence, outcome, reply, reason, redacted)
        log_triage(logger, trace_id, category=cat.top, outcome=outcome,
                   identifiers=list(ident_map), tools=tools_tried,
                   ticket_redacted=redacted[:200])
        record_trace({"trace_id": trace_id, "category": cat.top, "outcome": outcome,
                      "identifiers": ident_map, "tools": tools_tried,
                      "handover_reason": reason})
        return result
