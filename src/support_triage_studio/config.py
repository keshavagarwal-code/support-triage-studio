"""Pydantic config models for Support Triage Studio.

Everything customer-specific lives here, in data — never in code.
A new team onboards by editing a YAML/JSON config, not by changing code.
"""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

EscalationRule = Literal["auto_answer", "handover", "handover_if_no_evidence"]
Severity = Literal["low", "medium", "high", "critical"]
AuthType = Literal["none", "bearer", "api_key"]


class Category(BaseModel):
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    examples: list[str] = Field(min_length=2)
    severity: Severity = "medium"
    escalation_rule: EscalationRule = "handover_if_no_evidence"

    @field_validator("examples")
    @classmethod
    def examples_non_empty(cls, v: list[str]) -> list[str]:
        if any(not e.strip() for e in v):
            raise ValueError("category examples must be non-empty strings")
        return v


class IdentifierDef(BaseModel):
    name: str = Field(min_length=1)
    regex: str = Field(min_length=1)
    description: str = ""
    test_string: str = ""

    @field_validator("regex")
    @classmethod
    def regex_compiles(cls, v: str) -> str:
        try:
            re.compile(v)
        except re.error as e:
            raise ValueError(f"invalid regex {v!r}: {e}") from e
        return v

    @model_validator(mode="after")
    def test_string_matches(self) -> "IdentifierDef":
        if self.test_string and not re.search(self.regex, self.test_string):
            raise ValueError(
                f"test_string {self.test_string!r} does not match regex for {self.name!r}"
            )
        return self


class ToolDef(BaseModel):
    name: str = Field(min_length=1)
    description: str = ""
    method: Literal["GET", "POST"] = "GET"
    url_template: str = ""
    auth_type: AuthType = "none"
    input_mapping: dict[str, str] = Field(default_factory=dict)
    categories: list[str] = Field(default_factory=list)
    requires_identifiers: list[str] = Field(default_factory=list)
    mock_response: dict = Field(default_factory=dict)
    enabled: bool = True


class GuardrailSettings(BaseModel):
    max_reply_chars: int = Field(default=1200, gt=0)
    disallowed_topics: list[str] = Field(default_factory=list)
    redact_pii_in_logs: bool = True


class PromptSettings(BaseModel):
    system_prompt: str = "You are a support triage agent. Answer only from tool evidence."
    answer_template: str = ""
    handover_template: str = ""


class StudioConfig(BaseModel):
    version: int = Field(default=1, ge=1)
    name: str = "Northbeam Messaging"
    description: str = ""
    categories: list[Category] = Field(min_length=1)
    identifiers: list[IdentifierDef] = Field(min_length=1)
    tools: list[ToolDef] = Field(default_factory=list)
    guardrails: GuardrailSettings = Field(default_factory=GuardrailSettings)
    prompts: PromptSettings = Field(default_factory=PromptSettings)

    @model_validator(mode="after")
    def check_consistency(self) -> "StudioConfig":
        def dupes(names: list[str], kind: str) -> None:
            seen, dups = set(), set()
            for n in names:
                if n in seen:
                    dups.add(n)
                seen.add(n)
            if dups:
                raise ValueError(f"duplicate {kind} names: {sorted(dups)}")

        dupes([c.name for c in self.categories], "category")
        dupes([i.name for i in self.identifiers], "identifier")
        dupes([t.name for t in self.tools], "tool")
        known_ids = {i.name for i in self.identifiers}
        known_cats = {c.name for c in self.categories}
        for t in self.tools:
            unknown = set(t.input_mapping.values()) - known_ids
            if unknown:
                raise ValueError(f"tool {t.name!r} maps unknown identifiers: {sorted(unknown)}")
            unknown_req = set(t.requires_identifiers) - known_ids
            if unknown_req:
                raise ValueError(
                    f"tool {t.name!r} requires unknown identifiers: {sorted(unknown_req)}"
                )
            unknown_cats = set(t.categories) - known_cats
            if unknown_cats:
                raise ValueError(
                    f"tool {t.name!r} lists unknown categories: {sorted(unknown_cats)}")
        return self
