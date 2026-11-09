"""Neighbouring pages: the page before and after each evidence page, in rank order, admitted only into leftover budget."""
from rag.generate import assemble as asm
from rag.types import Evidence


def fake_pages(need):
    return {(d, p): {f"#/texts/{p}": f"text of page {p}"} for d, p in need if 1 <= p <= 10}


def test_neighbours_in_rank_order_without_duplicates(monkeypatch):
    monkeypatch.setattr(asm, "page_blocks", fake_pages)
    ev = [Evidence("D", 5, "x", "tree"), Evidence("D", 1, "y", "chunk"), Evidence("D", 6, "z", "chunk")]
    got = [(e.doc_id, e.page, e.source) for e in asm.neighbour_evidence(ev)]
    assert got == [("D", 4, "neighbour"), ("D", 2, "neighbour"), ("D", 7, "neighbour")]   # 6 is evidence; page 0 does not exist


def test_neighbours_only_fill_leftover_budget(monkeypatch):
    monkeypatch.setattr(asm, "page_blocks", fake_pages)
    ranked = [Evidence("D", 5, '<block id="a">' + "w" * 400 + "</block>", "tree")]   # about 140 tokens
    full = ranked + asm.neighbour_evidence(ranked)
    _, tight = asm.assemble(full, budget_tokens=150)
    _, roomy = asm.assemble(full, budget_tokens=1000)
    assert tight["pages"] == {("D", 5)}
    assert roomy["pages"] == {("D", 4), ("D", 5), ("D", 6)}
