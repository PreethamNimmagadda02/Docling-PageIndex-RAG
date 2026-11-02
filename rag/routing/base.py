"""Router and evidence-gate result types, and the shared routing rule."""
from __future__ import annotations

from dataclasses import dataclass, field

import config


@dataclass
class DocHit:
    doc_id: str
    title: str
    doc_type: str
    pages: int


@dataclass
class RouteDecision:
    path: str                 # "fast" | "deep"
    kind: str                 # "lookup" | "analysis"
    confidence: float
    signals: dict = field(default_factory=dict)


@dataclass
class GateDecision:
    enough: bool
    score: float


def decide(kind: str, confidence: float, multi_doc: float, names_section: float,
           doc_hits: list[DocHit]) -> str:
    """Shared routing rule (spec sketch); numbers such as page counts stay in code."""
    long_docs = any(d.pages > config.LONG_DOC_PAGES for d in doc_hits[:3])
    if confidence < config.ROUTER_MIN_CONFIDENCE:
        return "fast"  # unsure: take the cheap path; the evidence gate escalates if needed
    if kind == "analysis" and (long_docs or multi_doc > 0.6):
        return "deep"
    if names_section > 0.7 and long_docs:
        return "deep"
    return "fast"
