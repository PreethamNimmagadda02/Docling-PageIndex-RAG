"""Shared result types. Every system returns an AnswerResult; only retrieval differs."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Evidence:
    """One retrieved passage: a chunk (fast path) or a page/section read by the tree agent."""
    doc_id: str
    page: int                     # first page of the passage (1-based)
    text: str                     # block-tagged: <block id="#/texts/42">...</block>
    source: str                   # "chunk" | "tree"
    node_id: str | None = None
    pages: list[int] = field(default_factory=list)
    heading: str = ""             # heading path prefix
    note: str = ""                # tree agent: why it matters
    score: float = 0.0


@dataclass
class Citation:
    doc_id: str
    page: int
    block: str | None
    sentence: str
    in_context: bool              # cited page (and block) were in the retrieved context
    bbox: list[float] | None = None
    block_text: str | None = None


@dataclass
class AnswerResult:
    question: str
    answer: str                   # model output with <cite/> tags
    citations: list[Citation]
    retrieved_pages: list[tuple[str, int]]   # ordered by retrieval rank, deduped
    path: str                     # fast | deep | fast->deep
    system: str
    cost: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    latency: float = 0.0
    trace: dict = field(default_factory=dict)
    evidence: list[Evidence] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)
