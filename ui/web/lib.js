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
