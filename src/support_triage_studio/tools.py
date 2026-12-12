"""Tool registry: tools are defined in config, executed mock-first.

Each tool has a mock executor (returns the configured mock_response with
identifier substitution) and a real HTTP executor via httpx, used only
when mock is disabled for that call. No tool is ever called with
identifiers it did not declare.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field

import httpx

from .config import StudioConfig, ToolDef


@dataclass
class ToolResult:
    tool: str
    ok: bool
    data: dict = field(default_factory=dict)
    error: str | None = None
    source: str = "mock"  # "mock" | "http"

    def to_dict(self) -> dict:
        return {"tool": self.tool, "ok": self.ok, "data": self.data,
                "error": self.error, "source": self.source}


def _substitute(template: str, identifiers: dict[str, list[str]]) -> str:
    """Replace {identifier_name} placeholders with the first extracted value.

    Placeholders with no extracted value become "n/a" — a literal
    "{error_code}" must never leak into a customer-facing reply.
    """
    def repl(m: re.Match[str]) -> str:
        vals = identifiers.get(m.group(1))
        return vals[0] if vals else "n/a"
    return re.sub(r"\{(\w+)\}", repl, template)


def _deep_substitute(obj, identifiers: dict[str, list[str]]):
    if isinstance(obj, str):
        return _substitute(obj, identifiers)
    if isinstance(obj, dict):
        return {k: _deep_substitute(v, identifiers) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_deep_substitute(v, identifiers) for v in obj]
    return obj


class ToolRegistry:
    def __init__(self, config: StudioConfig):
        self.config = config
        self.tools: dict[str, ToolDef] = {t.name: t for t in config.tools if t.enabled}

    def list_tools(self) -> list[dict]:
        return [
            {"name": t.name, "description": t.description, "method": t.method,
             "categories": t.categories, "requires_identifiers": t.requires_identifiers,
             "enabled": t.enabled}
            for t in self.config.tools
        ]

    def select_tools(self, category: str, identifiers: dict[str, list[str]]) -> list[ToolDef]:
        """Tools for this category whose required identifiers are present."""
        present = {k for k, v in identifiers.items() if v}
        selected = []
        for tool in self.config.tools:
            if not tool.enabled or category not in tool.categories:
                continue
            # Requires ANY listed identifier (a tool can be driven by
            # a message id *or* an error code); empty list = always eligible.
            if tool.requires_identifiers and not set(tool.requires_identifiers) & present:
                continue
            selected.append(tool)
        return selected

    def execute_mock(self, tool: ToolDef, identifiers: dict[str, list[str]]) -> ToolResult:
        data = _deep_substitute(copy.deepcopy(tool.mock_response), identifiers)
        data.setdefault("_tool", tool.name)
        return ToolResult(tool=tool.name, ok=True, data=data, source="mock")

    def execute_http(self, tool: ToolDef, identifiers: dict[str, list[str]],
                     timeout: float = 5.0, api_key: str | None = None,
                     bearer_token: str | None = None) -> ToolResult:
        url = _substitute(tool.url_template, identifiers)
        headers: dict[str, str] = {}
        if tool.auth_type == "bearer" and bearer_token:
            headers["Authorization"] = f"Bearer {bearer_token}"
        elif tool.auth_type == "api_key" and api_key:
            headers["X-Api-Key"] = api_key
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.request(tool.method, url, headers=headers)
                resp.raise_for_status()
                data = resp.json() if resp.headers.get("content-type", "").startswith(
                    "application/json") else {"text": resp.text[:2000]}
            return ToolResult(tool=tool.name, ok=True, data=data, source="http")
        except Exception as e:  # network / HTTP / JSON errors -> typed failure, never a crash
            return ToolResult(tool=tool.name, ok=False, data={}, error=str(e)[:300], source="http")

    def execute(self, tool: ToolDef, identifiers: dict[str, list[str]],
                use_mock: bool = True, **http_kwargs) -> ToolResult:
        if use_mock:
            return self.execute_mock(tool, identifiers)
        return self.execute_http(tool, identifiers, **http_kwargs)
