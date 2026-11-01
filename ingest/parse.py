"""Parse one PDF with Docling (settings from the spec) -> parsed JSON + page images.

Run one filing per process (memory isolation on a 16 GB laptop):
    python -m ingest.parse AMD_2022_10K
    python -m ingest.parse --all          # each filing in its own subprocess, resumable
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time

import config


def build_converter():
    from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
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
    opts.accelerator_options = AcceleratorOptions(device=AcceleratorDevice.AUTO)
    return DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})


def parse_one(doc_id: str) -> dict:
    from docling_core.types.doc import ImageRefMode

    pdf = config.PDF_DIR / f"{doc_id}.pdf"
    out_json = config.PARSED_DIR / f"{doc_id}.json"
    page_dir = config.PAGES_DIR / doc_id
    page_dir.mkdir(parents=True, exist_ok=True)
    config.PARSED_DIR.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    doc = build_converter().convert(str(pdf)).document
    for page_no, page in doc.pages.items():
        if page.image is not None and page.image.pil_image is not None:
            page.image.pil_image.save(page_dir / f"{page_no}.png")
    tmp = out_json.with_suffix(".json.tmp")
    doc.save_as_json(tmp, image_mode=ImageRefMode.PLACEHOLDER)
    tmp.rename(out_json)  # atomic: a JSON on disk means the parse finished
    stats = {"doc_id": doc_id, "pages": doc.num_pages(), "seconds": round(time.time() - t0, 1)}
    print(json.dumps(stats), flush=True)
    return stats


def parse_all(doc_ids: list[str]) -> None:
    log = config.LOG_DIR / "parse.jsonl"
    config.LOG_DIR.mkdir(exist_ok=True)
    failures = []
    for doc_id in doc_ids:
        if (config.PARSED_DIR / f"{doc_id}.json").exists():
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
