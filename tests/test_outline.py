from rag.tree.outline import heading_path, outline_for_prompt


def node(nid, title, s, e, kids=()):
    return {"node_id": nid, "title": title, "start_index": s, "end_index": e, "nodes": list(kids), "summary": ""}


def big_tree():
    part1 = node("p1", "PART I", 1, 20, [node(f"a{i}", f"Item A{i}", 1 + i, 2 + i) for i in range(10)])
    items = [node(f"b{i}", f"Item B{i}", 20 + i, 21 + i, [node(f"b{i}n{j}", f"Note {j}", 20 + i, 21 + i) for j in range(10)])
             for i in range(12)]
    part2 = node("p2", "PART II", 20, 120, items)
    return [node("front", "Front matter", 1, 1), part1, part2]


def wide_tree():
    """Like a real 10-K: one PART has many direct children, so no whole level fits the budget."""
    t = big_tree()
    t[1]["nodes"] = [node(f"a{i}", f"Item A{i}", 1, 2) for i in range(60)]
    return t


def test_outline_respects_line_budget_and_expands_biggest_first():
    out = outline_for_prompt(wide_tree(), max_nodes=40)
    lines = out.splitlines()
    assert len(lines) <= 40
    assert any("+60 subsections" in l for l in lines)  # PART I stays collapsed (does not fit)
    # PART II (largest) is expanded so its Items are visible, collapsed Items show markers
    assert any("Item B0" in l for l in lines)
    assert any("+10 subsections" in l for l in lines)


def test_small_tree_shown_whole():
    t = [node("x", "Only", 1, 3, [node("y", "Child", 1, 2)])]
    assert outline_for_prompt(t, max_nodes=80).splitlines() == ["[x] Only (pp. 1-3)", "  [y] Child (pp. 1-2)"]


def test_heading_path_by_node_and_page():
    t = big_tree()
    assert heading_path(t, node_id="b3n2") == "PART II › Item B3 › Note 2"
    assert heading_path(t, page=25).startswith("PART II › Item B4")
