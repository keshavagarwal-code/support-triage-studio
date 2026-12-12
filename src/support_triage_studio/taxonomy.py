"""Deterministic ticket categorisation — no external API.

Each category is a document (description + examples). We score a ticket
by TF-IDF-weighted token overlap against each category document, plus a
small bonus for exact example-phrase overlap. Ranked output includes the
margin between the top two scores; a small margin means "uncertain".
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

from .config import StudioConfig

_TOKEN = re.compile(r"[a-z0-9][a-z0-9_-]*")
STOPWORDS = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "is", "are",
    "was", "we", "our", "my", "it", "this", "that", "with", "please", "hi",
    "hello", "not", "no", "from", "at", "by", "as", "be", "have", "has",
    "can", "could", "would", "should", "i", "you", "your", "us", "me",
}
UNCERTAIN_MARGIN = 0.08
MIN_SCORE = 0.05


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOPWORDS and len(t) > 1]


@dataclass
class CategoryScore:
    name: str
    score: float

    def to_dict(self) -> dict:
        return {"name": self.name, "score": round(self.score, 4)}


@dataclass
class Categorisation:
    ranked: list[CategoryScore]
    top: str
    top_score: float
    margin: float
    uncertain: bool

    def to_dict(self) -> dict:
        return {
            "ranked": [r.to_dict() for r in self.ranked],
            "top": self.top,
            "top_score": round(self.top_score, 4),
            "margin": round(self.margin, 4),
            "uncertain": self.uncertain,
        }


class TaxonomyClassifier:
    def __init__(self, config: StudioConfig):
        self.config = config
        self._docs: dict[str, list[str]] = {}
        self._idf: dict[str, float] = {}
        n_docs = len(config.categories)
        df: dict[str, int] = {}
        for cat in config.categories:
            tokens = tokenize(cat.description + " " + " ".join(cat.examples))
            self._docs[cat.name] = tokens
            for tok in set(tokens):
                df[tok] = df.get(tok, 0) + 1
        for tok, count in df.items():
            self._idf[tok] = math.log((n_docs + 1) / (count + 0.5)) + 1.0

    def _score(self, ticket_tokens: list[str], cat_name: str) -> float:
        doc = self._docs[cat_name]
        doc_set = set(doc)
        score = 0.0
        for tok in set(ticket_tokens):
            if tok in doc_set:
                # TF in ticket x IDF, normalised by doc length so long
                # example lists don't dominate.
                score += ticket_tokens.count(tok) * self._idf.get(tok, 1.0)
        norm = math.sqrt(len(doc)) or 1.0
        return score / norm

    def categorise(self, text: str) -> Categorisation:
        tokens = tokenize(text)
        scored = sorted(
            (CategoryScore(c.name, self._score(tokens, c.name)) for c in self.config.categories),
            key=lambda s: s.score,
            reverse=True,
        )
        top, second = scored[0], scored[1] if len(scored) > 1 else CategoryScore("", 0.0)
        margin = top.score - second.score
        # A single shared token (e.g. "wrong") must not look confident:
        # require at least two distinct matching tokens for certainty.
        matched = len(set(tokens) & set(self._docs[top.name]))
        uncertain = margin < UNCERTAIN_MARGIN or top.score < MIN_SCORE or matched < 2
        return Categorisation(scored, top.name, top.score, margin, uncertain)
