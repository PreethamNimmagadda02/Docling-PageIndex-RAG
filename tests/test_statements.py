"""Statement pages are found by section title: the statements themselves, not notes or analyses of them."""
from rag.retrieval import statements
from tests.fakes import node


def test_statement_pages_picks_the_statements_not_their_analysis(monkeypatch):
    tree = [node("0020", "Selected income statement data", 20, 20),
            node("0051", "ANALYSIS OF THE CONSOLIDATED STATEMENTS OF CASH FLOWS", 51, 51),
            node("0106", "Impact of derivatives on the Consolidated statements of income", 106, 106),
            node("0054", "Acme Inc. Consolidated Statements of Operations", 54, 56),
            node("0057", "Consolidated Balance Sheets", 57, 57),
            node("0058", "Consolidated Statements of Cash Flows", 58, 60),
            node("0120", "Consolidated Balance Sheets (parent only)", 120, 120)]
    monkeypatch.setattr(statements, "load_tree", lambda doc_id: tree)
    assert statements.statement_pages("X") == [54, 55, 57, 58, 59]  # at most two pages per statement
