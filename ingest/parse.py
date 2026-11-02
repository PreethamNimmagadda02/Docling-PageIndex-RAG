"""Parse one PDF with Docling (settings from the spec) -> parsed JSON + page images, all in object storage
(pdfs/<id>.pdf in, parsed/<id>.json and pages/<id>/<n>.png out; see rag/storage.py).

Run one filing per process (memory isolation on a 16 GB laptop):
    python -m ingest.parse AMD_2022_10K
    python -m ingest.parse --all          # each filing in its own subprocess, resumable
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import config
from rag.storage import page_key, parsed_key, pdf_key, store


def build_converter():
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import HeadingHierarchyOptions, PdfPipelineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption

    opts = PdfPipelineOptions()
    opts.heading_hierarchy_options = HeadingHierarchyOptions(enabled=True)  # heading levels for the tree
    opts.generate_parsed_pages = True   # the font-style heading signal needs it
    opts.generate_page_images = True    # page images for the citation viewer
    opts.images_scale = 1.5             # ~108 dpi
    opts.do_table_structure = True
    opts.do_ocr = False                 # FinanceBench filings all have a text layer
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})


def parse_one(doc_id: str) -> None:
    from docling_core.types.doc import ImageRefMode

    t0 = time.time()
    with store().local_copy(pdf_key(doc_id)) as pdf, tempfile.TemporaryDirectory(prefix="rag-parse-") as tmp:
        doc = build_converter().convert(str(pdf)).document
        images = []
        for page_no, page in doc.pages.items():
            if page.image is not None and page.image.pil_image is not None:
                f = Path(tmp) / f"{page_no}.png"
                page.image.pil_image.save(f)
                images.append((page_key(doc_id, page_no), f))
        out_json = Path(tmp) / f"{doc_id}.json"
        doc.save_as_json(out_json, image_mode=ImageRefMode.PLACEHOLDER)
        store().put_files(images)
        store().put_file(parsed_key(doc_id), out_json)  # last: a parsed object in storage means the parse finished
    stats = {"doc_id": doc_id, "pages": doc.num_pages(), "seconds": round(time.time() - t0, 1)}
    print(json.dumps(stats), flush=True)


def parse_all(doc_ids: list[str]) -> None:
    log = config.LOG_DIR / "parse.jsonl"
    config.LOG_DIR.mkdir(exist_ok=True)
    failures = []
    for doc_id in doc_ids:
        if store().exists(parsed_key(doc_id)):
            print(f"skip {doc_id} (parsed)", flush=True)
            continue
        print(f"parse {doc_id}", flush=True)
        r = subprocess.run([sys.executable, "-m", "ingest.parse", doc_id], cwd=config.ROOT,
                           capture_output=True, text=True)
        ok = r.returncode == 0
        with log.open("a") as f:
            f.write(json.dumps({"doc_id": doc_id, "ok": ok, "stdout": r.stdout[-500:],
                                "stderr": "" if ok else r.stderr[-2000:]}) + "\n")
        if not ok:
            failures.append(doc_id)
            print(f"FAILED {doc_id}: {r.stderr[-300:]}", flush=True)
        else:
            print(r.stdout.strip().splitlines()[-1], flush=True)
    print(json.dumps({"failures": failures}), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("doc_id", nargs="?")
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args()
    if a.all:
        from ingest.corpus import DOC_IDS
        parse_all(DOC_IDS)
    else:
        parse_one(a.doc_id)
