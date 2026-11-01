"""Haiku fallback router (spec prompt, extended with the two yes/no signals Jev's router asks)."""
from __future__ import annotations

import config
from rag import llm
from rag.routing.base import DocHit, RouteDecision, decide

ROUTER_PROMPT = """Classify the question. Reply with JSON only: {{"kind": "lookup" or "analysis", "confidence": 0 to 1, "names_section": 0 to 1, "multi_doc": 0 to 1}}.
lookup: one fact, figure, name or definition that a single passage states directly.
analysis: comparing, ranking (which is highest, lowest, best or worst), combining or calculating across figures,
judging a trend or a quality (e.g. "is X capital intensive?", "did X improve?"), or reasoning across sections or documents.
names_section: probability the question points to a specific section, clause, note or table.
multi_doc: probability that answering needs information from more than one document.

Question: {question}"""


class HaikuRouter:
    name = "haiku"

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
                             signals={"names_section": ns, "multi_doc": md}, cost=r.cost)
