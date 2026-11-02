"""Moving an earlier build's files from data/ into object storage: verified, one at a time, safe to rerun."""
import sys

import pytest

import config
from ingest import migrate_storage as mig
from rag.storage import store


@pytest.fixture
def old_data(tmp_path, monkeypatch, local_store):
    root = tmp_path / "data"
    files = {"pdfs/A.pdf": b"%PDF-a", "parsed/A.json": b'{"x": 1}', "pages/A/1.png": b"png1", "pages/A/2.png": b"png2",
             "uploads/UPLOAD_ab12cd34ef56.json": b'{"stage": "ready"}'}
    for rel, data in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
    (root / "cache").mkdir()
    (root / "cache" / "keep.json").write_text("{}")          # the reply cache is not moved
    monkeypatch.setattr(config, "DATA", root)
    return root, files


def run(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["migrate", *args])
    return mig.main()


def test_files_are_moved_verified_and_deleted_locally(old_data, monkeypatch):
    root, files = old_data
    assert run(monkeypatch) == 0
    assert {k: store().get_bytes(k) for k in files} == files
    assert not [p for p in root.rglob("*") if p.is_file() and "cache" not in p.parts]    # local copies gone
    assert not (root / "pages" / "A").exists()                                        # empty folders removed
    assert (root / "cache" / "keep.json").exists()


def test_keep_and_dry_run_leave_the_local_files(old_data, monkeypatch):
    root, files = old_data
    assert run(monkeypatch, "--dry-run") == 0 and store().list() == []
    assert run(monkeypatch, "--keep") == 0
    assert sorted(store().list()) == sorted(files) and all((root / k).exists() for k in files)


def test_a_failed_verification_keeps_the_local_file(old_data, monkeypatch):
    root, files = old_data
    real = store().put_file
    monkeypatch.setattr(store(), "put_file", lambda key, path: real(key, path) if key != "parsed/A.json"
                        else store().put_bytes(key, b"corrupted"))
    assert run(monkeypatch) == 1
    assert (root / "parsed/A.json").read_bytes() == b'{"x": 1}'          # never deleted unverified
    assert not (root / "pdfs/A.pdf").exists() and not (root / "pages/A/1.png").exists()


def test_rerun_after_an_interruption_finishes_without_reuploading(old_data, monkeypatch):
    root, files = old_data
    assert run(monkeypatch, "--keep") == 0                                 # everything is in storage, files kept
    calls = []
    real = store().put_file
    monkeypatch.setattr(store(), "put_file", lambda *a: calls.append(a) or real(*a))
    assert run(monkeypatch) == 0 and calls == []                           # identical objects are not uploaded again
    assert not (root / "pdfs/A.pdf").exists()
