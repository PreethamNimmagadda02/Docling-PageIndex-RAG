"""Ask every benchmark question through the real pipeline (in-process), one system at a time; resumable.

Filings are asked UNPINNED (document selection is part of what is tested); every other document is pinned, because a
question with nothing pinned searches only the filings.

    PYTHONPATH=$PWD uv run python run_bank.py QUESTIONS.jsonl OUT_DIR SYSTEM [--concurrency 5] [--reserve 1.5]
"""
import argparse
import asyncio
import json
import time
from dataclasses import asdict
from pathlib import Path

import config
from rag import llm
from rag.pipeline import answer


def load(path: Path) -> list[dict]:
    return [r for l in path.open() for r in json.loads(l)["rows"]]


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("questions"); ap.add_argument("out_dir"); ap.add_argument("system")
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--reserve", type=float, default=1.5, help="stop when this much of the spend cap is left")
    a = ap.parse_args()
    out = Path(a.out_dir) / f"{a.system}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(l)["qid"] for l in out.open() if '"error": null' in l} if out.exists() else set()
    todo = [q for q in load(Path(a.questions)) if q["qid"] not in done]
    print(f"system {a.system}: {len(done)} done, {len(todo)} to run", flush=True)
    sem, stop = asyncio.Semaphore(a.concurrency), asyncio.Event()

    async def one(q):
        async with sem:
            if stop.is_set():
                return
            if llm.spent() >= config.SPEND_CAP_USD - a.reserve:
                stop.set()
                print(f"STOP: ${llm.spent():.2f} spent, reserve of ${a.reserve} reached", flush=True)
                return
            t0 = time.time()
            row = {"qid": q["qid"], "system": a.system, "doc_id": q["doc_id"], "type": q["type"], "filing": q["filing"],
                   "gold_pages": q["gold_pages"], "error": None}
            try:
                for attempt in range(1, 7):   # the API gateway rate-limits bursts: wait and ask again, never record that as a failure
                    try:
                        r = await answer(q["question"], system=a.system, doc_filter=None if q["filing"] else [q["doc_id"]])
                        break
                    except Exception as e:
                        if "429" not in str(e) and "Rate limited" not in str(e) or attempt == 6:
                            raise
                        await asyncio.sleep(15 * attempt)
                row.update(answer=r.answer, path=r.path, cost=r.cost, input_tokens=r.input_tokens, output_tokens=r.output_tokens,
                           latency=r.latency, retrieved_pages=[list(p) for p in r.retrieved_pages],
                           citations=[{k: v for k, v in asdict(c).items() if k != "block_text"} for c in r.citations],
                           trace={k: r.trace.get(k) for k in ("doc_select", "route", "gate", "tree_errors", "answer_stop_reason")})
            except (llm.SpendCapExceeded, llm.LLMUnavailable) as e:
                stop.set(); print("STOP:", e, flush=True); return
            except Exception as e:
                row.update(error=f"{type(e).__name__}: {str(e)[:300]}", latency=time.time() - t0)
            with out.open("a") as f:
                f.write(json.dumps(row, default=str) + "\n")

    t0 = time.time()
    await asyncio.gather(*(one(q) for q in todo))
    rows = [json.loads(l) for l in out.open()]
    ok = [r for r in rows if not r["error"]]
    print(f"{a.system}: {len(ok)} ok, {len(rows) - len(ok)} errors, ${sum(r['cost'] for r in ok):.3f}, {time.time() - t0:.0f}s, spent now ${llm.spent():.2f}", flush=True)

asyncio.run(main())
