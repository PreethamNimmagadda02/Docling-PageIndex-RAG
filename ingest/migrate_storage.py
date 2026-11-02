"""Move the files of an earlier build from data/ into object storage, one file at a time.

    python -m ingest.migrate_storage --dry-run     # count what would move
    python -m ingest.migrate_storage               # move: upload, verify the MD5 in storage, delete the local file
    python -m ingest.migrate_storage --keep        # copy and verify only

The local file is deleted only after storage returns the same MD5, so disk use stays flat and an interrupted run can
simply be started again. A file that fails verification is left where it is. Not moved: the Claude reply cache (it
lives in Redis: python -m rag.reply_cache migrate) and data/text (nothing reads it).
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import config
from rag.storage import store

# legacy folder, glob inside it, key prefix in storage
SOURCES = [("pdfs", "*.pdf", "pdfs/"), ("parsed", "*.json", "parsed/"),
           ("pages", "*/*.png", "pages/"), ("uploads", "*.json", "uploads/"),
           ("financebench", "*.jsonl", "inputs/financebench/")]


def file_md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        while chunk := f.read(8 * 1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def plan(root: Path) -> list[tuple[Path, str]]:
    return [(p, prefix + p.relative_to(root / folder).as_posix())
            for folder, pattern, prefix in SOURCES for p in sorted((root / folder).glob(pattern)) if p.is_file()]


def move_one(path: Path, key: str, keep: bool) -> tuple[str, int]:
    """'moved' | 'present' (already in storage, identical) -- the local file is deleted unless keep; raises on failure."""
    s, size, local = store(), path.stat().st_size, file_md5(path)
    state = "present" if s.md5(key) == local else "moved"
    if state == "moved":
        s.put_file(key, path)
        if s.md5(key) != local or s.size(key) != size:
            raise RuntimeError(f"verification failed for {key}: storage has {s.md5(key)}, local file is {local}")
    if not keep:
        path.unlink()
    return state, size


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--keep", action="store_true", help="copy and verify, but keep the local files")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    root = config.DATA
    items = plan(root)
    total = sum(p.stat().st_size for p, _ in items)
    print(f"{len(items)} files, {total / 1e9:.2f} GB to move from {root} into {config.STORAGE} storage", flush=True)
    if a.dry_run:
        for folder, pattern, _ in SOURCES:
            n = [p for p in (root / folder).glob(pattern) if p.is_file()]
            print(f"  {folder + '/':<9} {len(n):>6} files {sum(p.stat().st_size for p in n) / 1e6:>9.1f} MB")
        return 0
    done = threading.Lock()
    counts = {"moved": 0, "present": 0, "failed": 0, "bytes": 0}
    failures: list[str] = []

    def work(item):
        path, key = item
        try:
            state, size = move_one(path, key, a.keep)
        except Exception as e:  # keep the local file, report, carry on
            state, size = "failed", 0
            failures.append(f"{key}: {type(e).__name__}: {str(e)[:150]}")
        with done:
            counts[state] += 1
            counts["bytes"] += size
            n = counts["moved"] + counts["present"] + counts["failed"]
            if n % 1000 == 0 or size > 50e6:
                print(f"  {n}/{len(items)} files, {counts['bytes'] / 1e9:.2f} GB  (last: {key})", flush=True)

    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(work, items))
    if not a.keep:  # remove folders that are now empty
        for folder, _, _ in SOURCES:
            for d in sorted((root / folder).glob("**/"), reverse=True):
                try:
                    d.rmdir()
                except OSError:
                    pass
    print(f"moved {counts['moved']}, already there {counts['present']}, failed {counts['failed']}, "
          f"{counts['bytes'] / 1e9:.2f} GB", flush=True)
    for f in failures[:20]:
        print("  FAILED", f)
    return 1 if counts["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
