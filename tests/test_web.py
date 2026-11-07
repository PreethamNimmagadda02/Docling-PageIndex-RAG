"""The web app (ui/web) as the API serves it: the files, that every API route still wins over the static mount, that
the page loads nothing from outside, and the app's own logic tests (node --test, skipped when node is missing)."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parent.parent / "ui" / "web"


@pytest.mark.parametrize("path,kind", [("/", "text/html"), ("/app.js", "javascript"), ("/lib.js", "javascript"),
                                       ("/app.css", "text/css"), ("/fonts/Newsreader-normal.woff2", "font/woff2")])
def test_the_app_is_served_and_always_revalidated(client, path, kind):
    r = client.get(path)
    assert r.status_code == 200 and kind in r.headers["content-type"]
    assert r.headers["cache-control"] == "no-cache"   # an updated app shows on the next reload


def test_the_original_pdf_is_served_inline(client):
    import api.main as main
    from rag.db import connect
    with connect() as conn:
        row = conn.execute("SELECT doc_id, title FROM documents ORDER BY doc_id LIMIT 1").fetchone()
    assert row
    doc_id, title = row
    r = client.get(f"/documents/{doc_id}/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"].startswith("inline;") and ".pdf" in r.headers["content-disposition"]
    assert client.get("/documents/no_such_document_zz/pdf").status_code == 404
    assert client.get("/documents/..%2Fetc/pdf").status_code == 404
    assert main.DOC_RE.match(doc_id) and title


def test_the_page_is_the_app(client):
    html = client.get("/").text
    assert "<title>CtrlAsk" in html and 'src="app.js"' in html and 'id="composer"' in html


def test_api_routes_win_over_the_static_mount(client):
    assert client.get("/conversations").headers["content-type"].startswith("application/json")
    assert client.get("/documents").headers["content-type"].startswith("application/json")
    r = client.delete("/documents/no_such_document_zz")
    assert r.status_code == 404 and r.json()["detail"] == "unknown document"
    assert client.get("/no-such-file.js").status_code == 404
    for method in ("put", "patch", "post", "delete"):   # an unknown API path is still a 404, not the static mount's 405
        assert getattr(client, method)("/conversations/../etc").status_code == 404


def test_a_question_with_nothing_pinned_searches_the_whole_library(client, monkeypatch):
    from rag import pipeline
    seen = {}

    async def answer(question, **kw):
        seen.update(kw)
    monkeypatch.setattr(pipeline, "answer", answer)
    assert client.post("/chat", json={"question": "What is the notice period?"}).status_code == 200
    assert seen["library"] is True and seen["doc_filter"] is None


def test_the_page_loads_nothing_from_outside():
    """Every file the page asks for is in ui/web (fonts are vendored), so the app works offline and leaks nothing."""
    html = (WEB / "index.html").read_text()
    css = (WEB / "app.css").read_text()
    refs = re.findall(r'(?:href|src)="([^"#]+)"', html) + re.findall(r'url\("?([^")]+)"?\)', css)
    external = [r for r in refs if re.match(r"(https?:)?//", r)]
    assert external == []
    missing = [r for r in refs if not r.startswith("data:") and not (WEB / r).exists()]
    assert missing == []
    js = (WEB / "app.js").read_text() + (WEB / "lib.js").read_text()
    assert not re.search(r"https?://", js)


UNTRUSTED = re.compile(r"\.title|\.category|\.content|\.description|block_text|sentence|\.message|\.body|\.answer|docTitle\(|\bq\b|\bquery\b")
ESCAPES = re.compile(r"escapeHtml|renderMarkdown|highlight|sourceSnippet|cleanBlock|answerHTML|errorHTML|exchangeEyebrow")


def _templates(src: str) -> list[tuple[str, list[str]]]:
    """Every JS template literal as (its static text, its ${...} expressions), nested ones included."""
    out: list[tuple[str, list[str]]] = []

    def skip_string(i: int) -> int:
        q, i = src[i], i + 1
        while src[i] != q:
            i += 2 if src[i] == "\\" else 1
        return i + 1

    def template(i: int) -> int:
        i += 1
        static, exprs = [], []
        while src[i] != "`":
            if src[i] == "\\":
                static.append(src[i:i + 2])
                i += 2
            elif src.startswith("${", i):
                i += 2
                start, depth = i, 1
                while depth:
                    c = src[i]
                    if c == "`":
                        i = template(i)
                        continue
                    if c in "'\"":
                        i = skip_string(i)
                        continue
                    depth += (c == "{") - (c == "}")
                    i += 1
                exprs.append(src[start:i - 1])
            else:
                static.append(src[i])
                i += 1
        out.append(("".join(static), exprs))
        return i + 1

    i = 0
    while i < len(src):
        c = src[i]
        if c == "`":
            i = template(i)
        elif c in "'\"":
            i = skip_string(i)
        elif src.startswith("//", i):
            i = src.index("\n", i)
        elif src.startswith("/*", i):
            i = src.index("*/", i) + 2
        else:
            i += 1
    return out


def test_untrusted_text_is_never_inserted_unescaped():
    """Answers, titles, passages and search text come from documents, the model or the user: wherever app.js builds
    HTML, such a value goes through escapeHtml, or a helper that escapes first (renderMarkdown, highlight, ...)."""
    found = _templates((WEB / "app.js").read_text())
    html = [(s, e) for s, e in found if re.search(r"<[a-z/]", s)]
    assert len(html) > 30   # the scan really sees the app's markup
    risky = [e for _, exprs in html for e in exprs if UNTRUSTED.search(e) and not ESCAPES.search(e)]
    assert risky == []


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_app_logic_unit_tests_pass():
    r = subprocess.run(["node", "--test", str(WEB / "lib.test.mjs")], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_app_script_parses():
    r = subprocess.run(["node", "--check", str(WEB / "app.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
