"""Identifier extraction from ticket text, driven entirely by config regexes."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .config import IdentifierDef, StudioConfig


@dataclass
class ExtractedIdentifier:
    name: str
    value: str
    confidence: float
    start: int
    end: int

    def to_dict(self) -> dict:
        return {"name": self.name, "value": self.value, "confidence": self.confidence}


def extract_identifiers(text: str, config: StudioConfig) -> list[ExtractedIdentifier]:
    """Extract all configured identifiers, deduplicated, in text order."""
    found: list[ExtractedIdentifier] = []
    seen: set[tuple[str, str]] = set()
    for ident in config.identifiers:
        pattern = re.compile(ident.regex)
        for m in pattern.finditer(text):
            value = m.group(0)
            # Phone regex can swallow trailing spaces; normalise.
            value = value.strip()
            key = (ident.name, value)
            if key in seen:
                continue
            seen.add(key)
            # Longer, more specific matches score higher; floor at 0.85.
            conf = min(0.99, 0.85 + min(0.14, len(value) * 0.005))
            found.append(ExtractedIdentifier(ident.name, value, round(conf, 2), m.start(), m.end()))
    found.sort(key=lambda e: (e.start, e.name))
    return found


def identifiers_by_name(extracted: list[ExtractedIdentifier]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for e in extracted:
        out.setdefault(e.name, []).append(e.value)
    return out


def test_identifier(ident: IdentifierDef, sample: str) -> dict:
    """Live-test helper used by the Studio UI: does the regex match this string?"""
    m = re.search(ident.regex, sample)
    if not m:
        return {"matches": False, "value": None, "span": None}
    return {"matches": True, "value": m.group(0), "span": [m.start(), m.end()]}
