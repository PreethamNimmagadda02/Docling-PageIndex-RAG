"""Run one system over a split; one JSONL row per question (resumable).

    python -m eval.run_eval --system A --split tune
    python -m eval.run_eval --system C --smoke             # 10-question smoke set (tune half)
    python -m eval.run_eval --system A --split tune --no-rerank   # reranker ablation (run name A-norerank)
    python -m eval.run_eval --system C --split tune --tag v3a      # run name C-v3a_tune
    python -m eval.run_eval --system D --split report      # skipped with a message unless Jev is available
"""
from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import time
from dataclasses import asdict

import config
from eval.build_questions import load_questions
from eval.stats import RUNS


def run_name(system: str, split: str, rerank: bool, tag: str = "") -> str:
    return f"{system}{'' if rerank or system == 'B' else '-norerank'}{'-' + tag if tag else ''}_{split}"


def git_commit() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=config.ROOT, capture_output=True, text=True,
                              check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


async def run(system: str, questions: list[dict], out_path, concurrency: int) -> None:
    from rag.pipeline import answer

    done = set()
    if out_path.exists():
        done = {json.loads(l)["qid"] for l in out_path.open() if '"error": null' in l}
    todo = [q for q in questions if q["qid"] not in done]
    print(f"{out_path.name}: {len(done)} done, {len(todo)} to run", flush=True)
    sem = asyncio.Semaphore(concurrency)

    async def one(q):
        async with sem:
            t0 = time.time()
            row = {"qid": q["qid"], "system": system, "split": q["split"], "label": q["label"],
                   "source": q["source"], "doc_id": q["doc_id"], "gold_pages": q["gold_pages"], "error": None}
            try:
                r = await answer(q["question"], system=system)
                row.update(answer=r.answer, path=r.path, cost=r.cost, input_tokens=r.input_tokens,
                           output_tokens=r.output_tokens, latency=r.latency,
                           retrieved_pages=[list(p) for p in r.retrieved_pages],
                           citations=[{k: v for k, v in asdict(c).items() if k != "block_text"} for c in r.citations],
                           cached_calls=r.trace["llm"]["cached_calls"], llm_calls=r.trace["llm"]["calls"],
                           trace={k: r.trace.get(k) for k in ("standalone_question", "doc_select", "route", "gate", "shortlist", "tree", "tree_errors",
                                                         "answer_stop_reason")})
            except Exception as e:  # recorded; rerun picks it up again
                row.update(error=f"{type(e).__name__}: {e}", latency=time.time() - t0)
                if type(e).__name__ in ("SpendCapExceeded", "LLMUnavailable"):
                    raise
            with out_path.open("a") as f:  # no await in between, so appends never interleave
                f.write(json.dumps(row, default=str) + "\n")
            status = row["error"] or f'{row["path"]} ${row["cost"]:.4f} {row["latency"]:.1f}s'
            print(f'  {q["qid"]} [{q["label"]}] {status}', flush=True)

    await asyncio.gather(*(one(q) for q in todo))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--system", required=True, choices=["A", "B", "C", "D"])
    ap.add_argument("--split", default="tune", choices=["tune", "report", "fresh", "v3"])
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--no-rerank", action="store_true")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--tag", default="", help="run-name suffix, e.g. v3a -> C-v3a_tune")
    ap.add_argument("--no-cache", action="store_true", help="ignore cached LLM replies (real latency; spends again)")
    a = ap.parse_args()

    if a.system == "D":
        from rag.routing.jev_router import jev_available
        if not jev_available():
            print("D skipped: Jev unavailable (needs `uv sync --extra jev` and TYPESAFE_API_KEY)")
            return
    if a.no_rerank:
        config.RERANK = False
    from rag import reply_cache
    try:
        reply_cache.cache().ping()
    except Exception as e:  # a missing cache would silently re-run (and re-bill) every cached call
        sys.exit(f"Reply cache ({config.CACHE_BACKEND}) is not reachable: {type(e).__name__}: {e}\n"
                 "Start it with `docker compose up -d redis` (or CACHE_BACKEND=file).")
    if a.no_cache:
        from rag import llm
        llm.CACHE_READ = False
    split = "smoke" if a.smoke else a.split
    qs = load_questions(None if a.smoke else a.split, smoke=a.smoke)
    if a.limit:
        qs = qs[: a.limit]
    RUNS.mkdir(parents=True, exist_ok=True)
    name = run_name(a.system, split, config.RERANK, a.tag)
    out = RUNS / f"{name}.jsonl"
    meta = {"name": name, "system": a.system, "split": split, "rerank": config.RERANK,
            "git_commit": git_commit(), "started": time.time(), "no_cache": a.no_cache, "models": {"fast": config.FAST_MODEL,
            "answer": config.ANSWER_MODEL},
            "statements": config.STATEMENTS, "thresholds": {"router_min_conf": config.ROUTER_MIN_CONFIDENCE,
            "gate": config.GATE_THRESHOLD, "long_doc_pages": config.LONG_DOC_PAGES,
            "agent_budget": config.AGENT_TOOL_BUDGET}}
    (RUNS / f"{name}.meta.json").write_text(json.dumps(meta, indent=2))
    asyncio.run(run(a.system, qs, out, a.concurrency))


if __name__ == "__main__":
    main()
