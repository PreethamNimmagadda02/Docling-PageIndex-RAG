"""Jev (TypeSafe) router and evidence gate, following the spec sketch. Optional: `uv sync --extra jev`,
TYPESAFE_API_KEY in .env, ROUTER_BACKEND=jev. Field names follow the spec and are unverified
against the live SDK; tests run against a fake client with the same response shape."""
from __future__ import annotations

import json
import os

import config
from rag.routing.base import DocHit, GateDecision, RouteDecision, decide

KIND_CRITERIA = {
    "lookup": "One fact, figure or definition that a single passage can answer",
    "analysis": "Comparing, combining or reasoning across sections or documents",
}


def _sdk():
    try:
        import typesafe_sdk  # noqa: F401
    except ImportError as e:
        raise RuntimeError("ROUTER_BACKEND/GATE_BACKEND=jev needs the TypeSafe SDK: run `uv sync --extra jev` "
                           "and set TYPESAFE_API_KEY in .env") from e
    if not os.environ.get("TYPESAFE_API_KEY"):
        raise RuntimeError("ROUTER_BACKEND/GATE_BACKEND=jev needs TYPESAFE_API_KEY in .env")
    return typesafe_sdk


def router_questions(sdk, swap_option_order: bool = False) -> dict:
    criteria = dict(reversed(list(KIND_CRITERIA.items()))) if swap_option_order else KIND_CRITERIA
    return {
        "kind": sdk.Choice(instructions="What does answering this question require?", criteria=criteria),
        "names_section": sdk.Noul(instructions="Does the question point to a specific section, clause, note or table?"),
        "multi_doc": sdk.Noul(instructions="Does answering need information from more than one document?"),
    }


class JevRouter:
    name = "jev"

    def __init__(self, client=None, sdk=None, swap_option_order: bool = False):
        self.sdk = sdk or _sdk()
        self.client = client or self.sdk.AsyncTypeSafeClient()
        self.questions = router_questions(self.sdk, swap_option_order)

    async def route(self, question: str, doc_hits: list[DocHit]) -> RouteDecision:
        state = json.dumps({"question": question,
                            "top_documents": [{"title": d.title, "type": d.doc_type} for d in doc_hits[:5]]})
        r = await self.client.system_one(state, self.questions)
        kind = r.choices["kind"]
        ns, md = r.nouls["names_section"].noul, r.nouls["multi_doc"].noul
        return RouteDecision(path=decide(kind.choice, kind.confidence, md, ns, doc_hits), kind=kind.choice,
                             confidence=kind.confidence, signals={"names_section": ns, "multi_doc": md})


class JevGate:
    name = "jev"

    def __init__(self, client=None, sdk=None):
        self.sdk = sdk or _sdk()
        self.client = client or self.sdk.AsyncTypeSafeClient()
        self.questions = {"enough": self.sdk.Noul(instructions="Do these passages contain enough to answer the question?")}

    async def enough(self, question: str, passages: list[str]) -> GateDecision:
        state = json.dumps({"question": question, "passages": passages[:8]})
        r = await self.client.system_one(state, self.questions)
        p = r.nouls["enough"].noul
        return GateDecision(enough=p >= config.GATE_THRESHOLD, score=p)


def jev_available() -> bool:
    try:
        _sdk()
        return True
    except RuntimeError:
        return False
