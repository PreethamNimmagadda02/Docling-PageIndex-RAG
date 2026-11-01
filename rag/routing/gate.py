"""Evidence gate: one Haiku yes/no question before any token streams."""
from __future__ import annotations

import config
from rag import llm
from rag.routing.base import GateDecision

GATE_PROMPT = """Do these passages contain enough to answer the question? Reply with JSON only:
{{"enough": true or false, "confidence": 0 to 1}}

Question: {question}

Passages:
{passages}"""


class HaikuGate:
    name = "haiku"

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
        return GateDecision(enough=score >= config.GATE_THRESHOLD, score=score, cost=r.cost)
