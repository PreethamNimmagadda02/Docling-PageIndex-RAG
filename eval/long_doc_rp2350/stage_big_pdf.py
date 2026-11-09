"""Do what POST /upload does (validate, store the PDF, queue status) for one PDF over the 300-page upload limit,
then print the doc id; the indexing job itself is the normal `python -m ingest.upload <doc_id>`.
Run from the repo with the limit raised for this process only:
    UPLOAD_MAX_PAGES=1500 PYTHONPATH=$PWD uv run python eval/long_doc_rp2350/stage_big_pdf.py <pdf> "<title>"
"""
import sys
from pathlib import Path

from ingest import upload as uploads
from rag.storage import pdf_key, store

pdf, title = Path(sys.argv[1]), sys.argv[2]
pages = uploads.validate_pdf(pdf)
doc_id = uploads.new_doc_id(title)
store().put_file(pdf_key(doc_id), pdf)
uploads.write_status(doc_id, stage="queued", title=title, pages=pages, message="Waiting to start.")
print(doc_id, pages)
