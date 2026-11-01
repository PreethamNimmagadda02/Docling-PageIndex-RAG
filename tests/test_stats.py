from eval.stats import page_hit, paired_bootstrap


def test_paired_bootstrap_identical_is_zero():
    d, (lo, hi) = paired_bootstrap([1, 0, 1, 1], [1, 0, 1, 1])
    assert d == 0 and lo == 0 and hi == 0


def test_paired_bootstrap_interval_contains_diff():
    a = [1] * 30 + [0] * 20
    b = [1] * 25 + [0] * 25
    d, (lo, hi) = paired_bootstrap(a, b)
    assert abs(d - 0.1) < 1e-9 and lo <= d <= hi


def test_page_hit_requires_gold_doc_and_top5():
    row = {"doc_id": "X", "gold_pages": [10], "retrieved_pages": [["Y", 10], ["X", 3], ["X", 4], ["X", 5], ["X", 6], ["X", 10]]}
    assert not page_hit(row)          # X/10 is 6th
    row["retrieved_pages"].insert(0, ["X", 10])
    assert page_hit(row)
