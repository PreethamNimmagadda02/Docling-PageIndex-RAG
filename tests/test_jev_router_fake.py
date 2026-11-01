"""Jev router/gate against a fake client that mimics the spec's response shape."""
import asyncio
from types import SimpleNamespace as NS

from rag.routing.base import DocHit
from rag.routing.jev_router import JevGate, JevRouter


class FakeSDK:
    class Choice:
        def __init__(self, instructions, criteria):
            self.instructions, self.criteria = instructions, criteria

    class Noul:
        def __init__(self, instructions):
            self.instructions = instructions


class FakeClient:
    def __init__(self, kind="analysis", conf=0.9, multi=0.1, names=0.1, enough=0.8):
        self.kind, self.conf, self.multi, self.names, self.enough_p = kind, conf, multi, names, enough
        self.states = []

    async def system_one(self, state, questions):
        self.states.append((state, questions))
        if "enough" in questions:
            return NS(choices={}, nouls={"enough": NS(noul=self.enough_p)})
        return NS(choices={"kind": NS(choice=self.kind, confidence=self.conf)},
                  nouls={"names_section": NS(noul=self.names), "multi_doc": NS(noul=self.multi)})


LONG = [DocHit("AMD_2022_10K", "AMD 2022 10-K", "10-K", 121)]
SHORT = [DocHit("ULTABEAUTY_2023Q4_EARNINGS", "Ulta 2023 Earnings release", "Earnings release", 9)]


def route(client, hits, swap=False):
    return asyncio.run(JevRouter(client=client, sdk=FakeSDK, swap_option_order=swap).route("q", hits))


def test_analysis_on_long_doc_goes_deep():
    assert route(FakeClient("analysis"), LONG).path == "deep"


def test_analysis_on_short_single_doc_stays_fast():
    assert route(FakeClient("analysis"), SHORT).path == "fast"


def test_low_confidence_takes_fast_path():
    assert route(FakeClient("analysis", conf=0.3), LONG).path == "fast"


def test_names_section_on_long_doc_goes_deep():
    assert route(FakeClient("lookup", names=0.9), LONG).path == "deep"


def test_swap_option_order_reverses_criteria():
    c = FakeClient()
    route(c, LONG, swap=True)
    assert list(c.states[0][1]["kind"].criteria) == ["analysis", "lookup"]
    assert '"top_documents"' in c.states[0][0]


def test_gate_threshold():
    assert asyncio.run(JevGate(client=FakeClient(enough=0.8), sdk=FakeSDK).enough("q", ["p"])).enough
    assert not asyncio.run(JevGate(client=FakeClient(enough=0.4), sdk=FakeSDK).enough("q", ["p"])).enough
