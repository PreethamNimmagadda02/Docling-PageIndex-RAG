"""Central settings: paths, models, thresholds, budgets. Values come from .env when set."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env", override=False)


def _env(name: str, default: str) -> str:
    return os.environ.get(name) or default


# Local paths. PDFs, parsed JSON, page images and upload status files are NOT here: they live in object storage
# (rag/storage.py), keyed pdfs/ parsed/ pages/ uploads/. Only the Haiku reply cache and small inputs stay on disk.
DATA = ROOT / "data"
CACHE_DIR = Path(_env("CACHE_DIR", str(DATA / "cache")))   # file backend of the reply cache only
LOG_DIR = ROOT / "logs"

# Object storage: s3 = MinIO (docker compose) or AWS S3; local = a folder, for tests or running without MinIO
STORAGE = _env("STORAGE", "s3")
S3_ENDPOINT = _env("S3_ENDPOINT", "http://127.0.0.1:9100")   # empty = AWS S3
S3_BUCKET = _env("S3_BUCKET", "docling-pageindex-rag")
S3_ACCESS_KEY = _env("S3_ACCESS_KEY", "rag")
S3_SECRET_KEY = _env("S3_SECRET_KEY", "ragminio123")
LOCAL_STORE_DIR = Path(_env("LOCAL_STORE_DIR", str(DATA / "store")))

# Claude reply cache (rag/reply_cache.py): redis (docker compose) | file (CACHE_DIR/llm, for tests or without Redis)
CACHE_BACKEND = _env("CACHE_BACKEND", "redis")
REDIS_URL = _env("REDIS_URL", "redis://127.0.0.1:6380/0")

DB_URL = _env("DB_URL", "postgresql://rag:ragpass@127.0.0.1:5433/rag")

# Models
FAST_MODEL = _env("FAST_MODEL", "claude-haiku-5-5")      # rewrite, router, gate, summaries, tree agent
ANSWER_MODEL = _env("ANSWER_MODEL", "claude-haiku-5-5")  # same answer model in every system
JUDGE_MODEL = _env("JUDGE_MODEL", "claude-sonnet-5-5")
# USD per million tokens (input, output); Haiku 5.5 price is for prompts <= 100K tokens
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}
SPEND_CAP_USD = float(_env("SPEND_CAP_USD", "10"))

# Embeddings / reranker
EMBED_MODEL = "BAAI/bge-small-en-v1.5"
EMBED_MAX_TOKENS = 512
RERANK_MODEL = "BAAI/bge-reranker-base"
RERANK = _env("RERANK", "1") == "1"

# Retrieval
DOC_SELECT = _env("DOC_SELECT", "1") == "1"   # pick the filing(s) a question names before searching
DOC_SELECT_MIN_CONFIDENCE = 0.5
CORPUS = _env("RAG_CORPUS", "all")            # core (20 filings) | fresh (core + held-out) | all loaded
HYBRID_K = 50          # per-arm candidates
HYBRID_TOP = 60        # fused results (reranked down to RERANK_TOP); tune-half sweep: 20 -> 60
RERANK_TOP = 12        # tune-half sweep: recall@5 55% -> 64%, gold page in context 62% -> 68%
SHORTLIST_DOCS = 3
RRF_K = 60

# Tree search
AGENT_TOOL_BUDGET = 8
MAX_PAGES_PER_CALL = 3
OUTLINE_MAX_NODES = 80
OUTLINE_SUMMARY_WORDS = 25
LEAF_SPLIT_PAGES = 10
LEAF_SPLIT_TOKENS = 20_000

# Routing / gate (placeholders, tuned on the tune half only)
ROUTER_MIN_CONFIDENCE = 0.5
LONG_DOC_PAGES = 40
GATE_THRESHOLD = 0.8   # tuned on the tune half: wrong fast answers scored 0.6-0.7


# User uploads: ids start with UPLOAD_PREFIX and never join the shared corpus (search/catalog with no document
# scope skip them); they are searched only when named in doc_filter.
UPLOAD_PREFIX = "UPLOAD_"
UPLOAD_LIKE = UPLOAD_PREFIX.replace("_", r"\_") + "%"   # SQL LIKE pattern matching upload ids (_ is a wildcard)
UPLOAD_MAX_MB = int(_env("UPLOAD_MAX_MB", "50"))
UPLOAD_MAX_PAGES = int(_env("UPLOAD_MAX_PAGES", "300"))
UPLOAD_MAX_PENDING = 3          # queued + running jobs; the next upload is refused with 429
UPLOAD_MIN_CHARS_PER_PAGE = 40  # below this the PDF has no text layer (scan) and OCR is off

# Generation
CONTEXT_TOKEN_BUDGET = 12_000
STATEMENTS = _env("STATEMENTS", "1") == "1"   # deep path adds the filing's primary financial statements
STATEMENT_DOCS = 2                            # ... for at most this many shortlisted filings
STATEMENTS_BUDGET = 12_000                    # extra context tokens when statements are added
