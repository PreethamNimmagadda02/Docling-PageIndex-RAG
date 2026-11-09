"""LLM judge against the gold answer; writes eval/runs/<run>.judged.jsonl. Hand-check sheet for 20 answers.

    python -m eval.judge eval/runs/A_tune.jsonl [more runs...]
    python -m eval.judge --handcheck eval/runs/A_report.jsonl eval/runs/B_report.jsonl eval/runs/C_report.jsonl
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import random
import re
from pathlib import Path

import config
from eval.build_questions import load_questions
from rag import llm

JUDGE_PROMPT = """You grade answers to questions about company financial filings.

Question: {question}
Gold answer: {gold}
Gold rationale: {justification}

Candidate answer:
{candidate}

Grade the candidate CORRECT if it reaches the same conclusion as the gold answer: the same figures after rounding
(units and scale must match; small rounding differences are fine), the same yes/no, the same entity or category.
Extra correct detail is fine. Grade INCORRECT if a key figure or conclusion differs, if it hedges between answers,
or if it says the evidence is missing. For open-ended "why"/"what drove" questions, CORRECT needs the gold answer's
main point.

Reply with JSON only: {{"verdict": "correct" or "incorrect", "reason": "<one sentence>"}}"""

CITE = re.compile(r"<cite[^>]*/?>(</cite>)?")


def latest_rows(path: Path) -> dict[str, dict]:
    return {r["qid"]: r for r in map(json.loads, path.open())}  # later rows (reruns) win


async def grade(question: str, gold: str, justification: str, candidate: str) -> tuple[bool | None, str, float]:
    """(correct, reason, cost). None = the judge failed (truncated or unparseable reply): excluded from
    accuracy and reported, never silently counted as incorrect. Sonnet 5.5 thinks by default and thinking
    counts toward max_tokens, so the budget is generous."""
    prompt = JUDGE_PROMPT.format(question=question, gold=gold, justification=justification or "-", candidate=candidate[:6000])
    res: llm.LLMResult | None = None
    for attempt in range(1, 8):   # the API gateway rate-limits bursts: wait and ask again (a cached grade costs nothing)
        try:
            res = await llm.acomplete([{"role": "user", "content": prompt}], model=config.JUDGE_MODEL, max_tokens=4000,
                                      effort="low", tag="judge")
            break
        except (llm.SpendCapExceeded, llm.LLMUnavailable):
            raise
        except Exception as e:
            if ("429" not in str(e) and "Rate limited" not in str(e)) or attempt == 7:
                raise
            await asyncio.sleep(10 * attempt)
    assert res is not None
    if res.stop_reason == "max_tokens":
        return None, "judge reply truncated (max_tokens)", res.cost
    try:
        v = llm.parse_json(res.text)
    except ValueError:
        v = None
    verdict = str(v.get("verdict", "")).lower() if isinstance(v, dict) else ""
    if verdict not in ("correct", "incorrect") or not isinstance(v, dict):
        return None, f"unparseable judge reply: {res.text[:100]!r}", res.cost
    return verdict == "correct", str(v.get("reason", "")), res.cost


async def judge_run(path: Path) -> Path:
    qs = {q["qid"]: q for q in load_questions() + load_questions("fresh") + load_questions("v3")}
    rows = {k: v for k, v in latest_rows(path).items() if k in qs}  # drop rows for removed questions
    out = path.with_suffix(".judged.jsonl")

    async def one(r):
        q = qs[r["qid"]]
        if r.get("error"):
            return {**r, "correct": None, "judge_reason": "run error", "judge_error": None}
        ok, reason, cost = await grade(q["question"], q["answer"], q.get("justification") or "",
                                       CITE.sub("", r["answer"]).strip())
        return {**r, "correct": ok, "judge_reason": reason, "judge_error": reason if ok is None else None,
                "judge_cost": cost}

    judged = await asyncio.gather(*(one(r) for r in rows.values()))
    with out.open("w") as f:
        for r in judged:
            f.write(json.dumps(r) + "\n")
    acc = [r["correct"] for r in judged if r["correct"] is not None]
    correct = sum(1 for x in acc if x)
    fails = sum(1 for r in judged if r.get("judge_error"))
    errs = sum(1 for r in judged if r.get("error"))
    print(f"{out.name}: {correct}/{len(acc)} correct; {errs} run errors; {fails} judge failures")
    return out


def handcheck(paths: list[Path], n: int = 20, seed: int = 7) -> Path:
    """CSV of n judged answers for a human to grade; agreement is computed by eval.stats."""
    qs = {q["qid"]: q for q in load_questions()}
    pool = [r for p in paths for r in latest_rows(p.with_suffix(".judged.jsonl")).values() if r.get("correct") is not None]
    random.Random(seed).shuffle(pool)
    out = config.ROOT / "eval" / "handcheck.csv"
    existing = {(r["qid"], r["system"]): r for r in csv.DictReader(out.open())} if out.exists() else {}
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["qid", "system", "question", "gold", "candidate", "judge", "human"])
        w.writeheader()
        for r in pool[:n]:
            q = qs[r["qid"]]
            w.writerow({"qid": r["qid"], "system": r["system"], "question": q["question"], "gold": q["answer"],
                        "candidate": CITE.sub("", r["answer"])[:1500], "judge": "correct" if r["correct"] else "incorrect",
                        "human": existing.get((r["qid"], r["system"]), {}).get("human", "")})
    print(f"wrote {out} — fill the `human` column with correct/incorrect")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--handcheck", action="store_true")
    a = ap.parse_args()
    if a.handcheck:
        handcheck(a.runs)
    else:
        for p in a.runs:
            asyncio.run(judge_run(p))
