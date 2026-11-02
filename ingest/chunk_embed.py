"""HybridChunker (embedding model's tokenizer) + bge-small-en-v1.5 embeddings, linked to tree sections."""
from __future__ import annotations

from functools import lru_cache

import numpy as np
from docling_core.transforms.chunker.doc_chunk import DocMeta
from docling_core.types.doc import DoclingDocument

import config

QUERY_INSTRUCTION = "Represent this sentence for searching relevant passages: "  # bge v1.5 query prefix


@lru_cache(maxsize=1)
def _chunker():
    from docling.chunking import HybridChunker
    from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
    from transformers import AutoTokenizer

    tok = HuggingFaceTokenizer(tokenizer=AutoTokenizer.from_pretrained(config.EMBED_MODEL),
                               max_tokens=config.EMBED_MAX_TOKENS)
    return HybridChunker(tokenizer=tok, merge_peers=True)


@lru_cache(maxsize=1)
def embedder():
    import torch
    from sentence_transformers import SentenceTransformer

    device = "mps" if torch.backends.mps.is_available() else "cpu"
    return SentenceTransformer(config.EMBED_MODEL, device=device)


def chunk_document(doc: DoclingDocument, item_node: dict[str, str]) -> list[dict]:
    """Chunks with contextualized text, the tree node of their first item, and their pages."""
    chunker = _chunker()
    out = []
    for chunk in chunker.chunk(dl_doc=doc):
        items = chunk.meta.doc_items if isinstance(chunk.meta, DocMeta) else []
        node_id = next((item_node[it.self_ref] for it in items if it.self_ref in item_node), None)
        pages = sorted({p.page_no for it in items for p in (it.prov or [])})
        text = chunker.contextualize(chunk=chunk)
        if not text.strip():
            continue
        out.append({"node_id": node_id, "pages": pages, "text": text,
                    "refs": [it.self_ref for it in items]})
    return out


def embed_passages(texts: list[str]) -> np.ndarray:
    return embedder().encode(texts, normalize_embeddings=True,
                             show_progress_bar=False, convert_to_numpy=True)


def embed_query(text: str) -> np.ndarray:
    return embedder().encode([QUERY_INSTRUCTION + text], normalize_embeddings=True,
                             convert_to_numpy=True)[0]
