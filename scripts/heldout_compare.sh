#!/usr/bin/env bash
# Run the current system plus the frozen v1 (53682d7) and v2 (e9c4f08) once each on a held-out split, then judge
# and write the tables. Old versions run from git worktrees with the split's questions installed as their
# "report" split. Usage: scripts/heldout_compare.sh v3 all   (split, RAG_CORPUS)
set -u
SPLIT=${1:?split}; CORPUS=${2:-all}
ROOT=$(cd "$(dirname "$0")/.." && pwd); cd "$ROOT"
PY="$ROOT/.venv/bin/python"; export SPEND_CAP_USD=${SPEND_CAP_USD:-20}
WT="$ROOT/.worktrees/heldout_$SPLIT"; mkdir -p "$WT"  # inside the repo: $TMPDIR can be cleaned mid-run
wave() {  # dir tag split: A/B/C in parallel, retried until no row has an error (rate limits, crashes)
  local dir=$1 tag=$2 split=$3 pids=() try s
  for try in 1 2 3 4; do
    pids=()
    for s in A B C; do
      (cd "$dir" && RAG_CORPUS=$CORPUS "$PY" -m eval.run_eval --system $s --split $split --concurrency ${CONC:-2} >> "$ROOT/logs/run_${s}_${SPLIT}_${tag}.log" 2>&1) & pids+=($!)
    done
    wait "${pids[@]}"
    "$PY" - "$dir"/eval/runs/{A,B,C}_${split}.jsonl <<'PYEOF' && break  # exit 0 = last row of every qid is error-free
import json, sys
bad = 0
for p in sys.argv[1:]:
    last = {r["qid"]: r for r in map(json.loads, open(p))}  # reruns append, so the last row per qid counts
    bad += sum(1 for r in last.values() if r.get("error"))
sys.exit(1 if bad else 0)
PYEOF
    echo "$tag: errors left after try $try, retrying $(date +%T)"; sleep 20
  done
}
FREE_GB=$(df -g "$ROOT" | awk 'NR==2{print $4}'); [ "$FREE_GB" -ge 5 ] || { echo "only ${FREE_GB} GB free, need 5"; exit 1; }
echo "v3 (current) $(date +%T)"; wave "$ROOT" v3 "$SPLIT"
for v in "v2 e9c4f08" "v1 53682d7"; do
  set -- $v; tag=$1; rev=$2; d="$WT/$tag"
  [ -d "$d" ] || git worktree add -f "$d" "$rev" > /dev/null 2>&1
  ln -sf "$ROOT/.env" "$d/.env"
  "$PY" - "$d/eval/questions.jsonl" "$SPLIT" <<'PYEOF'
import json, sys
sys.path.insert(0, ".")
from eval.build_questions import load_questions
with open(sys.argv[1], "w") as f:
    for q in load_questions(sys.argv[2]):
        f.write(json.dumps({**q, "split": "report", "smoke": False}) + "\n")
PYEOF
  echo "$tag $(date +%T)"; wave "$d" "$tag" report
  for s in A B C; do
    cp "$d/eval/runs/${s}_report.jsonl" "eval/runs/${s}-${tag}_${SPLIT}.jsonl"
    cp "$d/eval/runs/${s}_report.meta.json" "eval/runs/${s}-${tag}_${SPLIT}.meta.json"
  done
done
echo "judge $(date +%T)"
"$PY" -m eval.judge eval/runs/{A,B,C}_${SPLIT}.jsonl eval/runs/{A,B,C}-v2_${SPLIT}.jsonl eval/runs/{A,B,C}-v1_${SPLIT}.jsonl 2>&1 | grep -v -E "Redirects|Warning|Loading"
"$PY" -m eval.stats --split "$SPLIT" > logs/stats_$SPLIT.txt 2>&1; "$PY" -m eval.error_analysis --split "$SPLIT" > /dev/null 2>&1
echo "spend $("$PY" -c 'from rag import llm; print(round(llm.spent(), 2))') DONE $(date +%T)"
