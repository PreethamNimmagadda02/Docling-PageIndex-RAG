"""Cache of Claude replies, keyed by the request hash (rag/llm.py): a replayed request costs nothing, which is what
makes evaluation reruns free. Two backends:

    redis  the default (docker compose, port 6380; AOF persistence, no eviction)
    file   one JSON file per reply under data/cache/llm (CACHE_BACKEND=file), used by tests and without Redis

A broken cache must never break an answer, so a Redis error on get or put is a warning and the call goes through
uncached; evaluation runs check the cache first (`ping`), because a silent miss there means paying again.

    python -m rag.reply_cache stats
"""
from __future__ import annotations

import json
import sys
import threading
import time
import uuid
from abc import ABC, abstractmethod
from pathlib import Path

import config

PREFIX = "llmcache:"


class ReplyCache(ABC):
    @abstractmethod
    def get(self, key: str) -> dict | None: ...

    @abstractmethod
    def put(self, key: str, resp: dict) -> None: ...

    @abstractmethod
    def count(self) -> int: ...

    def ping(self) -> None:
        """Raises when the cache cannot be used."""


class FileCache(ReplyCache):
    def __init__(self, root: Path):
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def get(self, key):
        p = self._path(key)
        return json.loads(p.read_text()) if p.exists() else None

    def put(self, key, resp):
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(f".{uuid.uuid4().hex}.tmp")  # unique per writer: concurrent puts of one key are safe
        tmp.write_text(json.dumps(resp))
        tmp.replace(p)

    def count(self):
        return sum(1 for _ in self.root.glob("*/*.json"))


class RedisCache(ReplyCache):
    def __init__(self, url: str):
        import redis

        self.client = redis.Redis.from_url(url, socket_timeout=3, socket_connect_timeout=3)
        self._warned = 0.0

    def _warn(self, what: str, e: Exception) -> None:
        if time.time() - self._warned > 60:  # once a minute, not once per call
            self._warned = time.time()
            print(f"WARNING reply cache (Redis) {what} failed: {type(e).__name__}: {e}. Calls proceed uncached "
                  "and cost money; start it with `docker compose up -d redis`.", file=sys.stderr, flush=True)

    def get(self, key):
        import redis
        try:
            raw = self.client.get(PREFIX + key)
        except redis.RedisError as e:
            self._warn("read", e)
            return None
        return json.loads(raw) if raw is not None else None

    def put(self, key, resp):
        import redis
        try:
            self.client.set(PREFIX + key, json.dumps(resp))
        except redis.RedisError as e:
            self._warn("write", e)

    def count(self):
        return sum(1 for _ in self.client.scan_iter(match=PREFIX + "*", count=5000))

    def ping(self):
        self.client.ping()


_cache: ReplyCache | None = None
_lock = threading.Lock()


def cache() -> ReplyCache:
    """The configured backend (one per process)."""
    global _cache
    with _lock:
        if _cache is None:
            if config.CACHE_BACKEND == "redis":
                _cache = RedisCache(config.REDIS_URL)
            elif config.CACHE_BACKEND == "file":
                _cache = FileCache(config.CACHE_DIR / "llm")
            else:
                raise ValueError(f"CACHE_BACKEND must be redis or file, not {config.CACHE_BACKEND!r}")
        return _cache


def reset() -> None:
    """Forget the cached backend (tests change the configuration)."""
    global _cache
    with _lock:
        _cache = None


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "stats"
    if cmd == "stats":
        c = cache()
        c.ping()
        print(f"{config.CACHE_BACKEND} cache: {c.count()} replies")
    else:
        sys.exit(__doc__)
