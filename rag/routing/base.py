"""Router and evidence-gate interfaces. Backend chosen by config (ROUTER_BACKEND / GATE_BACKEND)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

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
    cost: float = 0.0


@dataclass
class GateDecision:
    enough: bool
    score: float
    cost: float = 0.0


class Router(Protocol):
    name: str
    async def route(self, question: str, doc_hits: list[DocHit]) -> RouteDecision: ...


class EvidenceGate(Protocol):
    name: str
    async def enough(self, question: str, passages: list[str]) -> GateDecision: ...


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


def make_router(backend: str | None = None) -> Router:
    backend = backend or config.ROUTER_BACKEND
    if backend == "haiku":
        from rag.routing.haiku_router import HaikuRouter
        return HaikuRouter()
    if backend == "jev":
        from rag.routing.jev_router import JevRouter
        return JevRouter()
    raise ValueError(f"unknown ROUTER_BACKEND {backend!r} (haiku|jev)")


def make_gate(backend: str | None = None) -> EvidenceGate:
    backend = backend or config.GATE_BACKEND
    if backend == "haiku":
        from rag.routing.gate import HaikuGate
        return HaikuGate()
    if backend == "jev":
        from rag.routing.jev_router import JevGate
        return JevGate()
    raise ValueError(f"unknown GATE_BACKEND {backend!r} (haiku|jev)")
