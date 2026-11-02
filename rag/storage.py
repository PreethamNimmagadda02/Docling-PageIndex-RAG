"""File storage for everything that is not in Postgres: source PDFs, Docling's parsed JSON, page images and the
status files of uploads. One interface, two backends:

    s3     MinIO (S3-compatible, docker compose) or AWS S3 -- the default
    local  a folder (data/store), for tests and for running without MinIO (STORAGE=local)

Keys (the same strings the database keeps in documents.s3_key and pages.image_key):

    pdfs/<doc_id>.pdf    parsed/<doc_id>.json    pages/<doc_id>/<n>.png    uploads/<doc_id>.json

    python -m rag.storage ls [PREFIX] | exists KEY | put KEY FILE | get KEY FILE | rm KEY
"""
from __future__ import annotations

import mimetypes
import sys
import tempfile
import threading
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

import config


class NotFound(KeyError):
    """No object under that key."""


def pdf_key(doc_id: str) -> str:
    return f"pdfs/{doc_id}.pdf"


def parsed_key(doc_id: str) -> str:
    return f"parsed/{doc_id}.json"


def page_key(doc_id: str, page_no: int) -> str:
    return f"pages/{doc_id}/{page_no}.png"


def pages_prefix(doc_id: str) -> str:
    return f"pages/{doc_id}/"


def status_key(doc_id: str) -> str:
    return f"uploads/{doc_id}.json"


# The public FinanceBench question set (patronus-ai/financebench); only needed to rebuild eval/*_questions.jsonl.
FINANCEBENCH_KEY = "inputs/financebench/financebench_open_source.jsonl"


def financebench_rows() -> list[dict]:
    import json
    return [json.loads(line) for line in store().get_bytes(FINANCEBENCH_KEY).decode().splitlines() if line.strip()]


class Store(ABC):
    @abstractmethod
    def put_file(self, key: str, path: Path) -> None: ...

    @abstractmethod
    def put_bytes(self, key: str, data: bytes) -> None: ...

    @abstractmethod
    def get_bytes(self, key: str) -> bytes: ...

    @abstractmethod
    def download(self, key: str, dest: Path) -> None: ...

    @abstractmethod
    def size(self, key: str) -> int | None:
        """Size in bytes, or None when the key does not exist."""

    @abstractmethod
    def list(self, prefix: str = "") -> list[str]: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...

    @abstractmethod
    def md5(self, key: str) -> str | None:
        """MD5 hex of the content (single-part objects), or None when the key does not exist."""

    def exists(self, key: str) -> bool:
        return self.size(key) is not None

    def delete_prefix(self, prefix: str) -> None:
        for key in self.list(prefix):
            self.delete(key)

    def put_files(self, items: list[tuple[str, Path]], workers: int = 8) -> None:
        """Upload many files at once (a filing has hundreds of page images)."""
        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(lambda kp: self.put_file(*kp), items))

    @contextmanager
    def local_copy(self, key: str):
        """A real file with the object's content (Docling and pdfium need a path); removed afterwards."""
        with tempfile.TemporaryDirectory(prefix="rag-store-") as tmp:
            path = Path(tmp) / Path(key).name
            self.download(key, path)
            yield path


class LocalStore(Store):
    def __init__(self, root: Path):
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if not p.is_relative_to(self.root.resolve()):
            raise ValueError(f"bad key {key!r}")
        return p

    def put_file(self, key, path):
        dest = self._path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        tmp.write_bytes(Path(path).read_bytes())
        tmp.replace(dest)

    def put_bytes(self, key, data):
        dest = self._path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        tmp.write_bytes(data)
        tmp.replace(dest)

    def get_bytes(self, key):
        try:
            return self._path(key).read_bytes()
        except FileNotFoundError:
            raise NotFound(key) from None

    def download(self, key, dest):
        Path(dest).write_bytes(self.get_bytes(key))

    def size(self, key):
        p = self._path(key)
        return p.stat().st_size if p.is_file() else None

    def md5(self, key):
        import hashlib
        p = self._path(key)
        return hashlib.md5(p.read_bytes()).hexdigest() if p.is_file() else None

    def list(self, prefix=""):
        base = self.root.resolve()
        return sorted(str(p.relative_to(base)) for p in base.rglob("*")
                      if p.is_file() and not p.name.endswith(".part") and str(p.relative_to(base)).startswith(prefix))

    def delete(self, key):
        self._path(key).unlink(missing_ok=True)

    @contextmanager
    def local_copy(self, key):
        p = self._path(key)
        if not p.is_file():
            raise NotFound(key)
        yield p


class S3Store(Store):
    def __init__(self, endpoint: str, bucket: str, access_key: str, secret_key: str):
        import boto3
        from boto3.s3.transfer import TransferConfig
        from botocore.config import Config

        self.bucket = bucket
        self.client = boto3.client(
            "s3", endpoint_url=endpoint or None, aws_access_key_id=access_key, aws_secret_access_key=secret_key,
            region_name="us-east-1",
            config=Config(signature_version="s3v4", s3={"addressing_style": "path"}, max_pool_connections=32,
                          retries={"max_attempts": 5, "mode": "standard"}))
        # one PUT per file up to 1 GB, so the ETag is the file's MD5 (the migration verifies with it)
        self.transfer = TransferConfig(multipart_threshold=1024 ** 3, multipart_chunksize=64 * 1024 ** 2)
        self._ready = False
        self._lock = threading.Lock()

    def _bucket(self) -> str:
        if not self._ready:
            with self._lock:
                if not self._ready:
                    from botocore.exceptions import ClientError
                    try:
                        self.client.head_bucket(Bucket=self.bucket)
                    except ClientError as e:
                        if e.response["Error"]["Code"] not in ("404", "NoSuchBucket", "NotFound"):
                            raise
                        self.client.create_bucket(Bucket=self.bucket)
                    self._ready = True
        return self.bucket

    @staticmethod
    def _missing(e) -> bool:
        return e.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound")

    def put_file(self, key, path):
        ctype = mimetypes.guess_type(key)[0] or "application/octet-stream"
        self.client.upload_file(str(path), self._bucket(), key, ExtraArgs={"ContentType": ctype}, Config=self.transfer)

    def put_bytes(self, key, data):
        ctype = mimetypes.guess_type(key)[0] or "application/octet-stream"
        self.client.put_object(Bucket=self._bucket(), Key=key, Body=data, ContentType=ctype)

    def get_bytes(self, key):
        from botocore.exceptions import ClientError
        try:
            return self.client.get_object(Bucket=self._bucket(), Key=key)["Body"].read()
        except ClientError as e:
            if self._missing(e):
                raise NotFound(key) from None
            raise

    def download(self, key, dest):
        from botocore.exceptions import ClientError
        try:
            self.client.download_file(self._bucket(), key, str(dest), Config=self.transfer)
        except ClientError as e:
            if self._missing(e):
                raise NotFound(key) from None
            raise

    def size(self, key):
        from botocore.exceptions import ClientError
        try:
            return self.client.head_object(Bucket=self._bucket(), Key=key)["ContentLength"]
        except ClientError as e:
            if self._missing(e):
                return None
            raise

    def md5(self, key) -> str | None:
        """The ETag, which is the content MD5 for the single-part objects put_file writes."""
        from botocore.exceptions import ClientError
        try:
            return self.client.head_object(Bucket=self._bucket(), Key=key)["ETag"].strip('"')
        except ClientError as e:
            if self._missing(e):
                return None
            raise

    def list(self, prefix=""):
        keys = []
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=self._bucket(), Prefix=prefix):
            keys += [o["Key"] for o in page.get("Contents", [])]
        return keys

    def delete(self, key):
        self.client.delete_object(Bucket=self._bucket(), Key=key)

    def delete_prefix(self, prefix):
        keys = self.list(prefix)
        for i in range(0, len(keys), 1000):
            self.client.delete_objects(Bucket=self._bucket(),
                                       Delete={"Objects": [{"Key": k} for k in keys[i:i + 1000]], "Quiet": True})


_store: Store | None = None
_lock = threading.Lock()


def store() -> Store:
    """The configured backend (one per process)."""
    global _store
    with _lock:
        if _store is None:
            if config.STORAGE == "local":
                _store = LocalStore(config.LOCAL_STORE_DIR)
            elif config.STORAGE == "s3":
                _store = S3Store(config.S3_ENDPOINT, config.S3_BUCKET, config.S3_ACCESS_KEY, config.S3_SECRET_KEY)
            else:
                raise ValueError(f"STORAGE must be s3 or local, not {config.STORAGE!r}")
        return _store


def reset() -> None:
    """Forget the cached backend (tests change the configuration)."""
    global _store
    with _lock:
        _store = None


if __name__ == "__main__":
    cmd, args = (sys.argv[1] if len(sys.argv) > 1 else "ls"), sys.argv[2:]
    s = store()
    if cmd == "ls":
        keys = s.list(args[0] if args else "")
        print("\n".join(keys[:200]) + (f"\n... {len(keys)} keys" if len(keys) > 200 else f"\n{len(keys)} keys"))
    elif cmd == "exists":
        sys.exit(0 if s.exists(args[0]) else 1)
    elif cmd == "put":
        s.put_file(args[0], Path(args[1]))
    elif cmd == "get":
        s.download(args[0], Path(args[1]))
    elif cmd == "rm":
        s.delete(args[0])
    else:
        sys.exit(__doc__)
