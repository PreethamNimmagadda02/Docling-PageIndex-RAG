"""Group chunk hits by document and keep the top N documents (with the sections they hit)."""
from __future__ import annotations

from collections import defaultdict

import config


def shortlist(hits: list, n: int = config.SHORTLIST_DOCS) -> list[tuple[str, list[str]]]:
    """[(doc_id, hint_node_ids)] ordered by summed fused score."""
    score: dict[str, float] = defaultdict(float)
    hints: dict[str, list[str]] = defaultdict(list)
    for h in hits:
        score[h.doc_id] += h.score
        if h.node_id and h.node_id not in hints[h.doc_id]:
            hints[h.doc_id].append(h.node_id)
    ranked = sorted(score, key=lambda d: -score[d])[:n]
    return [(d, hints[d][:8]) for d in ranked]
