"""LLM abstraction: OpenAI-compatible client + deterministic MockLLM.

Rule: the mock drafts ONLY from tool evidence + config. It never invents
message statuses, balances or template states. Tests, demo and evals use
the mock, so they never call a real API and never need a key.
"""
from __future__ import annotations

import json
import os
from typing import Any

import httpx


class MockLLM:
    """Deterministic drafter: grounded in evidence, or says it cannot answer."""

    def draft_reply(self, *, category: str, identifiers: dict[str, list[str]],
                    evidence: list[dict], ticket_text: str) -> str:
        pretty = category.replace("_", " ")
        lines = [f"Thanks for reporting this — I've checked your {pretty} case."]
        if evidence:
            lines.append("Here's what I found:")
            for ev in evidence:
                tool = ev.get("tool", "tool")
                data = {k: v for k, v in ev.get("data", {}).items() if not k.startswith("_")}
                summary = ", ".join(f"{k}: {v}" for k, v in data.items())
                lines.append(f"- {tool}: {summary}" if summary else f"- {tool}: checked.")
        else:
            lines.append("I couldn't verify the details from our systems yet.")
        if identifiers:
            flat = ", ".join(f"{k}={v[0]}" for k, v in identifiers.items() if v)
            lines.append(f"Reference: {flat}.")
        lines.append("If this doesn't match what you're seeing, reply and I'll escalate it.")
        return "\n".join(lines)

    def draft_handover(self, *, category: str, identifiers: dict[str, list[str]],
                       tools_tried: list[str], evidence: list[dict], reason: str) -> str:
        flat = ", ".join(f"{k}={v[0]}" for k, v in identifiers.items() if v) or "none found"
        ev = "; ".join(
            f"{e.get('tool')}: {e.get('data')}" for e in evidence) or "no evidence returned"
        return (
            f"Handover — category: {category}. Reason: {reason}. "
            f"Identifiers: {flat}. Tools tried: {', '.join(tools_tried) or 'none'}. "
            f"Evidence: {ev}."
        )


class OpenAICompatibleClient:
    """Thin OpenAI-compatible chat client over httpx. Used only when configured."""

    def __init__(self, base_url: str | None = None, api_key: str | None = None,
                 model: str = "gpt-4o-mini"):
        default = "https://api.openai.com/v1"
        self.base_url = (base_url or os.getenv("LLM_BASE_URL", default)).rstrip("/")
        self.api_key = api_key or os.getenv("LLM_API_KEY", "")
        self.model = model or os.getenv("LLM_MODEL", "gpt-4o-mini")

    def draft_reply(self, *, system_prompt: str, ticket_text: str, evidence: list[dict]) -> str:
        if not self.api_key:
            raise RuntimeError("LLM_API_KEY is not set; use MockLLM instead")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(
                    {"ticket": ticket_text, "evidence": evidence})},
            ],
            "temperature": 0.2,
        }
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(f"{self.base_url}/chat/completions",
                               headers={"Authorization": f"Bearer {self.api_key}"},
                               json=payload)
            resp.raise_for_status()
            return resp.json()["choices"][0]["message"]["content"]


def get_llm(use_mock: bool = True):
    return MockLLM() if use_mock else OpenAICompatibleClient()
