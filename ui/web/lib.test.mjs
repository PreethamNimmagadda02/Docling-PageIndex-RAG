// node --test ui/web/lib.test.mjs   (run by tests/test_web.py when node is installed)
import assert from "node:assert/strict";
import test from "node:test";
import {
  escapeHtml, numberLiveCites, uniqueCitations, stripCites, renderMarkdown, parseSSE, lensTransform,
  relativeTime, formatCost, formatSeconds, newId, matchScore, displayTitle,
} from "./lib.js";

test("live citations are numbered by first appearance, like the server's render", () => {
  const t = 'A <cite doc="X" page="3" block="#/texts/1"/> B <cite doc="Y" page="9" block="#/tables/2"/> C <cite doc="X" page="3" block="#/texts/1"/>';
  assert.equal(numberLiveCites(t), "A [1] B [2] C [1]");
});

test("a half-received cite tag at the end is hidden while streaming", () => {
  for (const tail of ["<", "<c", "<cit", '<cite doc="X" pa']) assert.equal(numberLiveCites(`Revenue rose ${tail}`), "Revenue rose ");
});

test("citations are de-duplicated by doc, page and block, keeping order", () => {
  const c = [{ doc_id: "A", page: 1, block: "b" }, { doc_id: "B", page: 2, block: "c" }, { doc_id: "A", page: 1, block: "b" }, { doc_id: "A", page: 1, block: null }];
  assert.deepEqual(uniqueCitations(c).map((x) => `${x.doc_id}${x.page}${x.block}`), ["A1b", "B2c", "A1null"]);
  assert.deepEqual(uniqueCitations(undefined), []);
});

test("markdown escapes HTML before adding any markup", () => {
  const html = renderMarkdown('<img src=x onerror=alert(1)> **bold** and <script>x</script>');
  assert.ok(!html.includes("<img") && !html.includes("<script"));
  assert.ok(html.includes("&lt;img") && html.includes("<strong>bold</strong>"));
});

test("markdown: citations, lists, tables, headings and code", () => {
  const html = renderMarkdown("Revenue was **$51,217 million** [1].\n\n- one [2]\n- two\n\n| Year | Revenue |\n|---|---|\n| 2023 | 51,217 |\n\n## Notes\n\n`code`");
  assert.match(html, /<button type="button" class="cite" data-n="1"/);
  assert.match(html, /<ul><li>one <button[^>]+data-n="2"/);
  assert.match(html, /<table><thead><tr><th>Year<\/th><th>Revenue<\/th><\/tr><\/thead><tbody><tr><td class="num">2023<\/td><td class="num">51,217<\/td><\/tr>/);
  assert.match(html, /<h4>Notes<\/h4>/);
  assert.match(html, /<code>code<\/code>/);
});

test("markdown keeps document ids and numbered lists intact", () => {
  assert.ok(renderMarkdown("See NIKE_2023_10K page 36").includes("NIKE_2023_10K"));
  assert.match(renderMarkdown("3. third\n4. fourth"), /<ol start="3"><li>third<\/li><li>fourth<\/li><\/ol>/);
});

test("stripCites removes tags and markers for copying", () => {
  assert.equal(stripCites('Total was $5 <cite doc="A" page="1"/>. Up 10% [2].'), "Total was $5 . Up 10% .");
});

test("server-sent events are parsed across chunk boundaries", () => {
  let buf = 'event: route\ndata: "fast"\n\nevent: token\ndata: "Hel';
  let r = parseSSE(buf);
  assert.deepEqual(r.events, [{ event: "route", data: "fast" }]);
  r = parseSSE(r.rest + 'lo"\n\nevent: result\ndata: {"answer": "x", "cost": 0.1}\n\n');
  assert.deepEqual(r.events, [{ event: "token", data: "Hello" }, { event: "result", data: { answer: "x", cost: 0.1 } }]);
  assert.equal(r.rest, "");
});

test("the loupe centres and magnifies a small block, within limits", () => {
  const t = lensTransform([0.4, 0.5, 0.6, 0.52], 400, 600, 1.3, "focus");
  assert.equal(t.scale, 2.2);                       // capped
  const cx = t.x + 0.5 * 400 * t.scale;             // block centre after the transform
  const cy = t.y + 0.51 * 520 * t.scale;
  assert.ok(Math.abs(cx - 200) < 1 && Math.abs(cy - 300) < 1);
});

test("the loupe never leaves empty space at the page edge when zoomed", () => {
  const t = lensTransform([0.02, 0.01, 0.2, 0.03], 400, 600, 1.3, "focus");
  assert.ok(t.x <= 0 && t.y <= 0);                  // pinned to the top-left corner, not centred past it
  assert.ok(t.x >= 400 - 400 * t.scale && t.y >= 600 - 520 * t.scale);
});

test("the loupe fits the whole page in page mode, and for a large block", () => {
  const p = lensTransform([0.1, 0.1, 0.9, 0.9], 400, 300, 1.3, "page");
  assert.ok(Math.abs(p.scale - 300 / 520) < 1e-9 && p.y === 0);
  const big = lensTransform([0.08, 0.13, 0.91, 0.67], 400, 600, 1.3, "focus");
  assert.ok(big.scale >= 1 && big.scale < 1.1);
  assert.deepEqual(lensTransform(null, 400, 600, 1.3, "focus"), lensTransform(null, 400, 600, 1.3, "page"));
});

test("formatting helpers", () => {
  const now = Date.parse("2026-11-06T12:00:00Z");
  assert.equal(relativeTime("2026-11-06T11:59:30Z", now), "just now");
  assert.equal(relativeTime("2026-11-06T11:15:00Z", now), "45 min ago");
  assert.equal(relativeTime("2026-11-05T10:00:00Z", now), "yesterday");
  assert.equal(formatCost(0.00331), "$0.0033");
  assert.equal(formatCost(1.5), "$1.50");
  assert.equal(formatSeconds(12.33), "12 s");
  assert.equal(formatSeconds(4.21), "4.2 s");
  assert.match(newId(), /^[0-9a-f]{32}$/);
  assert.equal(escapeHtml(`"<'&>`), "&quot;&lt;&#39;&amp;&gt;");
});

test("titles lose a file name's underscores and appended id, and nothing else", () => {
  assert.equal(displayTitle("Autoencoders_17902351649020930486ab4d21cdae2d"), "Autoencoders");
  assert.equal(displayTitle("Quarterly_Sales_Review"), "Quarterly Sales Review");
  assert.equal(displayTitle("Data Science _ AI-ML"), "Data Science AI-ML");
  assert.equal(displayTitle("GeM-GTC-40-1723203102"), "GeM-GTC-40-1723203102");   // a short number may be part of the name
  assert.equal(displayTitle("Nike 2023 10-K"), "Nike 2023 10-K");
  assert.equal(displayTitle("___"), "___");
});

test("search matching ranks word-initial and earlier matches higher", () => {
  assert.equal(matchScore("Nike 2023 10-K", "tsla"), 0);
  assert.ok(matchScore("Nike 2023 10-K", "nike") > matchScore("Snike 2023", "nike"));
  assert.ok(matchScore("AMD 2022 10-K", "amd 10-k") > 0);
  assert.equal(matchScore("anything", ""), 1);
});
