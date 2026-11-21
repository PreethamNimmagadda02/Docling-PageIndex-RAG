// Pure helpers for the CtrlAsk web app: markdown, citation numbering, server-sent events, the loupe's geometry.
// No DOM access here, so `node --test ui/web/lib.test.mjs` can check all of it.

const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const escapeHtml = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);

// ---------------------------------------------------------------- citations
const CITE_RE = /<cite\b([^>]*?)\/?>(?:<\/cite>)?/g;
const ATTR_RE = /(\w+)\s*=\s*["']([^"']*)["']/g;
const PARTIAL_TAG = /<(c(i(t(e[^>]*)?)?)?)?$/;

const attrs = (raw) => Object.fromEntries(Array.from(raw.matchAll(ATTR_RE), (m) => [m[1], m[2]]));

/** While an answer streams: <cite doc page block/> tags become [1], [2] ... in order of first appearance
 *  (the same numbering the server's render() gives), and a half-received tag at the end is hidden. */
export function numberLiveCites(text) {
  const keys = new Map();
  return text.replace(PARTIAL_TAG, "").replace(CITE_RE, (_, raw) => {
    const a = attrs(raw);
    const key = `${a.doc}|${a.page}|${a.block || ""}`;
    if (!keys.has(key)) keys.set(key, keys.size + 1);
    return `[${keys.get(key)}]`;
  });
}

/** The server lists one citation per tag; the answer numbers them by distinct (doc, page, block). */
export function uniqueCitations(citations) {
  const seen = new Set();
  const out = [];
  for (const c of citations || []) {
    const key = `${c.doc_id}|${c.page}|${c.block || ""}`;
    if (!seen.has(key)) { seen.add(key); out.push(c); }
  }
  return out;
}

export const stripCites = (text) => String(text ?? "").replace(CITE_RE, "").replace(/\[\d{1,3}\]/g, "").replace(/[ \t]+\n/g, "\n").trim();

// ---------------------------------------------------------------- markdown (escaped first, so no HTML gets through)
function inline(s) {
  const codes = [];
  s = s.replace(/`([^`]+)`/g, (_, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
  s = s.replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/(^|[^\w*])\*(?!\s)([^*\n]+?)\*(?!\w)/g, "$1<em>$2</em>");
  s = s.replace(/(^|[\s(])_(?!\s)([^_\n]+?)_(?=[\s.,;:!?)]|$)/g, "$1<em>$2</em>");
  s = s.replace(/\[(\d{1,3})\]/g, '<button type="button" class="cite" data-n="$1" aria-label="Source $1">$1</button>');
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codes[+i]}</code>`);
}

const LIST_RE = /^\s*([-*+•]|\d+[.)])\s+/;
const SEP_RE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;
const isTableStart = (line, next) => /\|/.test(line) && next !== undefined && SEP_RE.test(next);
const isBlockStart = (line, next) => /^(#{1,4})\s/.test(line) || /^```/.test(line) || LIST_RE.test(line) || /^\s*>/.test(line) || isTableStart(line, next);

function cells(line) {
  return line.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map((c) => c.trim());
}

/** A small markdown subset (headings, lists, tables, quotes, code, bold, italic) with [n] markers turned into
 *  citation buttons. Everything is HTML-escaped before any markup is added. */
export function renderMarkdown(src) {
  const lines = String(src ?? "").replace(/\r\n?/g, "\n").split("\n");
  const out = [];
  const inl = (s) => inline(escapeHtml(s));
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i++; continue; }
    if (/^```/.test(line)) {
      const buf = [];
      i++;
      while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]);
      i++;
      out.push(`<pre><code>${escapeHtml(buf.join("\n"))}</code></pre>`);
      continue;
    }
    const h = line.match(/^(#{1,4})\s+(.*)$/);
    if (h) {
      const lvl = Math.min(h[1].length + 2, 6);
      out.push(`<h${lvl}>${inl(h[2])}</h${lvl}>`);
      i++;
      continue;
    }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { out.push("<hr>"); i++; continue; }
    if (isTableStart(line, lines[i + 1])) {
      const head = cells(line);
      i += 2;
      const rows = [];
      while (i < lines.length && /\|/.test(lines[i]) && lines[i].trim()) rows.push(cells(lines[i++]));
      const num = (c) => /^[\s$€£(−-]*[\d.,]+%?\)?[\s\w]*$/.test(c) && /\d/.test(c);
      out.push('<div class="table-wrap"><table><thead><tr>' + head.map((c) => `<th>${inl(c)}</th>`).join("") + "</tr></thead><tbody>"
        + rows.map((r) => "<tr>" + r.map((c) => `<td${num(c) ? ' class="num"' : ""}>${inl(c)}</td>`).join("") + "</tr>").join("")
        + "</tbody></table></div>");
      continue;
    }
    if (LIST_RE.test(line)) {
      const first = line.match(/^\s*(\d+)[.)]\s+/);
      const items = [];
      while (i < lines.length && LIST_RE.test(lines[i])) {
        let item = lines[i].replace(LIST_RE, "");
        i++;
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !LIST_RE.test(lines[i])) item += " " + lines[i++].trim();
        items.push(`<li>${inl(item)}</li>`);
      }
      out.push(first ? `<ol${first[1] !== "1" ? ` start="${first[1]}"` : ""}>${items.join("")}</ol>` : `<ul>${items.join("")}</ul>`);
      continue;
    }
    if (/^\s*>/.test(line)) {
      const buf = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) buf.push(lines[i++].replace(/^\s*>\s?/, ""));
      out.push(`<blockquote>${inl(buf.join(" "))}</blockquote>`);
      continue;
    }
    const buf = [line];
    i++;
    while (i < lines.length && lines[i].trim() && !isBlockStart(lines[i], lines[i + 1])) buf.push(lines[i++]);
    out.push(`<p>${buf.map(inl).join("<br>")}</p>`);
  }
  return out.join("");
}

// ---------------------------------------------------------------- server-sent events from a fetch() stream
/** Splits complete events off the buffer: returns {events: [{event, data}], rest}. Data is JSON. */
export function parseSSE(buffer) {
  const events = [];
  const parts = buffer.split("\n\n");
  const rest = parts.pop();
  for (const block of parts) {
    let event = "message";
    const data = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event: ")) event = line.slice(7);
      else if (line.startsWith("data: ")) data.push(line.slice(6));
    }
    if (!data.length) continue;
    let value = data.join("\n");
    try { value = JSON.parse(value); } catch { /* keep the raw text */ }
    events.push({ event, data: value });
  }
  return { events, rest };
}

// ---------------------------------------------------------------- the loupe
/** Where to place a page image inside a viewport of vw × vh so the cited block is in focus.
 *  bbox: [x0, y0, x1, y1] as fractions of the page (top-left origin); aspect: page height / width.
 *  mode "focus" magnifies the block (at most 2.2×: the page images are about 108 dpi) and centres it; mode "page" fits the whole page.
 *  Returns {scale, x, y} for `transform: translate(x, y) scale(scale)` with transform-origin 0 0 on an image
 *  drawn at the viewport's width. */
export function lensTransform(bbox, vw, vh, aspect, mode = "focus") {
  const pw = vw;
  const ph = vw * aspect;
  const fit = Math.min(1, vh / ph);
  if (mode === "page" || !bbox) {
    return { scale: fit, x: (vw - pw * fit) / 2, y: Math.max(0, (vh - ph * fit) / 2) };
  }
  const [x0, y0, x1, y1] = bbox;
  const bw = Math.max((x1 - x0) * pw, 1);
  const bh = Math.max((y1 - y0) * ph, 1);
  const scale = Math.max(fit, Math.min((vw * 0.86) / bw, (vh * 0.56) / bh, 2.2));
  const cx = ((x0 + x1) / 2) * pw * scale;
  const cy = ((y0 + y1) / 2) * ph * scale;
  const place = (size, view, centre) => (size <= view ? (view - size) / 2 : Math.min(0, Math.max(view - size, view / 2 - centre)));
  return { scale, x: place(pw * scale, vw, cx), y: place(ph * scale, vh, cy) };
}

// ---------------------------------------------------------------- small formatting helpers
export function relativeTime(iso, now = Date.now()) {
  const t = new Date(iso).getTime();
  if (Number.isNaN(t)) return "";
  const s = Math.max(0, (now - t) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 172800) return "yesterday";
  return new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
}

export const formatCost = (usd) => (usd == null ? "" : usd < 0.01 ? `$${usd.toFixed(4)}` : `$${usd.toFixed(2)}`);
export const formatSeconds = (s) => (s == null ? "" : s < 10 ? `${s.toFixed(1)} s` : `${Math.round(s)} s`);
export const newId = () => (globalThis.crypto?.randomUUID?.() ?? `${Date.now()}${Math.random()}`).replace(/[^0-9a-f]/gi, "").padEnd(32, "0").slice(0, 32).toLowerCase();

/** A document title for display: an uploaded file's name loses its underscores and any long id appended to it. */
export function displayTitle(title) {
  const raw = String(title ?? "");
  return raw.replace(/_/g, " ").replace(/[\s-]+[0-9a-f]{16,}$/i, "").replace(/\s{2,}/g, " ").trim() || raw;
}

const PATHS = { fast: "Fast search", deep: "Deep reading", "fast->deep": "Fast, then deep" };
export const pathLabel = (p) => PATHS[p] || p || "";

/** Case-insensitive match of every word of the query; earlier and word-initial matches rank higher. */
export function matchScore(text, query) {
  const t = String(text).toLowerCase();
  const words = String(query).toLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return 1;
  let score = 0;
  for (const w of words) {
    const at = t.indexOf(w);
    if (at < 0) return 0;
    score += 10 - Math.min(at, 9) + (at === 0 || /\W/.test(t[at - 1]) ? 5 : 0);
  }
  return score;
}

// ---------------------------------------------------------------- saved chats, by day
/** Chats (newest first) under the day they were last changed: Today, Yesterday, Last 7 days, Last 30 days, Older.
 *  Returns [[label, chats]] in the order given; days are the reader's own calendar days. */
export function groupByDay(items, now = Date.now()) {
  const dayOf = (t) => { const d = new Date(t); d.setHours(0, 0, 0, 0); return d.getTime(); };
  const today = dayOf(now);
  const labelOf = (iso) => {
    const t = new Date(iso).getTime();
    if (Number.isNaN(t)) return "Older";
    const days = Math.round((today - dayOf(t)) / 86400000);
    return days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? "Last 7 days" : days < 30 ? "Last 30 days" : "Older";
  };
  const groups = [];
  for (const it of items || []) {
    const label = labelOf(it.updated_at);
    if (groups.at(-1)?.[0] === label) groups.at(-1)[1].push(it);
    else groups.push([label, [it]]);
  }
  return groups;
}

// ---------------------------------------------------------------- an answer's sources and how it was found, in words
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

/** What an answer cites: how many passages, on how many pages, and how many of them were not in the pages the search
 *  read (a citation the model was never shown). `label` says it in a few words. */
export function grounding(citations) {
  const cites = uniqueCitations(citations);
  const n = cites.length;
  const pages = new Set(cites.map((c) => `${c.doc_id}|${c.page}`)).size;
  const off = cites.filter((c) => !c.in_context).length;
  const label = !n ? "No source cited" : off ? `${off} of ${plural(n, "source")} not in the pages read` : `${plural(n, "source")} · ${plural(pages, "page")}`;
  return { n, pages, off, label };
}

/** How an answer was found, as steps: [{k: step name, t: what happened, d: detail, pages: [{doc, page, cited}]}].
 *  res is /chat's result; res.scope is the documents pinned when it was asked (missing on answers saved before that
 *  was recorded). titleOf turns a document id into its title. */
export function answerTrail(res, titleOf = (id) => id) {
  const steps = [];
  const read = (res.retrieved_pages || []).map(([doc, page]) => ({ doc, page }));
  const used = [...new Set(read.map((p) => p.doc))];
  const names = (ids) => ids.map(titleOf).join(" · ");
  const scope = res.scope;
  if (scope?.length) steps.push({ k: "Scope", t: scope.length === 1 ? "Searched the pinned document" : `Searched the ${scope.length} pinned documents`, d: names(scope) });
  else if (used.length) steps.push({ k: "Scope", t: scope ? "Nothing was pinned: chose from the whole library" : "Documents it used", d: names(used) });

  const sure = (x) => (typeof x === "number" ? ` (${Math.round(x * 100)}% sure)` : "");
  const score = (g) => (typeof g?.score === "number" ? ` (score ${g.score.toFixed(2)})` : "");
  if (res.system === "A") steps.push({ k: "Method", t: "Vector search", d: "Ranked the passages that best match the question." });
  else if (res.system === "B") steps.push({ k: "Method", t: "Tree search", d: "Read the table of contents, then opened the pages it pointed to." });
  else if (res.system === "C") {
    const kind = res.route?.kind;
    const read_as = kind ? `Read as ${/^[aeiou]/i.test(kind) ? "an" : "a"} ${kind} question${sure(res.route.confidence)}` : "Routed";
    const how = res.path === "fast" ? `Ranked the best passages${res.gate ? `, then checked they were enough to answer${score(res.gate)}` : ""}.`
      : res.path === "fast->deep" ? `Ranked the best passages first. They were not enough${score(res.gate)}, so it read the pages instead.`
        : "Read the table of contents, then opened the pages it pointed to.";
    steps.push({ k: "Method", t: read_as, d: how });
  }

  if (read.length) {
    const cited = new Set(uniqueCitations(res.citations).map((c) => `${c.doc_id}|${c.page}`));
    steps.push({ k: "Read", t: read.length >= 10 ? "The first 10 pages it read" : `${plural(read.length, "page")} it read`,
      pages: read.map((p) => ({ ...p, cited: cited.has(`${p.doc}|${p.page}`) })) });
  }
  const g = grounding(res.citations);
  steps.push({ k: "Answer", t: g.label, d: g.off ? "A source outside the pages read may not say what the answer claims: check it on the page."
    : g.n ? "Every cited passage is in the pages it read. Open one to check it against the page." : "The answer cites nothing, so there is nothing to check it against." });
  return steps;
}

/** The sections a page falls in, outermost first, as their positions among their siblings ([2, 0] is the first
 *  subsection of the third section): at each level, the last section that starts on or before the page. */
export function outlinePath(sections, page) {
  const path = [];
  let level = sections || [];
  while (level.length) {
    let at = -1;
    for (let k = 0; k < level.length; k++) if ((level[k].page ?? 1) <= page) at = k;
    if (at < 0) break;
    path.push(at);
    level = level[at].nodes || [];
  }
  return path;
}

// ---------------------------------------------------------------- taking an answer elsewhere
/** An answer as Markdown for a report: its text with the [n] markers, then the numbered sources (document and page). */
export function answerMarkdown(a, titleOf = (id) => id) {
  const cites = uniqueCitations(a?.result?.citations);
  const text = String(a?.rendered || numberLiveCites(a?.content || "")).trim();
  if (!cites.length) return text;
  return `${text}\n\n**Sources**\n\n${cites.map((c, k) => `${k + 1}. ${titleOf(c.doc_id)}, page ${c.page}`).join("\n")}`;
}

/** A whole chat as a Markdown document: every answered question as a heading, its answer and its sources. */
export function chatMarkdown(title, messages, titleOf = (id) => id, when = new Date()) {
  const date = when.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
  const out = [`# ${String(title || "Chat").replace(/\s+/g, " ").trim()}`, `_Exported from CtrlAsk on ${date}. The numbers in square brackets point to the sources under each answer._`];
  for (let i = 0; i < (messages || []).length; i++) {
    if (messages[i].role !== "user" || messages[i + 1]?.role !== "assistant") continue;
    out.push(`## ${String(messages[i].content).replace(/\s+/g, " ").trim()}`, answerMarkdown(messages[i + 1], titleOf));
  }
  return `${out.join("\n\n")}\n`;
}

/** A file name from a title: lower-case words joined by hyphens. */
export const fileSlug = (title) => String(title ?? "").toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 60).replace(/-+$/, "") || "chat";
