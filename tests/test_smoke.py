"""Smoke set: the 10 tune-half questions through system C with the real model.
Run after every prompt/threshold change. Skipped when ANTHROPIC_API_KEY is not set.

    uv run pytest tests/test_smoke.py -m llm -s
"""
import asyncio
import os

import pytest

import config  # noqa: F401  (loads .env so the skip check sees the key)
from eval.build_questions import load_questions

pytestmark = pytest.mark.llm


@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="needs ANTHROPIC_API_KEY")
def test_smoke_set_gives_cited_answers():
    from rag.pipeline import answer

    qs = load_questions(smoke=True)
    assert len(qs) == 10 and all(q["split"] == "tune" for q in qs)

    async def run_all():
        return await asyncio.gather(*(answer(q["question"], system="C") for q in qs))

    results = asyncio.run(run_all())
    cited = [r for r in results if r.citations and all(c.in_context for c in r.citations)]
    for q, r in zip(qs, results):
        print(f'{q["qid"]} [{q["label"]}] {r.path} ${r.cost:.4f} cites={len(r.citations)} :: {r.answer[:120]!r}')
    assert len(cited) >= 8, "at least 8 of 10 smoke answers should carry only in-context citations"
