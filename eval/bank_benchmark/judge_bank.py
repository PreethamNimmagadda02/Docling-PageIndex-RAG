"""Grade each answer against the gold answer with Sonnet 5.5; writes <system>.judged.jsonl (resumable).

    PYTHONPATH=$PWD uv run python judge_bank.py QUESTIONS.jsonl OUT_DIR SYSTEM
"""
import asyncio
import json
import re
import sys
from pathlib import Path

import config
from rag import llm

PROMPT = """You grade answers to questions about a document.

Question: {question}
Gold answer: {gold}
Evidence in the document: {evidence}

Candidate answer:
{candidate}

Grade the candidate CORRECT if it reaches the same conclusion as the gold answer: the same figures after rounding (units
and scale must match; small rounding differences are fine), the same yes/no, the same entity or category, and for an
explanation the gold answer's main point. Extra correct detail is fine. Grade INCORRECT if a key figure or conclusion
differs, if it hedges between answers, or if it says the evidence is missing or the document does not say.

Reply with JSON only: {{"verdict": "correct" or "incorrect", "reason": "<one sentence>"}}"""
CITE = re.compile(r"<cite[^>]*/?>(</cite>)?")


async def main():
    qpath, d, system = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    qs = {r["qid"]: r for l in qpath.open() for r in json.loads(l)["rows"]}
    runs = [json.loads(l) for l in (d / f"{system}.jsonl").open()]
    runs = list({r["qid"]: r for r in runs}.values())
    out = d / f"{system}.judged.jsonl"
    done = {json.loads(l)["qid"] for l in out.open() if '"judge_error": null' in l and '"judge_reason": "run error"' not in l} if out.exists() else set()   # a run error is graded again once its question is re-answered
    sem = asyncio.Semaphore(3)

    async def one(r):
        if r["qid"] in done:
            return
        if llm.spent() >= config.SPEND_CAP_USD - 0.4:   # leave the app a little room
            print("STOP: spend cap reserve reached", flush=True)
            return
        if r["error"]:
            row = {**r, "correct": None, "judge_reason": "run error", "judge_error": None, "judge_cost": 0.0}
        else:
            q = qs[r["qid"]]
            async with sem:
                for attempt in range(1, 8):   # the API gateway rate-limits bursts: wait and ask again
                    try:
                        res = await llm.acomplete([{"role": "user", "content": PROMPT.format(
                            question=q["question"], gold=q["answer"], evidence=" | ".join(f'p{e["page"]}: {e["quote"]}' for e in q["evidence"]),
                            candidate=CITE.sub("", r["answer"]).strip()[:6000])}], model=config.JUDGE_MODEL, max_tokens=4000, effort="low", tag="judge")
                        break
                    except (llm.SpendCapExceeded, llm.LLMUnavailable):
                        raise
                    except Exception as e:
                        if attempt == 7:
                            print("judge gave up on", r["qid"], type(e).__name__, flush=True)
                            return   # not written: the next run picks it up
                        await asyncio.sleep(15 * attempt)
            try:
                v = llm.parse_json(res.text)
                verdict = str(v.get("verdict", "")).lower() if isinstance(v, dict) else ""
            except ValueError:
                v, verdict = None, ""
            ok = verdict in ("correct", "incorrect") and isinstance(v, dict) and res.stop_reason != "max_tokens"
            row = {**r, "correct": (verdict == "correct") if ok else None, "judge_reason": str(v.get("reason", "")) if ok and v else res.text[:100],
                   "judge_error": None if ok else "unparseable or truncated", "judge_cost": res.cost}
        with out.open("a") as f:
            f.write(json.dumps(row, default=str) + "\n")

    await asyncio.gather(*(one(r) for r in runs))
    rows = [json.loads(l) for l in out.open()]
    print(f"{system}: judged {len(rows)}, judge cost ${sum(r['judge_cost'] for r in rows):.3f}, judge failures {sum(r['judge_error'] is not None for r in rows)}")

asyncio.run(main())
