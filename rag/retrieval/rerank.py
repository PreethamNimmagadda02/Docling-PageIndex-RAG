"""Optional cross-encoder rerank (bge-reranker-base), HYBRID_TOP -> RERANK_TOP."""
from __future__ import annotations

from dataclasses import replace
from functools import lru_cache

import config


@lru_cache(maxsize=1)
def _model():
    import torch
    from sentence_transformers import CrossEncoder

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    return CrossEncoder(config.RERANK_MODEL, device=device, max_length=512)


def rerank(question: str, hits: list, top: int = config.RERANK_TOP) -> list:
    if not hits:
        return []
    scores = _model().predict([(question, h.text) for h in hits], batch_size=16, show_progress_bar=False)
    order = sorted(range(len(hits)), key=lambda i: -float(scores[i]))
    # copies: the caller's hits keep their RRF scores (the deep path's shortlist sums those)
    return [replace(hits[i], score=float(scores[i])) for i in order[:top]]
