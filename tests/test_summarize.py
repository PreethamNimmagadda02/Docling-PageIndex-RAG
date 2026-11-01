from ingest.summarize import NODE_PROMPT, section_texts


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


def test_prompt_asks_for_content_first():
    assert "Start with the content" in NODE_PROMPT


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
