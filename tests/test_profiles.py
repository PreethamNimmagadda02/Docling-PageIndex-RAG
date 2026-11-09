"""Domain profiles: the shared filings keep their evaluated wording, every other PDF gets the general one."""
import asyncio
import hashlib

import pytest

from ingest.corpus import CORPUS_IDS
from rag import pipeline
from rag.generate import answer
from rag.profiles import FILINGS, GENERAL, profile_for
from rag.retrieval import doc_select
from rag.tree.agent import TreeResult
from rag.types import Evidence

UPLOAD = "Annual_report"   # an uploaded document: its id is made from its title

# sha256 of the text sent to Claude for the filings, as evaluated in v1 to v3 (answer prompt: v4, all 150 FinanceBench). If one of these fails, the filing prompts
# changed: the frozen results and the cached replies no longer apply, so change them only on purpose (and re-evaluate).
FROZEN = {
    "answer_system": "49f6d1f5ab3d0129a243ce54428063f3460fe151f25d2fe7d20df09a39af79e1",
    "answer_prompt": "2a32adccecb074d697651c7aebb39e235cd433417e823d0a7e5818fed3982792",   # v4, 2026-11-09: stated figures first; filings: literal scope, fiscal-year labels, reported TBVPS
    "doc_prompt": "f5cf9fdde3ec0975e353f804e9403ca5b0ed5bb49a50c03eeb8d1595b869b6ba",
    "select_prompt": "32deb9825c386ed2c71b857142440ca051515826903a67d4b74eee8772e47781",
}


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_the_filing_prompts_are_unchanged_word_for_word():
    assert sha(FILINGS.answer_system) == FROZEN["answer_system"]
    assert sha(answer.ANSWER_PROMPT.format(question="Q?", rules=FILINGS.answer_rules, evidence_blocks="EVIDENCE")) == FROZEN["answer_prompt"]
    assert sha(FILINGS.doc_prompt) == FROZEN["doc_prompt"]
    assert sha(doc_select.SELECT_PROMPT.format(catalog="C", question="Q?")) == FROZEN["select_prompt"]


@pytest.mark.parametrize("ids,profile", [
    (None, FILINGS), ([], FILINGS),                                      # nothing pinned: the filings are searched
    (["AMD_2022_10K"], FILINGS), (["AMD_2022_10K", "NIKE_2023_10K"], FILINGS), (list(CORPUS_IDS), FILINGS),
    ([UPLOAD], GENERAL), ([UPLOAD, "Meeting_notes"], GENERAL),
    (["AMD_2022_10K", UPLOAD], GENERAL), ([UPLOAD, "AMD_2022_10K"], GENERAL),   # one uploaded document makes it general
    (["AMD_2022_10K_2"], GENERAL), (["amd_2022_10k"], GENERAL),          # an upload named like a filing is not that filing
], ids=["none", "empty", "one-filing", "two-filings", "all-filings", "upload", "two-uploads", "filing-then-upload",
        "upload-then-filing", "numbered-copy", "other-case"])
def test_only_documents_outside_the_corpus_switch_to_the_general_profile(ids, profile):
    assert profile_for(ids) is profile


def test_the_general_prompt_carries_no_filing_rules():
    prompt = answer.ANSWER_PROMPT.format(question="Q?", rules=GENERAL.answer_rules, evidence_blocks="EVIDENCE")
    for word in ("filing", "quick ratio", "liquidat", "tangible book", "company", "financial firms"):
        assert word not in (prompt + GENERAL.answer_system + GENERAL.doc_prompt).lower()
    assert "<cite doc=" in prompt and "{rules}" not in prompt and "Q?" in prompt and "EVIDENCE" in prompt


def test_the_answer_call_uses_the_profile_it_is_given(monkeypatch):
    sent = []

    async def fake(messages, **kw):
        sent.append((messages[0]["content"], kw["system"]))
        return type("R", (), {"text": "x", "stop_reason": "end_turn"})()

    monkeypatch.setattr(answer.llm, "acomplete", fake)
    asyncio.run(answer.generate("Q?", "EVIDENCE", GENERAL))
    asyncio.run(answer.generate("Q?", "EVIDENCE", FILINGS))
    assert "quick ratio" not in sent[0][0] and sent[0][1] == GENERAL.answer_system
    assert "quick ratio" in sent[1][0] and sent[1][1] == FILINGS.answer_system


def test_statements_are_added_for_filings_only(monkeypatch):
    async def tree(doc_id, *a, **kw):
        return TreeResult(doc_id, [Evidence(doc_id=doc_id, page=1, text="t", source="tree")], [1], 1)

    monkeypatch.setattr(pipeline, "tree_search", tree)
    monkeypatch.setattr(pipeline, "statement_evidence",
                        lambda docs: [Evidence(doc_id=docs[0], page=9, text="s", source="statements")])
    for doc, profile, expected in (("AMD_2022_10K", FILINGS, ["tree", "statements"]), (UPLOAD, GENERAL, ["tree"])):
        ev = asyncio.run(pipeline.deep_path("q", [], None, [doc], {}, profile))
        assert [e.source for e in ev] == expected
