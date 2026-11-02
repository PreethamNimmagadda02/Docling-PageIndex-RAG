"""Claude reply cache: file and Redis backends, Redis outage handling, and the migration from files."""
import json
import threading

import pytest

import config
from rag import reply_cache
from rag.reply_cache import FileCache, RedisCache

RESP = {"content": [{"type": "text", "text": "hi"}], "stop_reason": "end_turn", "usage": {"input_tokens": 3, "output_tokens": 1}}
TEST_REDIS = "redis://127.0.0.1:6380/15"   # a scratch database, never the cache's own (db 0)


@pytest.fixture
def redis_db(monkeypatch):
    import redis
    r = redis.Redis.from_url(TEST_REDIS, socket_connect_timeout=2)
    try:
        r.flushdb()
    except redis.RedisError:
        pytest.skip("Redis is not running")
    monkeypatch.setattr(config, "REDIS_URL", TEST_REDIS)
    yield r
    r.flushdb()


def test_file_cache_roundtrip_and_concurrent_writes(tmp_path):
    c = FileCache(tmp_path)
    assert c.get("ab" * 32) is None
    c.put("ab" * 32, RESP)
    assert c.get("ab" * 32) == RESP and c.count() == 1
    errs = []

    def w():
        try:
            for _ in range(40):
                c.put("k" * 64, RESP)
        except Exception as e:  # noqa: BLE001
            errs.append(e)
    ts = [threading.Thread(target=w) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errs and c.get("k" * 64) == RESP


def test_redis_cache_roundtrip(redis_db):
    c = RedisCache(TEST_REDIS)
    c.ping()
    assert c.get("f" * 64) is None
    c.put("f" * 64, RESP)
    assert c.get("f" * 64) == RESP and c.count() == 1
    assert redis_db.ttl(reply_cache.PREFIX + "f" * 64) == -1          # no expiry: entries are meant to last


def test_a_redis_outage_degrades_to_a_miss_with_one_warning(capsys):
    c = RedisCache("redis://127.0.0.1:1/0")                          # nothing listens there
    assert c.get("a" * 64) is None
    c.put("a" * 64, RESP)                                             # must not raise
    assert c.get("a" * 64) is None
    assert capsys.readouterr().err.count("WARNING reply cache") == 1  # warned once, not per call
    with pytest.raises(Exception):
        c.ping()


def test_factory_follows_the_configuration(tmp_path, monkeypatch):
    assert isinstance(reply_cache.cache(), FileCache)                 # conftest selects the file cache for tests
    monkeypatch.setattr(config, "CACHE_BACKEND", "bogus")
    reply_cache.reset()
    with pytest.raises(ValueError):
        reply_cache.cache()


def old_cache(tmp_path, n=5, corrupt=False):
    root = tmp_path / "old" / "llm"
    keys = [f"{i:02x}" + "c" * 62 for i in range(n)]
    for k in keys:
        (root / k[:2]).mkdir(parents=True, exist_ok=True)
        (root / k[:2] / f"{k}.json").write_text(json.dumps({**RESP, "n": k}))
    if corrupt:
        (root / "zz").mkdir()
        (root / "zz" / ("z" * 64 + ".json")).write_text('{"torn": ')
    return root, keys


def test_migration_copies_verifies_and_deletes_the_files(tmp_path, redis_db):
    root, keys = old_cache(tmp_path)
    res = reply_cache.migrate(root=root)
    assert res == {"files": 5, "moved": 5, "failed": 0}
    assert all(json.loads(redis_db.get(reply_cache.PREFIX + k))["n"] == k for k in keys)
    assert not list(root.glob("*/*.json")) and not root.exists()      # files and empty folders gone


def test_migration_keeps_corrupt_files_and_can_keep_everything(tmp_path, redis_db):
    root, keys = old_cache(tmp_path, corrupt=True)
    res = reply_cache.migrate(keep=True, root=root)
    assert res["moved"] == 5 and res["failed"] == 1 and len(list(root.glob("*/*.json"))) == 6
    res = reply_cache.migrate(root=root)                               # rerun: the 5 are already there, same bytes
    assert res["moved"] == 5 and res["failed"] == 1
    assert [p.parent.name for p in root.glob("*/*.json")] == ["zz"]    # only the corrupt file is left
