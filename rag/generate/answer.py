"""Answer generation (spec prompt). Same model and prompt for every system; the domain rules come from the profile."""
from __future__ import annotations

import re

import config
from rag import llm
from rag.profiles import Profile

ANSWER_PROMPT = """Answer the question using only the evidence below.
- Start with a one-sentence direct answer: the figure, yes or no, or the named item. Then show the support.
- If the question asks for a metric (a ratio, margin, growth rate or share) and the evidence holds its inputs,
  compute it; do not say it is missing. If the question asks for a judgement, state the conclusion plainly.
- If the evidence states the figure the question asks for (a reported ratio, per-share value, growth rate, forecast
  or total), answer with that stated figure; compute it yourself only when it is not stated, and say that you did.
{rules}- For a yes/no or judgement question, give one clear verdict in the first sentence using the most common
  yardstick; mention a caveat only after the verdict.
- Cite every factual sentence with <cite doc="{{doc_name}}" page="{{page}}" block="{{block_id}}"/>.
- Quote figures as written, and show any calculation step by step.
- If the evidence does not answer the question, say what is missing instead of guessing.
- Passages inside <conflicting> contradict the question's premise; point out the conflict.

Question: {question}
Evidence:
{evidence_blocks}"""


async def generate(question: str, evidence_blocks: str, profile: Profile, on_text=None) -> llm.LLMResult:
    prompt = ANSWER_PROMPT.format(question=question, rules=profile.answer_rules,
                                  evidence_blocks=evidence_blocks or "(no evidence retrieved)")
    return await llm.acomplete([{"role": "user", "content": prompt}], model=config.ANSWER_MODEL, system=profile.answer_system,
                               max_tokens=8192, effort="high", tag="answer", on_text=on_text)


REWRITE_PROMPT = """Rewrite the last user question as a standalone question that can be understood without the
conversation (resolve pronouns and any names, periods or documents they refer to). Reply with the question only.

Conversation:
{history}

Last question: {question}"""


async def rewrite(question: str, history: list[dict] | None) -> str:
    if not history:
        return question
    turns = "\n".join(f'{h["role"]}: {re.sub(r"<cite[^>]*/>", "", h["content"])[:800]}' for h in history[-6:])
    r = await llm.acomplete([{"role": "user", "content": REWRITE_PROMPT.format(history=turns, question=question)}],
                            model=config.FAST_MODEL, max_tokens=200, thinking="disabled", tag="rewrite")
    return r.text.strip() or question
