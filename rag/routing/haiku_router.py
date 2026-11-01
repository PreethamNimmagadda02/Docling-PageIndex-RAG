"""Haiku router (spec prompt, extended with the two yes/no signals Jev's router asks) and evidence gate."""
from __future__ import annotations

import config
from rag import llm
from rag.routing.base import DocHit, GateDecision, RouteDecision, decide

ROUTER_PROMPT = """Classify the question. Reply with JSON only: {{"kind": "lookup" or "analysis", "confidence": 0 to 1, "names_section": 0 to 1, "multi_doc": 0 to 1}}.
lookup: one fact, figure, name or definition that a single passage states directly.
analysis: comparing, ranking (which is highest, lowest, best or worst), combining or calculating across figures,
judging a trend or a quality (e.g. "is X capital intensive?", "did X improve?"), or reasoning across sections or documents.
names_section: probability the question points to a specific section, clause, note or table.
multi_doc: probability that answering needs information from more than one document.

Question: {question}"""

GATE_PROMPT = """Do these passages contain enough to answer the question? Reply with JSON only:
{{"enough": true or false, "confidence": 0 to 1}}

Question: {question}

Passages:
{passages}"""


class HaikuRouter:
    async def route(self, question: str, doc_hits: list[DocHit]) -> RouteDecision:
        r = await llm.acomplete([{"role": "user", "content": ROUTER_PROMPT.format(question=question)}],
                                model=config.FAST_MODEL, max_tokens=100, thinking="disabled", tag="router")
        try:
            j = llm.parse_json(r.text)
            kind = "analysis" if str(j.get("kind", "")).lower().startswith("anal") else "lookup"
            conf = float(j.get("confidence", 0.0))
            ns, md = float(j.get("names_section", 0.0)), float(j.get("multi_doc", 0.0))
        except (ValueError, TypeError, AttributeError):
            kind, conf, ns, md = "lookup", 0.0, 0.0, 0.0
        return RouteDecision(path=decide(kind, conf, md, ns, doc_hits), kind=kind, confidence=conf,
                             signals={"names_section": ns, "multi_doc": md})


class HaikuGate:
    """One Haiku yes/no question before any token streams."""

    async def enough(self, question: str, passages: list[str]) -> GateDecision:
        body = "\n\n".join(f"[{i + 1}] {p[:3000]}" for i, p in enumerate(passages[:8]))
        r = await llm.acomplete([{"role": "user", "content": GATE_PROMPT.format(question=question, passages=body)}],
                                model=config.FAST_MODEL, max_tokens=60, thinking="disabled", tag="gate")
        try:
            j = llm.parse_json(r.text)
            yes, conf = bool(j.get("enough")), float(j.get("confidence", 0.5))
        except (ValueError, TypeError, AttributeError):
            yes, conf = False, 0.5
        score = conf if yes else 1.0 - conf   # probability the evidence is enough
        return GateDecision(enough=score >= config.GATE_THRESHOLD, score=score)
