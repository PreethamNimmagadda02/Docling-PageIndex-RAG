"""Statement pages are found by section title: the statements themselves, not notes or analyses of them."""
from rag.retrieval import statements


def _node(title, s, e):
    return {"node_id": f"{s:04d}", "title": title, "start_index": s, "end_index": e, "nodes": []}


def test_statement_pages_picks_the_statements_not_their_analysis(monkeypatch):
    tree = [_node("Selected income statement data", 20, 20),
            _node("ANALYSIS OF THE CONSOLIDATED STATEMENTS OF CASH FLOWS", 51, 51),
            _node("Impact of derivatives on the Consolidated statements of income", 106, 106),
            _node("Acme Inc. Consolidated Statements of Operations", 54, 56),
            _node("Consolidated Balance Sheets", 57, 57),
            _node("Consolidated Statements of Cash Flows", 58, 60),
            _node("Consolidated Balance Sheets (parent only)", 120, 120)]
    monkeypatch.setattr(statements, "load_tree", lambda doc_id: tree)
    assert statements.statement_pages("X") == [54, 55, 57, 58, 59]  # at most two pages per statement
