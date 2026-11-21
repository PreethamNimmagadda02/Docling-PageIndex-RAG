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

// ---------------------------------------------------------------- chats by day, an answer's trail, the outline, export
import { groupByDay, grounding, answerTrail, outlinePath, answerMarkdown, chatMarkdown, fileSlug } from "./lib.js";

test("chats are grouped under the day they were last changed, in the order given", () => {
  const now = new Date(2026, 10, 21, 15, 0).getTime();
  const at = (d, h = 12) => new Date(2026, 10, d, h).toISOString();
  const chats = [{ id: 1, updated_at: at(21, 9) }, { id: 2, updated_at: at(21, 0) }, { id: 3, updated_at: at(20, 23) }, { id: 4, updated_at: at(16) },
    { id: 5, updated_at: at(14) }, { id: 6, updated_at: at(1) }, { id: 7, updated_at: new Date(2026, 8, 2).toISOString() }, { id: 8, updated_at: "not a date" }];
  assert.deepEqual(groupByDay(chats, now).map(([label, items]) => [label, items.map((c) => c.id)]),
    [["Today", [1, 2]], ["Yesterday", [3]], ["Last 7 days", [4]], ["Last 30 days", [5, 6]], ["Older", [7, 8]]]);
  assert.deepEqual(groupByDay([], now), []);
});

test("an answer's sources are counted, and a citation outside the pages read is called out", () => {
  const c = (doc_id, page, block, in_context = true) => ({ doc_id, page, block, in_context });
  assert.deepEqual(grounding([c("A", 1, "b"), c("A", 1, "c"), c("A", 2, "d"), c("A", 1, "b")]), { n: 3, pages: 2, off: 0, label: "3 sources · 2 pages" });
  assert.equal(grounding([c("A", 1, "b")]).label, "1 source · 1 page");
  assert.equal(grounding([c("A", 1, "b"), c("A", 9, "z", false)]).label, "1 of 2 sources not in the pages read");
  assert.equal(grounding(undefined).label, "No source cited");
});

test("the trail says where it searched, how, which pages it read and what the answer cites", () => {
  const title = (id) => ({ M: "The Manual", N: "Notes" }[id] || id);
  const routed = answerTrail({ system: "C", path: "fast", scope: ["M"], route: { kind: "lookup", confidence: 0.8 }, gate: { enough: true, score: 0.95 },
    retrieved_pages: [["M", 22], ["M", 19]], citations: [{ doc_id: "M", page: 19, block: "b", in_context: true }] }, title);
  assert.deepEqual(routed.map((s) => s.k), ["Scope", "Method", "Read", "Answer"]);
  assert.deepEqual([routed[0].t, routed[0].d], ["Searched the pinned document", "The Manual"]);
  assert.equal(routed[1].t, "Read as a lookup question (80% sure)");
  assert.match(routed[1].d, /enough to answer \(score 0\.95\)/);
  assert.deepEqual(routed[2].pages, [{ doc: "M", page: 22, cited: false }, { doc: "M", page: 19, cited: true }]);
  assert.equal(routed[3].t, "1 source · 1 page");

  const fell = answerTrail({ system: "C", path: "fast->deep", scope: [], route: { kind: "analysis", confidence: 0.93 }, gate: { enough: false, score: 0.4 },
    retrieved_pages: [["M", 1], ["N", 2]], citations: [] }, title);
  assert.deepEqual([fell[0].t, fell[0].d], ["Nothing was pinned: chose from the whole library", "The Manual · Notes"]);
  assert.equal(fell[1].t, "Read as an analysis question (93% sure)");
  assert.match(fell[1].d, /not enough \(score 0\.40\), so it read the pages/);
  assert.equal(fell.at(-1).t, "No source cited");

  assert.equal(answerTrail({ system: "A", path: "fast", retrieved_pages: [["M", 1]] }, title)[0].t, "Documents it used");   // saved before the scope was recorded
  assert.equal(answerTrail({ system: "A", path: "fast" })[0].t, "Vector search");
  assert.equal(answerTrail({ system: "B", path: "deep" })[0].t, "Tree search");
  assert.equal(answerTrail({ system: "B", path: "deep", retrieved_pages: Array.from({ length: 10 }, (_, k) => ["M", k + 1]) }).find((s) => s.k === "Read").t, "The first 10 pages it read");
});

test("a page is placed in the outline: the last section, at each level, that starts on or before it", () => {
  const sections = [{ page: 1, nodes: [] }, { page: 6, nodes: [{ page: 6, nodes: [{ page: 6 }, { page: 7 }] }, { page: 8, nodes: [] }] }, { page: 10 }];
  assert.deepEqual(outlinePath(sections, 1), [0]);
  assert.deepEqual(outlinePath(sections, 7), [1, 0, 1]);
  assert.deepEqual(outlinePath(sections, 9), [1, 1]);
  assert.deepEqual(outlinePath(sections, 99), [2]);
  assert.deepEqual(outlinePath([{ page: 3 }], 1), []);
  assert.deepEqual(outlinePath(undefined, 4), []);
});

test("an answer is exported as Markdown with its numbered sources, and a chat as one document", () => {
  const a = { role: "assistant", content: "x", rendered: "Revenue rose [1], then fell [2].", result: { citations: [
    { doc_id: "N", page: 4, block: "a" }, { doc_id: "M", page: 9, block: "b" }, { doc_id: "N", page: 4, block: "a" }] } };
  const title = (id) => ({ M: "The Manual", N: "Notes" }[id]);
  assert.equal(answerMarkdown(a, title), "Revenue rose [1], then fell [2].\n\n**Sources**\n\n1. Notes, page 4\n2. The Manual, page 9");
  assert.equal(answerMarkdown({ content: 'Plain <cite doc="N" page="4" block="a"/>', result: { citations: [] } }), "Plain [1]");
  const md = chatMarkdown("Revenue  trend", [{ role: "user", content: "What happened\nto revenue?" }, a, { role: "user", content: "unanswered" }], title, new Date(2026, 10, 21));
  assert.ok(md.startsWith("# Revenue trend\n\n_Exported from CtrlAsk on 21 November 2026."));
  assert.ok(md.includes("\n\n## What happened to revenue?\n\nRevenue rose [1]") && md.endsWith("2. The Manual, page 9\n"));
  assert.ok(!md.includes("unanswered"));
});

test("a file name is made from a title", () => {
  assert.equal(fileSlug("B.Tech vs Integrated M.Tech credits!"), "b-tech-vs-integrated-m-tech-credits");
  assert.equal(fileSlug("  ¿Qué?  "), "que");
  assert.equal(fileSlug(""), "chat");
});
