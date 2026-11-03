import asyncio

import pytest

from ingest.summarize import section_texts
from rag import llm
from tests.fakes import _reply


def n(nid, title, s, e, ref, kids=()):
    return {"node_id": nid, "title": title, "start_index": s, "end_index": e, "docling_ref": ref, "nodes": list(kids)}


def test_section_text_runs_from_heading_to_next_section_heading():
    pages = {
        5: '<block id="#/texts/1">Additional Information</block>\n<block id="#/texts/2">Delaware 1969.</block>\n'
           '<block id="#/texts/3">Website Access</block>\n<block id="#/texts/4">Filings are online.</block>',
        6: '<block id="#/texts/5">Our Industry</block>\n<block id="#/texts/6">Semiconductors.</block>',
    }
    tree = [n("0012", "Additional Information", 5, 5, "#/texts/1"),
            n("0013", "Website Access", 5, 6, "#/texts/3"),
            n("0014", "Our Industry", 6, 6, "#/texts/5")]
    t = section_texts(tree, pages)
    assert "Delaware" in t["0012"] and "Filings" not in t["0012"]
    assert t["0013"].startswith("Website Access") and "Filings are online." in t["0013"]
    assert "Delaware" not in t["0013"] and "Semiconductors" not in t["0013"]
    assert "Semiconductors." in t["0014"]


def test_parent_text_spans_its_children():
    pages = {1: '<block id="#/texts/0">PART I</block>\n<block id="#/texts/1">Item 1</block>\n<block id="#/texts/2">a</block>',
             2: '<block id="#/texts/3">PART II</block>\n<block id="#/texts/4">b</block>'}
    tree = [n("p1", "PART I", 1, 2, "#/texts/0", [n("i1", "Item 1", 1, 1, "#/texts/1")]),
            n("p2", "PART II", 2, 2, "#/texts/3")]
    t = section_texts(tree, pages)
    assert "Item 1" in t["p1"] and "a" in t["p1"] and "PART II" not in t["p1"]



def test_heading_only_sections_get_no_llm_call():
    from ingest.summarize import has_body
    assert not has_body("Data Center Segment", "Data Center Segment")
    assert not has_body("Gaming Segment Gaming", "Gaming Segment")
    assert has_body("Data Center Market " + "Server CPUs and GPUs power cloud workloads. " * 5, "Data Center Market")


def test_non_summary_replies_are_dropped():
    from ingest.summarize import clean_summary
    assert clean_summary("I don't have the section text in this conversation.") == ""
    assert clean_summary("I can't summarize this section yet.") == ""
    assert clean_summary("Net revenue $23,601M; segment table for 2022 and 2021.") == "Net revenue $23,601M; segment table for 2022 and 2021."


@pytest.fixture
def described(isolated_llm, monkeypatch):
    """summarize_doc on a one-section document with a scripted model; returns (description, prompts)."""
    import ingest.summarize as S

    def run(doc_id, reply):
        tree = [n("0001", "Introduction", 1, 2, "#/texts/1")]
        pages = {1: '<block id="#/texts/1">Introduction</block>\n<block id="#/texts/2">' + "Some body text. " * 20 + "</block>", 2: ""}
        saved, prompts = {}, []
        monkeypatch.setattr(S, "load_tree", lambda d: tree)
        monkeypatch.setattr(S, "_page_markdown", lambda d: pages)
        monkeypatch.setattr(S, "update_tree", lambda d, t, desc: saved.update(desc=desc))

        def backend(req):
            prompt = req["messages"][0]["content"]
            prompts.append(prompt)
            return _reply("A short section summary." if prompt.startswith("Summarize this section") else reply)
        llm.set_backend(backend)
        asyncio.run(S.summarize_doc(doc_id, title="My doc"))
        return saved["desc"], prompts
    return run


def test_uploads_get_the_neutral_description_prompt_and_filings_keep_theirs(described):
    _, up_prompts = described("UPLOAD_ab12cd34ef56", "A maintenance report.")
    _, filing_prompts = described("AMD_2022_10K", "AMD annual report.")
    assert "Say what kind of document it is" in up_prompts[-1] and "form type" not in up_prompts[-1]
    assert "Name the company, form type, fiscal period" in filing_prompts[-1]


def test_description_is_stored_when_the_model_answers(described):
    desc, _ = described("UPLOAD_ab12cd34ef56", "A  maintenance\nreport for the Zanzibar turbine.")
    assert desc == "A maintenance report for the Zanzibar turbine."


def test_a_refusal_is_not_stored_as_the_description(described):
    desc, _ = described("UPLOAD_ab12cd34ef56", "I can't give you a description that meets your requirements from what's shown.")
    assert desc == "My doc (2 pages). Sections: Introduction."


# ---- failures must not discard the other summaries -------------------------------------------------------------

BODY = "Some body text about this section. " * 10


def doc_of(*titles):
    """A document whose sections each have a body; the model call is scripted per section title."""
    tree = [n(f"{i:04d}", t, 1, 1, f"#/texts/{i}") for i, t in enumerate(titles)]
    page = "\n".join(f'<block id="#/texts/{i}">{t}</block>\n<block id="#/texts/{100 + i}">{BODY}</block>' for i, t in enumerate(titles))
    return tree, {1: page}


@pytest.fixture
def summarising(isolated_llm, monkeypatch):
    import ingest.summarize as S
    monkeypatch.setattr(S, "RETRY_WAITS", (0, 0, 0))          # no real waiting in tests

    def run(titles, behave, doc_id="UPLOAD_ab12cd34ef56"):
        tree, pages = doc_of(*titles)
        saved = {}
        monkeypatch.setattr(S, "load_tree", lambda d: tree)
        monkeypatch.setattr(S, "_page_markdown", lambda d: pages)
        monkeypatch.setattr(S, "update_tree", lambda d, t, desc: saved.update(tree=t, desc=desc))
        calls = []

        def backend(req):
            prompt = req["messages"][0]["content"]
            calls.append(prompt)
            return behave(prompt, len(calls))
        llm.set_backend(backend)
        out = asyncio.run(S.summarize_doc(doc_id, title="Doc"))
        return out, saved, calls
    return run


def test_one_section_that_keeps_failing_does_not_discard_the_other_summaries(summarising):
    def behave(prompt, k):
        if "Section: Broken" in prompt:
            raise RuntimeError("429 rate limit")
        return _reply("A fine summary." if prompt.startswith("Summarize") else "A short description.")
    out, saved, calls = summarising(["Alpha", "Broken", "Gamma"], behave)
    by = {x["title"]: x for x in saved["tree"]}
    assert out["failed"] == 1 and out["nodes"] == 3
    assert by["Alpha"]["summary"] == by["Gamma"]["summary"] == "A fine summary."
    assert "summary_v" not in by["Broken"]                      # left open, so the next run retries only this one
    assert saved["desc"] == "A short description."
    assert sum("Section: Broken" in c for c in calls) == 4       # first try + 3 retries


def test_a_rate_limited_call_succeeds_on_retry(summarising):
    seen = {"n": 0}

    def behave(prompt, k):
        if prompt.startswith("Summarize"):
            seen["n"] += 1
            if seen["n"] <= 2:
                raise RuntimeError("429 rate limit")
        return _reply("Recovered summary." if prompt.startswith("Summarize") else "Desc.")
    out, saved, _ = summarising(["Only"], behave)
    assert out["failed"] == 0 and saved["tree"][0]["summary"] == "Recovered summary."


def test_a_failing_description_call_falls_back_instead_of_losing_the_summaries(summarising):
    def behave(prompt, k):
        if prompt.startswith("Describe"):
            raise RuntimeError("overloaded")
        return _reply("A fine summary.")
    out, saved, _ = summarising(["Alpha", "Beta"], behave)
    assert out["failed"] == 0 and saved["tree"][0]["summary"] == "A fine summary."
    assert saved["desc"].startswith("Doc (") and "Sections: Alpha; Beta" in saved["desc"]


def test_a_spent_budget_stops_the_run_and_is_not_retried(summarising, monkeypatch):
    import ingest.summarize as S
    attempts = []

    async def broke(*a, **k):
        attempts.append(1)
        raise llm.SpendCapExceeded("cap")
    monkeypatch.setattr(S.llm, "acomplete", broke)
    with pytest.raises(llm.SpendCapExceeded):
        summarising(["Alpha", "Beta"], lambda p, k: None)
    assert len(attempts) == 2                                   # one attempt per section, no retries


def test_a_rerun_uses_the_stored_title_for_uploads_and_the_derived_one_for_filings(monkeypatch):
    import ingest.summarize as S

    class Conn:   # stands in for the database: one row, the title chosen at upload time
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def execute(self, query, args):
            return self

        def fetchone(self):
            return ("My uploaded report",)
    monkeypatch.setattr(S, "connect", Conn)
    assert S._stored_title("UPLOAD_ab12cd34ef56") == "My uploaded report"
    assert S._stored_title("AMD_2022_10K") == "AMD 2022 10-K"        # filings never ask the database


def test_a_chatty_preamble_before_the_description_is_dropped():
    from ingest.summarize import clean_summary
    assert clean_summary("I'll describe the document from the outline; no retrieval is needed. **Description:** NASA handbook, 297 pages.") == "NASA handbook, 297 pages."
    assert clean_summary("Net revenue $23,601M; segment table.") == "Net revenue $23,601M; segment table."
