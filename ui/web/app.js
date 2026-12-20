// CtrlAsk: the web app over the RAG API (same origin). Chat with streamed, cited answers; the loupe shows each cited
// block on its page; the reader shows a document with its contents and a search inside it; every answer says how it
// was found and can be copied or exported with its sources; library, uploads, saved chats and a command palette.
// No build step, no dependencies.
import {
  escapeHtml, numberLiveCites, uniqueCitations, stripCites, renderMarkdown, parseSSE, lensTransform,
  relativeTime, formatCost, formatSeconds, newId, pathLabel, matchScore, displayTitle,
  groupByDay, grounding, answerTrail, outlinePath, answerMarkdown, chatMarkdown, fileSlug,
} from "./lib.js";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const icon = (name, cls = "") => `<svg class="i ${cls}"><use href="#i-${name}"/></svg>`;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

const SYSTEMS = {
  C: { name: "Routed", hint: "Picks fast search or page reading per question · 97.3% right in tests" },
  A: { name: "Vector", hint: "Fastest: ranks the passages that match · 92.3% right in tests" },
  B: { name: "Tree", hint: "Reads the table of contents, then the pages · 93.8% right in tests" },
};
const STAGES = ["queued", "parsing", "indexing", "summarizing", "ready"];
const STAGE_LABEL = {
  queued: "Waiting to start", parsing: "Reading the layout and tables", indexing: "Building the search index",
  summarizing: "Summarizing each section", ready: "Ready", failed: "Could not be added",
};

const state = {
  docs: [], docMap: new Map(),
  chats: [], convId: newId(), messages: [], system: "C", pinned: [], lastPinned: new Set(),
  busy: null,        // the answer being streamed: {controller, msgIndex, text, el, t0, scope}
  failed: new Map(), // msgIndex -> error text, for questions whose answer failed
  trailOpen: new Set(),  // msgIndex of the answers whose "how it was found" is open
  outlines: new Map(),   // doc_id -> {promise, sections}: undefined while loading, null when it could not be loaded
  ev: null,          // the loupe: {msgIndex, list, idx, mode}
  confirmChat: null, renameChat: null, confirmDoc: null,
  libTab: "all", libQuery: "", libCat: "", catDoc: null,
  health: null,
  fresh: -1,         // msgIndex of the answer that has just arrived: its sources come in one by one
  unseen: false,     // an answer arrived while the tab was in the background: the tab's title says so
};

const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
  del(k) { try { localStorage.removeItem(k); } catch { /* private mode */ } },
};

/** Redraws with draw(), keeping what is typed in the field matching selector (its text, focus and selection):
 *  the lists redraw in the background while a name is being typed. */
function keepInput(selector, draw) {
  const old = $(selector);
  const draft = old && { value: old.value, focused: document.activeElement === old, start: old.selectionStart, end: old.selectionEnd };
  draw();
  const input = draft && $(selector);
  if (!input) return;
  input.value = draft.value;
  if (draft.focused) { input.focus(); input.setSelectionRange(draft.start, draft.end); }
}

// ================================================================== API
/** fetch() that throws when the response is not ok, with the API's detail as the message; opts.json is sent as a JSON body. */
async function request(path, { json, ...opts } = {}) {
  if (json) Object.assign(opts, { headers: { "Content-Type": "application/json" }, body: JSON.stringify(json) });
  const r = await fetch(path, opts);
  if (r.ok) return r;
  let detail = `${r.status} ${r.statusText}`;
  try {
    const j = await r.json();
    if (j.detail) detail = typeof j.detail === "string" ? j.detail : "The request was not accepted.";
  } catch { /* not JSON */ }
  throw Object.assign(new Error(detail), { status: r.status });
}

async function api(path, opts) {
  const r = await request(path, opts);
  return r.status === 204 ? null : r.json();
}

const docTitle = (id) => state.docMap.get(id)?.title || String(id).replace(/_/g, " ");
const pageCount = (n) => `${n || "?"} page${n === 1 ? "" : "s"}`;

/** A page image's address; w asks for a small one. It carries when the document was added, so the browser keeps the
 *  image (a document's pages never change, and one added again under the same id gets a new address). */
function pageURL(id, page, w) {
  const added = Date.parse(state.docMap.get(id)?.added);
  const params = [added ? `v=${Math.floor(added / 1000)}` : "", w ? `w=${w}` : ""].filter(Boolean).join("&");
  return `/page/${encodeURIComponent(id)}/${encodeURIComponent(page)}${params ? `?${params}` : ""}`;
}

/** A document's section tree, fetched once: {promise, sections}. sections is undefined until it arrives and null if
 *  it could not be loaded (the contents panel offers to try again). */
function loadOutline(id) {
  let o = state.outlines.get(id);
  if (!o) {
    o = { sections: undefined, promise: null, added: state.docMap.get(id)?.added };
    o.promise = api(`/documents/${encodeURIComponent(id)}/outline`).then((r) => { o.sections = r.sections || []; }, () => { o.sections = null; });
    state.outlines.set(id, o);
  }
  return o;
}

async function loadDocs() {
  try { state.docs = (await api("/documents")).map((d) => ({ ...d, title: displayTitle(d.title) })); } catch { return; }
  state.docMap = new Map(state.docs.map((d) => [d.doc_id, d]));
  state.pinned = state.pinned.filter((id) => state.docMap.has(id));
  for (const [id, o] of state.outlines) if (state.docMap.get(id)?.added !== o.added) state.outlines.delete(id);   // removed, or added again under the same id
  renderLibCount();
  renderScope();   // also redraws the first screen, which lists documents
  if (!$("#library").hidden) renderLibrary();
}

/** The API's health, every 10 seconds; every 3 while it is not answering. A notice shows after two misses in a row
 *  (a restart takes a few seconds) and says when it is back, and the library and chats are fetched again then. */
const link = { fails: 0, notice: null };
async function pollHealth() {
  try {
    const h = await api("/health");
    const changed = state.health && h.documents !== state.health.documents;
    const wasDown = link.fails >= 2;
    state.health = h;
    link.fails = 0;
    renderSpend();
    if (changed || wasDown) loadDocs();
    if (wasDown) loadChats();
    if (link.notice) {
      link.notice.update({ kind: "info", icon: "check", title: "Connected again", body: "" });
      link.notice.dismissLater(2600);
      link.notice = null;
    }
  } catch {
    link.fails++;
    if (link.fails >= 2 && !link.notice) {
      link.notice = toast({ kind: "error", title: "The API is not answering", body: "Trying again every few seconds. What you typed stays in the box.", persistent: true });
    }
  }
}
function watchHealth() {
  setTimeout(async () => { await pollHealth(); watchHealth(); }, link.fails ? 3000 : 10000);
}

async function loadChats() {
  try { state.chats = await api("/conversations?limit=60"); } catch { state.chats = []; }
  renderChats();
  renderTitle();
}

// ================================================================== rendering: sidebar
function renderChats() {
  const row = (c) => {
    const name = escapeHtml(c.title);
    if (c.conv_id === state.renameChat) {
      return `<li class="chat-item is-renaming"><form class="chat-rename" data-id="${c.conv_id}">
        <input class="chat-name" type="text" value="${name}" maxlength="80" aria-label="Name this chat" autocomplete="off" spellcheck="false" enterkeyhint="done">
      </form></li>`;
    }
    if (c.conv_id === state.confirmChat) {
      return `<li class="chat-item"><div class="chat-confirm"><span>Delete this chat?</span>
        <button type="button" class="mini-btn ghost" data-act="chat-cancel">Cancel</button>
        <button type="button" class="mini-btn danger" data-act="chat-delete" data-id="${c.conv_id}">Delete</button></div></li>`;
    }
    const asked = Math.ceil(c.messages / 2);
    return `<li class="chat-item"${c.conv_id === state.convId ? ' aria-current="true"' : ""}>
      <button type="button" class="chat-open" data-act="chat-open" data-id="${c.conv_id}">
        <span class="t">${escapeHtml(c.title)}</span><span class="m">${relativeTime(c.updated_at)} · ${asked} question${asked === 1 ? "" : "s"}</span>
      </button>
      <span class="chat-acts">
        <button type="button" class="chat-act" data-act="chat-rename" data-id="${c.conv_id}" aria-label="Rename “${name}”" title="Rename">${icon("pencil")}</button>
        <button type="button" class="chat-act del" data-act="chat-ask-delete" data-id="${c.conv_id}" aria-label="Delete “${name}”" title="Delete">${icon("trash")}</button>
      </span>
    </li>`;
  };
  const html = groupByDay(state.chats).map(([day, chats]) => `<li class="chat-group eyebrow on-ink" role="presentation">${day}</li>${chats.map(row).join("")}`).join("");
  $("#chat-empty").hidden = state.chats.length > 0;
  keepInput(".chat-name", () => { $("#chat-list").innerHTML = html; });   // the list reloads after every answer
}

function renderLibCount() {
  const pages = state.docs.reduce((s, d) => s + (d.num_pages || 0), 0);
  $("#lib-count").textContent = `${state.docs.length} documents · ${pages >= 10000 ? `${(pages / 1000).toFixed(1)}k` : pages.toLocaleString("en-US")} pages`;
}

function renderSpend() {
  const h = state.health;
  if (!h) return;
  const frac = h.spend_cap_usd ? Math.min(1, h.spent_usd / h.spend_cap_usd) : 0;
  $("#spend-text").textContent = `$${h.spent_usd.toFixed(2)} of $${Math.round(h.spend_cap_usd)}`;
  $("#spend-fill").style.transform = `scaleX(${frac})`;
  $("#spend").classList.toggle("warn", frac > 0.95);
}

const chatName = () => state.chats.find((c) => c.conv_id === state.convId)?.title || state.messages.find((m) => m.role === "user")?.content || "New chat";

function renderTitle() {
  const title = chatName();
  const asked = completePairs(state.messages).length / 2;
  $("#chat-title").textContent = title;
  $("#chat-export").hidden = !asked;
  const base = title === "New chat" ? "CtrlAsk · answers with their sources" : `${title} · CtrlAsk`;
  // a deep read takes half a minute: the tab says what is happening, and that the answer is in, while it is elsewhere
  document.title = state.busy ? `Answering… · ${base}` : state.unseen ? `Answer ready · ${base}` : base;
}

// ================================================================== rendering: composer
function renderScope() {
  const fresh = state.pinned.filter((id) => !state.lastPinned.has(id));
  state.lastPinned = new Set(state.pinned);
  const chips = state.pinned.map((id) => {
    const t = escapeHtml(docTitle(id));
    return `<span class="chip${fresh.includes(id) ? "" : " still"}"><button type="button" class="label" data-act="view-doc" data-id="${id}" title="View ${t}">${t}</button>
      <button type="button" class="x" data-act="unpin" data-id="${id}" aria-label="Stop asking about ${t}">${icon("x")}</button></span>`;
  });
  if (!chips.length) chips.push(`<span class="scope-note">${state.docs.length ? `All ${state.docs.length} documents` : "All documents"}</span>`);
  chips.push(`<button type="button" class="scope-add" data-act="add-doc" aria-label="Pin a document">${icon("plus")}<span>${state.pinned.length ? "" : "Pin a document"}</span></button>`);
  $("#scope").innerHTML = chips.join("");
  syncReaderPin();
  setPlaceholder();
  if (!state.messages.length && !state.busy) renderThread();   // the first screen follows what is pinned
}

function setPlaceholder() {
  const n = state.pinned.length;
  const narrow = $("#question").clientWidth < 520;
  $("#question").placeholder = n === 1 && !narrow ? `Ask about ${docTitle(state.pinned[0])}…`
    : n > 1 && !narrow ? `Ask about these ${n} documents…`
      : "Ask a question…";
}

function setSystem(s, persist = true) {
  state.system = SYSTEMS[s] ? s : "C";
  $("#system").style.setProperty("--i", Object.keys(SYSTEMS).indexOf(state.system));
  $(`#system input[value="${state.system}"]`).checked = true;
  if (persist) store.set("folio.system", state.system);
}

function setBusy(on) {
  const send = $("#send");
  send.classList.toggle("is-busy", on);
  send.setAttribute("aria-label", on ? "Stop the answer" : "Ask");
  send.title = on ? "Stop the answer (esc)" : "Ask (↵)";
  if (on) send.classList.remove("is-armed");
  syncSend();
  renderTitle();
}
function syncSend() {
  $("#send").disabled = !state.busy && !$("#question").value.trim();
}

function pin(id) {
  if (!state.docMap.has(id) || state.pinned.includes(id)) return;
  state.pinned = [...state.pinned, id];
  renderScope();
}
function unpin(id) {
  state.pinned = state.pinned.filter((x) => x !== id);
  renderScope();
}
function togglePin(id) { (state.pinned.includes(id) ? unpin : pin)(id); }

// ================================================================== rendering: thread
// Questions that suit most kinds of document: a report, a contract, a manual, a policy or a paper.
const STARTERS = [
  "What is this document about, and who is it for?",
  "What are its five most important points?",
  "What are the key requirements or rules in it?",
  "Which figures and dates matter most in it?",
];

/** The first screen suggests a question about each of up to four documents in the library: the newest uploads,
 *  then a built-in one, never two whose titles start with the same word (two parts of one set, or two editions of one report). */
function heroHTML() {
  const seen = new Set();
  const distinct = (docs) => docs.filter((d) => {
    const k = d.title.split(/[\s_–-]+/)[0].toLowerCase();
    return !seen.has(k) && seen.add(k);
  });
  const mine = distinct(state.docs.filter((d) => d.removable));
  const builtIn = distinct(state.docs.filter((d) => !d.removable));
  const picks = [...mine.slice(0, builtIn.length ? 3 : 4), ...builtIn].slice(0, 4);
  return `<section class="hero">
    <h2>Every answer,<br><em>with its source.</em></h2>
    <div class="suggestions">${picks.map((d, i) => `
      <button type="button" class="suggestion" data-act="suggest" data-q="${escapeHtml(STARTERS[i])}" data-pin="${d.doc_id}">
        ${coverHTML(d.doc_id)}
        <span class="doc">${escapeHtml(d.num_pages ? `${d.title} · ${pageCount(d.num_pages)}` : d.title)}</span><span class="q">${escapeHtml(STARTERS[i])}</span>
      </button>`).join("")}
    </div>
  </section>`;
}

/** A document's first page, small: its cover in a list or on a card (the plain icon shows until it loads, or if it never does). */
const coverHTML = (id, w = 120) => `<span class="cover" aria-hidden="true">${icon("file")}<img src="${pageURL(id, 1, w)}" alt="" loading="lazy" decoding="async"></span>`;

const MANY_STARTERS = [
  "Summarise each of these documents in two or three sentences.",
  "What do these documents have in common, and where do they differ?",
  "Which figures, dates or deadlines appear in more than one of them?",
];
const startersHTML = (list) => `<div class="brief-asks">${list.map((text) => `<button type="button" class="ask-line" data-act="starter" data-q="${escapeHtml(text)}">${escapeHtml(text)}</button>`).join("")}</div>`;

/** The first screen once something is pinned: what the document is, what is inside it (its top sections open the
 *  reader there) and questions to start with. With several pinned, the documents and questions that span them. */
function briefHTML() {
  const docs = state.pinned.map((id) => state.docMap.get(id)).filter(Boolean);
  if (docs.length !== 1) {
    return `<section class="brief">
      <div class="eyebrow">Asking across</div>
      <h2>${docs.length} documents, <em>one question.</em></h2>
      <ul class="brief-docs">${docs.map((d) => `<li><button type="button" data-act="read-page" data-doc="${d.doc_id}" data-page="1">${coverHTML(d.doc_id)}
        <span class="t">${escapeHtml(d.title)}</span><span class="m">${pageCount(d.num_pages)}</span></button></li>`).join("")}</ul>
      <div class="eyebrow">Start with</div>${startersHTML(MANY_STARTERS)}
    </section>`;
  }
  const d = docs[0];
  const o = loadOutline(d.doc_id);
  if (o.sections === undefined && !o.waited) {   // draw again when the sections arrive, if this is still the screen
    o.waited = true;
    o.promise.then(() => { if (!state.messages.length && !state.busy && state.pinned.length === 1 && state.pinned[0] === d.doc_id) renderThread(); });
  }
  const all = o.sections || [];
  const top = all.filter((sec) => sec.title !== "Front matter").slice(0, 5);
  const inside = o.sections === undefined ? `<div class="brief-wait" aria-hidden="true"><i></i><i></i><i></i><i></i></div>`
    : top.length > 1 ? `<ol class="brief-sections">${top.map((sec) => `<li><button type="button" data-act="read-page" data-doc="${d.doc_id}" data-page="${Number(sec.page) || 1}">
        <span class="t">${escapeHtml(sec.title)}</span><span class="p">${Number(sec.page) || 1}</span></button></li>`).join("")}</ol>
      <button type="button" class="link-btn" data-act="open-contents" data-doc="${d.doc_id}">${all.length > top.length ? `All ${all.length} sections` : "Open the contents"}${icon("right")}</button>`
      : `<p class="brief-none">This document has no headings to list. <button type="button" class="link-btn" data-act="read-page" data-doc="${d.doc_id}" data-page="1">Read it${icon("right")}</button></p>`;
  const facts = [pageCount(d.num_pages), d.removable ? "Uploaded" : "Built-in", d.category].filter(Boolean).join(" · ");
  return `<section class="brief">
    <header class="brief-head">
      <button type="button" class="brief-cover" data-act="read-page" data-doc="${d.doc_id}" data-page="1" aria-label="Read ${escapeHtml(d.title)}">${coverHTML(d.doc_id, 240)}</button>
      <div class="brief-titles">
        <div class="eyebrow">Asking about</div>
        <h2>${escapeHtml(d.title)}</h2>
        <p class="brief-meta">${escapeHtml(facts)}</p>
      </div>
    </header>
    ${d.description ? `<p class="brief-desc">${escapeHtml(d.description)}</p>` : ""}
    <div class="brief-grid">
      <div><div class="eyebrow">Inside</div>${inside}</div>
      <div><div class="eyebrow">Start with</div>${startersHTML(STARTERS)}</div>
    </div>
  </section>`;
}

/** A cited block's place on a small page image: a rectangle over it. */
function markHTML(bbox) {
  if (!Array.isArray(bbox) || bbox.length !== 4) return "";
  const [x0, y0, x1, y1] = bbox.map((x) => Math.min(1, Math.max(0, Number(x) || 0)) * 100);
  return `<i style="left:${x0.toFixed(1)}%;top:${y0.toFixed(1)}%;width:${Math.max(x1 - x0, 8).toFixed(1)}%;height:${Math.max(y1 - y0, 4).toFixed(1)}%"></i>`;
}

function answerHTML(a, question, msgIndex) {
  const res = a.result || {};
  const cites = uniqueCitations(res.citations);
  const body = renderMarkdown(a.rendered || numberLiveCites(a.content || ""));
  const sources = cites.length ? `<div class="sources" aria-label="Sources">${cites.map((c, k) => `
    <button type="button" class="source" data-n="${k + 1}">
      <span class="mini" aria-hidden="true"><img src="${pageURL(c.doc_id, c.page, 120)}" alt="" loading="lazy" decoding="async">${markHTML(c.bbox)}</span>
      <span class="n">${k + 1}</span>
      <span class="d">${escapeHtml(docTitle(c.doc_id))}</span>
      <span class="p">PAGE ${Number(c.page)}${c.in_context ? "" : ' · <span class="warn">NOT IN CONTEXT</span>'}</span>
      <span class="s">${escapeHtml(sourceSnippet(c))}</span>
    </button>`).join("")}</div>` : "";
  const deep = res.path && res.path !== "fast";
  const g = grounding(res.citations);
  const checked = g.off ? "A cited passage was not in the pages the search read" : g.n ? "Every cited passage is in the pages the search read" : "This answer cites no passage";
  const open = state.trailOpen.has(msgIndex);
  const meta = res.path ? `<div class="meta">
      <span class="ground${g.off ? " warn" : g.n ? " ok" : ""}" title="${checked}">${icon(g.off ? "alert" : g.n ? "verified" : "file")}${g.label}</span>
      <button type="button" class="path${deep ? " deep" : ""}" data-act="trail" aria-expanded="${open}" title="How this answer was found"><i></i>${escapeHtml([SYSTEMS[res.system]?.name, pathLabel(res.path)].filter(Boolean).join(" · "))}${icon("down")}</button>
      <span>${formatSeconds(res.latency)}</span><span>${formatCost(res.cost)}</span>
      <span class="meta-acts">
        <button type="button" class="meta-btn" data-act="copy-menu" aria-haspopup="menu" aria-expanded="false">${icon("copy")}<span>Copy</span></button>
        <button type="button" class="meta-btn" data-act="again-menu" aria-haspopup="menu" aria-expanded="false">${icon("retry")}<span>Ask again</span></button>
      </span>
    </div>` : "";
  const sq = res.standalone_question;
  const searched = sq && norm(sq) !== norm(question) ? `<div class="searched">Searched as <b>${escapeHtml(sq)}</b></div>` : "";
  return `<div class="answer">${body}</div>${sources}${meta}${open ? trailHTML(res) : ""}${searched}`;
}

/** How the answer was found, step by step; the pages it read open in the reader. */
function trailHTML(res) {
  const pagesHTML = (pages) => {
    const byDoc = new Map();
    for (const pg of pages) byDoc.set(pg.doc, [...(byDoc.get(pg.doc) || []), pg]);
    return `<div class="pages">${[...byDoc].map(([doc, list]) => `${byDoc.size > 1 ? `<span class="of">${escapeHtml(docTitle(doc))}</span>` : ""}${list.map((pg) =>
      `<button type="button" class="page-chip${pg.cited ? " cited" : ""}" data-act="read-page" data-doc="${escapeHtml(doc)}" data-page="${Number(pg.page) || 1}" title="${pg.cited ? "Cited in the answer" : "Read, not cited"}">p. ${Number(pg.page) || 1}</button>`).join("")}`).join("")}</div>`;
  };
  return `<ol class="trail" aria-label="How this answer was found">${answerTrail(res, docTitle).map((step) => `<li><span class="k">${step.k}</span>
    <div class="v"><b>${escapeHtml(step.t)}</b>${step.d ? `<span>${escapeHtml(step.d)}</span>` : ""}${step.pages ? pagesHTML(step.pages) : ""}</div></li>`).join("")}</ol>`;
}

function toggleTrail(article, btn) {
  const i = Number(article.dataset.msg);
  const res = state.messages[i]?.result;
  if (!res) return;
  const open = !state.trailOpen.has(i);
  state.trailOpen[open ? "add" : "delete"](i);
  btn.setAttribute("aria-expanded", String(open));
  $(".trail", article)?.remove();
  if (open) $(".meta", article).insertAdjacentHTML("afterend", trailHTML(res));
}

function errorHTML(text) {
  return `<div class="error-card" role="alert">${icon("alert")}<div class="body"><div>${escapeHtml(text)}</div>
    <div class="acts"><button type="button" class="btn-soft" data-act="retry">${icon("retry")}<span>Try again</span></button></div></div></div>`;
}

/** How many questions of which chat are on screen: the thread is redrawn whole (an answer arrives, a trail opens),
 *  and only the questions that were not there before rise into place, so the rest does not flicker. */
const drawn = { conv: null, count: 0 };

function renderThread() {
  const inner = $("#thread-inner");
  if (!state.messages.length) {
    inner.innerHTML = state.pinned.some((id) => state.docMap.has(id)) ? briefHTML() : heroHTML();
    Object.assign(drawn, { conv: state.convId, count: 0 });
    renderTitle();
    syncLatest();
    return;
  }
  const seen = drawn.conv === state.convId ? drawn.count : 0;
  const out = [];
  let k = 0;
  state.messages.forEach((m, i) => {
    if (m.role !== "user") return;
    const a = state.messages[i + 1]?.role === "assistant" ? state.messages[i + 1] : null;
    const pending = !a && state.busy?.msgIndex === i;
    const fail = !a && !pending ? state.failed.get(i) : null;
    const cls = `${k++ >= seen ? " is-new" : ""}${a && state.fresh === i + 1 ? " is-fresh" : ""}`;
    out.push(`<article class="exchange${cls}" data-msg="${a ? i + 1 : i}" data-q="${i}">
      <h2 class="question">${escapeHtml(m.content)}</h2>
      ${a ? answerHTML(a, m.content, i + 1) : pending ? liveHTML() : fail ? errorHTML(fail) : ""}
    </article>`);
  });
  Object.assign(drawn, { conv: state.convId, count: k });
  state.fresh = -1;
  inner.innerHTML = out.join("");
  if (state.busy) {
    state.busy.el = $(`article[data-q="${state.busy.msgIndex}"]`);
    paintLive();
  }
  renderTitle();
  markActive();
  syncLatest();
}

function liveHTML() {
  return `<div class="status" role="status"><span class="steps"><b class="on"></b><b></b><b></b></span><span class="label"></span><span class="elapsed" aria-hidden="true"></span></div>
    <div class="answer streaming" hidden></div>`;
}

// ================================================================== asking
function completePairs(messages) {
  const out = [];
  for (let i = 0; i < messages.length; i++) {
    if (messages[i].role === "user" && messages[i + 1]?.role === "assistant") out.push(messages[i], messages[i + 1]);
  }
  return out;
}

const PHASES = {
  start: [1, () => (state.pinned.length ? "Searching the pinned documents" : "Choosing the document and searching it")],
  fast: [2, () => "Ranking the best passages"],
  deep: [2, () => "Reading the table of contents, then the pages"],
  "fast->deep": [2, () => "Not enough there, reading the pages instead"],
  write: [3, () => "Writing the answer"],
};

function paintLive() {
  const b = state.busy;
  if (!b?.el) return;
  const [step, label] = PHASES[b.phase || "start"];
  $$(".status .steps b", b.el).forEach((s, k) => s.classList.toggle("on", k < step));
  const l = $(".status .label", b.el);
  if (l) l.textContent = label();
  const waited = Math.floor((Date.now() - b.t0) / 1000);   // a deep read takes half a minute: show that it is moving
  const el = $(".status .elapsed", b.el);
  if (el) el.textContent = waited >= 3 ? `${waited} s` : "";
  const ans = $(".answer", b.el);
  if (ans && b.text) {
    ans.hidden = false;
    ans.innerHTML = renderMarkdown(numberLiveCites(b.text));
  }
}

let frame = 0;
function onToken(t) {
  const b = state.busy;
  if (!b) return;
  if (!b.text) b.phase = "write";
  b.text += t;
  if (frame) return;
  frame = requestAnimationFrame(() => {
    frame = 0;
    paintLive();
    if (stick) thread().scrollTop = thread().scrollHeight;
  });
}

async function ask(question, { keepFailed = false } = {}) {
  question = question.trim();
  if (!question || state.busy) return;
  if (!keepFailed) state.failed.clear();
  state.messages = completePairs(state.messages);
  const history = state.messages.map((m) => ({ role: m.role, content: m.content }));
  state.messages.push({ role: "user", content: question });
  const msgIndex = state.messages.length - 1;
  const controller = new AbortController();
  state.busy = { controller, msgIndex, text: "", phase: "start", el: null, t0: Date.now(), scope: [...state.pinned] };
  const ticking = setInterval(paintLive, 1000);
  closeMenu(false);
  closeEvidence();
  renderThread();
  setBusy(true);
  state.busy.el?.scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "start" });
  stick = true;
  try {
    const r = await request("/chat", {
      method: "POST", signal: controller.signal,
      json: { question, history, doc_filter: state.pinned.length ? state.pinned : null, system: state.system },
    });
    const reader = r.body.getReader();
    const dec = new TextDecoder();
    let buf = "", result = null, error = null;
    for (; ;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const parsed = parseSSE(buf);
      buf = parsed.rest;
      for (const ev of parsed.events) {
        if (ev.event === "route" && state.busy) { state.busy.phase = ev.data; paintLive(); }
        else if (ev.event === "token") onToken(ev.data);
        else if (ev.event === "result") result = ev.data;
        else if (ev.event === "error") error = String(ev.data);
      }
    }
    if (error) throw new Error(error);
    if (!result) throw new Error("The answer stopped before it was complete.");
    finish(result);
  } catch (e) {
    if (e.name === "AbortError") return;
    fail(friendlyError(e.message || String(e)));
  } finally {
    clearInterval(ticking);
    if (state.busy?.controller === controller) state.busy = null;
    setBusy(false);
  }
}

function finish(res) {
  const i = state.busy.msgIndex;
  res.scope = state.busy.scope;   // what was pinned when it was asked: the trail says where it searched
  state.busy = null;
  state.messages.splice(i + 1, 0, { role: "assistant", content: res.answer, rendered: res.rendered, result: res });
  state.fresh = i + 1;
  if (document.hidden) state.unseen = true;
  renderThread();
  $("#announcer").textContent = "Answer ready.";
  saveChat();
}

function fail(text) {
  const i = state.busy.msgIndex;
  state.busy = null;
  state.failed.set(i, text);
  renderThread();
}

function stopAnswer(silent = false) {
  const b = state.busy;
  if (!b) return;
  b.controller.abort();
  state.busy = null;
  const q = state.messages[b.msgIndex]?.content || "";
  state.messages.splice(b.msgIndex, 1);
  renderThread();
  setBusy(false);
  if (!silent) {
    $("#question").value = q;
    autosize();
    syncSend();
    saveDraft();
    toast({ title: "Stopped", body: "Your question is back in the box." });
  }
}

function retry(article) {
  const qi = Number(article.dataset.q);
  const q = state.messages[qi]?.content;
  if (!q) return;
  state.failed.delete(qi);
  state.messages.splice(qi, 1);
  ask(q, { keepFailed: true });
}

function friendlyError(msg) {
  if (/SpendCapExceeded|spend cap/i.test(msg)) return "The spending limit set for this app has been reached. Raise SPEND_CAP_USD in .env, restart the API, then try again.";
  if (/LLMUnavailable|ANTHROPIC_API_KEY/.test(msg)) return "The language model is not available: set ANTHROPIC_API_KEY in .env and restart the API.";
  if (/\b429\b|rate.?limit/i.test(msg)) return "The model service is busy right now. Wait a few seconds and try again.";
  if (/tree search failed/i.test(msg)) return "Reading the pages failed for a moment. Try again.";
  if (/Failed to fetch|NetworkError|Load failed/i.test(msg)) return "The app lost contact with the API. Check that it is running, then try again.";
  return msg;
}

async function saveChat() {
  const messages = completePairs(state.messages);
  if (!messages.length) return;
  try {
    await api(`/conversations/${state.convId}`, { method: "PUT", json: { messages, system: state.system, doc_ids: state.pinned } });
    loadChats();
  } catch (e) {
    toast({ kind: "error", title: "This chat could not be saved", body: e.message });
  }
}

// ================================================================== a suggested question waits in the box
const warmed = new Map();   // doc_id -> a promise that the brief has what it shows: the contents and a larger cover

/** Fetches what a document's brief shows before it is chosen: a card under the pointer or the focus is likely to be. */
function warmBrief(id) {
  if (!id || !state.docMap.has(id)) return Promise.resolve();
  if (!warmed.has(id)) {
    const cover = new Image();
    cover.src = pageURL(id, 1, 240);
    warmed.set(id, Promise.all([loadOutline(id).promise, cover.decode().catch(() => { })]));
  }
  return warmed.get(id);
}

/** A suggestion goes into the box instead of being asked, to be read, changed, then sent. A card also pins its
 *  document, so the first screen becomes that document's brief, the card's cover moving into its place. Anything
 *  typed before comes back with Undo. */
async function offer(question, { pin: id, from } = {}) {
  if (state.busy) return;
  const ta = $("#question");
  const before = { text: ta.value, pinned: [...state.pinned] };
  const swap = Boolean(id) && state.docMap.has(id) && !(state.pinned.length === 1 && state.pinned[0] === id);
  const show = () => { state.pinned = [id]; renderScope(); };
  if (swap && document.startViewTransition && !reduceMotion() && !document.hidden) {
    const ready = warmBrief(id);
    $(".cover", from)?.classList.add("is-moving");
    document.documentElement.classList.add("vt-brief");
    const vt = document.startViewTransition(async () => { await Promise.race([ready, sleep(350)]); show(); });
    vt.finished.finally(() => document.documentElement.classList.remove("vt-brief"));
    await vt.updateCallbackDone.catch(() => { });
  } else if (swap) show();
  putQuestion(question);
  $("#announcer").textContent = "The question is in the box. Press Enter to ask it.";
  const typed = before.text.trim();
  if (typed && typed !== question) {
    toast({
      title: "Replaced what you typed", body: typed.length > 60 ? `“${typed.slice(0, 58)}…”` : `“${typed}”`, icon: "retry",
      action: {
        label: "Undo", run: () => {
          if (swap) { state.pinned = before.pinned.filter((x) => state.docMap.has(x)); renderScope(); }
          putQuestion(before.text, { animate: false });
        },
      },
    });
  }
}

const typer = { frame: 0, finish: null };

/** Writes a question into the box, quickly, letter by letter (at once with reduced motion), and leaves the caret at
 *  its end with the send button calling. A key pressed meanwhile finishes the writing first. */
function putQuestion(text, { animate = true } = {}) {
  const ta = $("#question");
  cancelAnimationFrame(typer.frame);
  ta.focus({ preventScroll: true });
  const done = () => {
    typer.frame = 0;
    typer.finish = null;
    ta.value = text;
    autosize();
    syncSend();
    ta.setSelectionRange(text.length, text.length);
    ta.scrollTop = ta.scrollHeight;
    saveDraft();
    if (animate) armSend();
  };
  if (!animate || reduceMotion()) { done(); return; }
  const t0 = performance.now();
  const ms = Math.min(520, 180 + text.length * 5);
  const step = (now) => {
    const k = Math.min(1, (now - t0) / ms);
    if (k >= 1) { done(); return; }
    ta.value = text.slice(0, Math.round(text.length * (1 - (1 - k) ** 2)));   // ease-out: most of it lands at once
    autosize();
    typer.frame = requestAnimationFrame(step);
  };
  typer.finish = done;
  ta.value = "";
  typer.frame = requestAnimationFrame(step);
}

/** The send button calls once, with a brass ring: the question is ready, and nothing is sent until it is pressed. */
function armSend() {
  const s = $("#send");
  s.classList.remove("is-armed");
  void s.offsetWidth;
  s.classList.add("is-armed");
  clearTimeout(armSend.timer);
  armSend.timer = setTimeout(() => s.classList.remove("is-armed"), 2400);
}

// A question typed in a new chat survives a reload, with what was pinned for it; sending it, or starting over, clears it.
const DRAFT = "folio.draft";
function saveDraft() {
  const text = $("#question").value;
  if (text.trim() && !state.messages.length) store.set(DRAFT, JSON.stringify({ text, pinned: state.pinned }));
  else store.del(DRAFT);
}
function restoreDraft() {
  let d = null;
  try { d = JSON.parse(store.get(DRAFT) || "null"); } catch { /* not ours */ }
  const ta = $("#question");
  if (typeof d?.text !== "string" || !d.text.trim() || state.messages.length || ta.value) return;
  const pins = (Array.isArray(d.pinned) ? d.pinned : []).filter((id) => state.docMap.has(id));
  if (pins.length && !state.pinned.length) { state.pinned = pins; renderScope(); }
  ta.value = d.text;
  autosize();
  syncSend();
}

// ================================================================== chats
function showChat(id, messages = [], pinned = []) {
  state.convId = id;
  state.messages = messages;
  state.pinned = pinned;
  state.lastPinned = new Set(pinned);
  state.failed.clear();
  state.trailOpen.clear();
  closeMenu(false);
  hidePeek();         // nothing about the previous chat's sources stays on screen:
  closeEvidence();    // the loupe,
  closeReader();      // the document reader beside the chat (its highlight belongs to the old answers)
  renderScope();
  renderThread();
  renderChats();
  closeNav();
}

/** A fresh start: no messages, pins, open sources or half-typed question, and the search mode the user chose
 *  (an opened chat may have switched it for itself without saving that). */
function newChat() {
  if (state.busy) stopAnswer(true);
  setSystem(store.get("folio.system") || "C", false);
  showChat(newId());
  const q = $("#question");
  cancelAnimationFrame(typer.frame);
  q.value = "";
  autosize();
  syncSend();
  saveDraft();
  thread().scrollTop = 0;
  q.focus();
}

async function openChat(id) {
  if (id === state.convId && state.messages.length) { closeNav(); return; }
  if (state.busy) stopAnswer(true);
  try {
    const c = await api(`/conversations/${id}`);
    setSystem(c.system, false);
    showChat(id, c.messages || [], (c.doc_ids || []).filter((d) => state.docMap.has(d)));
    thread().scrollTop = thread().scrollHeight;
  } catch (e) {
    toast({ kind: "error", title: "That chat could not be opened", body: e.status === 404 ? "It may have been deleted in another window." : e.message });
    loadChats();
  }
}

function startRename(id) {
  if (!state.chats.some((c) => c.conv_id === id)) return;
  state.confirmChat = null;
  state.renameChat = id;
  renderChats();
  const input = $(".chat-name");
  input?.focus();
  input?.select();
}

/** Ends renaming. keep: save the typed name (an empty or unchanged one is dropped); refocus: back to the chat's row. */
async function finishRename(keep, refocus = false) {
  const id = state.renameChat;
  if (!id) return;
  const typed = ($(".chat-name")?.value || "").replace(/\s+/g, " ").trim();
  state.renameChat = null;
  const c = state.chats.find((x) => x.conv_id === id);
  const old = c?.title;
  const changed = Boolean(keep && c && typed && typed !== old);
  if (changed) c.title = typed;
  renderChats();
  renderTitle();
  if (refocus) $(`.chat-open[data-id="${id}"]`)?.focus();
  if (!changed) return;
  try {
    await api(`/conversations/${id}`, { method: "PATCH", json: { title: typed } });
  } catch (e) {
    c.title = old;
    renderChats();
    renderTitle();
    toast({ kind: "error", title: "The chat was not renamed", body: e.status === 404 ? "It may have been deleted in another window." : e.message });
  }
}

async function deleteChat(id) {
  try {
    await api(`/conversations/${id}`, { method: "DELETE" });
  } catch (e) {
    if (e.status !== 404) { toast({ kind: "error", title: "The chat could not be deleted", body: e.message }); return; }
  }
  state.confirmChat = null;
  if (id === state.convId) newChat();
  await loadChats();
  toast({ title: "Chat deleted" });
}

// ================================================================== the loupe
const lensState = { pulse: 0, hoverTimer: 0 };

function openEvidence(msgIndex, n) {
  const list = uniqueCitations(state.messages[msgIndex]?.result?.citations);
  if (!list.length) return;
  hidePeek();
  const mode = state.ev?.mode || "focus";
  state.ev = { msgIndex, list, idx: Math.min(Math.max(n - 1, 0), list.length - 1), mode };
  const app = $("#app");
  app.dataset.evidence = "open";
  $("#evidence").setAttribute("aria-hidden", "false");
  showSource();
}

function closeEvidence() {
  if (!state.ev) return;
  state.ev = null;
  const app = $("#app");
  app.dataset.evidence = "closing";
  $("#evidence").setAttribute("aria-hidden", "true");
  setTimeout(() => { if (!state.ev) app.dataset.evidence = "closed"; }, 300);
  markActive();
}

function stepEvidence(d) {
  if (!state.ev) return;
  const k = state.ev.idx + d;
  if (k < 0 || k >= state.ev.list.length) return;
  state.ev.idx = k;
  showSource();
}

function showSource() {
  const { list, idx } = state.ev;
  const c = list[idx];
  $("#ev-count").textContent = `Source ${idx + 1} of ${list.length}`;
  $("#ev-title").textContent = docTitle(c.doc_id);
  $("#ev-sub").textContent = `PAGE ${c.page}`;
  $("#ev-dots").innerHTML = list.map((_, k) => `<button type="button" class="ev-dot" role="tab" data-k="${k}" aria-selected="${k === idx}" aria-label="Source ${k + 1}"></button>`).join("");
  $("#ev-dots [aria-selected='true']")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  $("#ev-prev").disabled = idx === 0;
  $("#ev-next").disabled = idx === list.length - 1;
  const sentence = stripCites(String(c.sentence || "").replace(/\*\*/g, ""));
  $("#ev-quote").innerHTML = `${c.in_context ? "" : `<div class="flag">${icon("alert")}This block was not in the evidence the model was given.</div>`}
    ${sentence ? `<span class="eyebrow on-ink label">This passage supports</span><blockquote>${escapeHtml(sentence)}</blockquote>` : ""}`;
  syncModeButton();
  markActive();

  const img = $("#ev-img");
  const stage = $("#ev-stage");
  const url = pageURL(c.doc_id, c.page);
  if (img.dataset.src === url && img.complete && img.naturalWidth) {
    layoutLens(true);
    pulseLens();
    return;
  }
  img.dataset.src = url;
  stage.classList.add("is-swapping");
  $("#ev-loading").classList.add("on");
  const next = new Image();
  next.onload = () => {
    if (img.dataset.src !== url) return;
    img.src = url;
    img.alt = `Page ${c.page} of ${docTitle(c.doc_id)}`;
    const ready = () => {
      layoutLens(false);
      $("#ev-loading").classList.remove("on");
      requestAnimationFrame(() => { stage.classList.remove("is-swapping"); pulseLens(); });
    };
    img.decode().then(ready, ready);
  };
  next.onerror = () => {
    if (img.dataset.src !== url) return;
    $("#ev-loading").classList.remove("on");
    stage.classList.remove("is-swapping");
    toast({ kind: "error", title: "The page image is not available", body: `${docTitle(c.doc_id)}, page ${c.page}` });
  };
  next.src = url;
}

function layoutLens(animate) {
  if (!state.ev) return;
  const c = state.ev.list[state.ev.idx];
  const vp = $("#ev-viewport");
  const img = $("#ev-img");
  const stage = $("#ev-stage");
  const lens = $("#lens");
  if (!img.naturalWidth) return;
  const bbox = Array.isArray(c.bbox) && c.bbox.length === 4 ? c.bbox : null;
  const t = lensTransform(bbox, vp.clientWidth, vp.clientHeight, img.naturalHeight / img.naturalWidth, state.ev.mode);
  const instant = !animate || reduceMotion();
  if (instant) { stage.style.transition = "none"; lens.style.transition = "none"; }
  stage.style.transform = `translate(${t.x}px, ${t.y}px) scale(${t.scale})`;
  if (bbox) {
    const pad = 0.006;
    const [x0, y0, x1, y1] = bbox;
    Object.assign(lens.style, {
      left: `${(Math.max(0, x0 - pad)) * 100}%`, top: `${(Math.max(0, y0 - pad)) * 100}%`,
      width: `${(Math.min(1, x1 + pad) - Math.max(0, x0 - pad)) * 100}%`, height: `${(Math.min(1, y1 + pad) - Math.max(0, y0 - pad)) * 100}%`,
    });
  }
  lens.classList.toggle("is-hidden", !bbox);
  lens.classList.toggle("is-page", state.ev.mode === "page");
  vp.classList.toggle("is-page", state.ev.mode === "page");
  if (instant) {
    void stage.offsetWidth;
    stage.style.transition = "";
    lens.style.transition = "";
  }
}

function pulseLens() {
  const lens = $("#lens");
  lens.classList.remove("pulse");
  void lens.offsetWidth;
  lens.classList.add("pulse");
  clearTimeout(lensState.pulse);
  lensState.pulse = setTimeout(() => lens.classList.remove("pulse"), 1000);
}

function toggleMode() {
  if (!state.ev) return;
  state.ev.mode = state.ev.mode === "focus" ? "page" : "focus";
  syncModeButton();
  layoutLens(true);
}
function syncModeButton() {
  const page = state.ev?.mode === "page";
  const b = $("#ev-mode");
  b.setAttribute("aria-pressed", String(page));
  b.innerHTML = page ? `${icon("focus")}<span>Zoom to the passage</span>` : `${icon("expand")}<span>Whole page</span>`;
}

function markActive() {
  $$(".cite.is-active, .source.is-active").forEach((el) => el.classList.remove("is-active"));
  const on = state.ev ? { msgIndex: state.ev.msgIndex, n: state.ev.idx + 1 } : state.readerCite;
  if (!on) return;
  const art = $(`article[data-msg="${on.msgIndex}"]`);
  if (!art) return;
  $$(`.cite[data-n="${on.n}"], .source[data-n="${on.n}"]`, art).forEach((el) => el.classList.add("is-active"));
}

/** A citation was clicked: with a document open beside the chat, show it there; otherwise in the loupe. */
function showCitation(msgIndex, n) {
  const c = uniqueCitations(state.messages[msgIndex]?.result?.citations)[n - 1];
  if (!c) return;
  if (readerOpen() && state.docMap.has(c.doc_id)) readCitation(msgIndex, n, c);
  else openEvidence(msgIndex, n);
}

/** Opens the reader at the cited block c (citation n of the answer at msgIndex) and marks that citation. */
function readCitation(msgIndex, n, c) {
  state.readerCite = { msgIndex, n };
  openReader(c.doc_id, { page: c.page, bbox: c.bbox });
  markActive();
}

// ================================================================== peek: hover a citation
const peekState = { timer: 0, warmUntil: 0 };

function showPeek(btn, msgIndex, n) {
  const c = uniqueCitations(state.messages[msgIndex]?.result?.citations)[n - 1];
  if (!c) return;
  clearTimeout(peekState.timer);
  const instant = Date.now() < peekState.warmUntil;
  peekState.timer = setTimeout(() => {
    const p = $("#peek");
    p.innerHTML = `<div class="t">${escapeHtml(docTitle(c.doc_id))}</div>
      <div class="p">PAGE ${c.page}${c.in_context ? "" : " · NOT IN THE RETRIEVED CONTEXT"}</div>
      ${c.block_text ? `<div class="s">${escapeHtml(cleanBlock(c.block_text))}</div>` : ""}
      <div class="hint">Click to see it on the page</div>`;
    p.classList.toggle("is-instant", instant);   // set before it shows: @starting-style fades it in unless instant
    p.hidden = false;
    const r = btn.getBoundingClientRect();
    const w = p.offsetWidth;
    const h = p.offsetHeight;
    const above = r.top > h + 24;
    const left = Math.min(Math.max(12, r.left + r.width / 2 - w / 2), window.innerWidth - w - 12);
    p.style.left = `${left}px`;
    p.style.top = `${above ? r.top - h - 10 : r.bottom + 10}px`;
    p.style.setProperty("--origin", `${r.left + r.width / 2 - left}px ${above ? "100%" : "0%"}`);
  }, instant ? 0 : 160);
}

function hidePeek() {
  clearTimeout(peekState.timer);
  const p = $("#peek");
  if (!p.hidden) {
    peekState.warmUntil = Date.now() + 500;
    p.hidden = true;
  }
}

/** What a source card shows: the passage itself, or for a table (whose text starts with its header row) the claim it supports. */
const isTableBlock = (c) => /^\s*\|/.test(c.block_text || "") || (c.block || "").includes("tables");
function sourceSnippet(c) {
  const claim = stripCites(String(c.sentence || "").replace(/\*\*/g, ""));
  return isTableBlock(c) && claim ? `Table supporting: ${claim}` : cleanBlock(c.block_text || claim || "");
}

function cleanBlock(text) {   // CSS line-clamp cuts it to length
  return String(text).replace(/\|/g, " ").replace(/-{3,}/g, " ").replace(/\s+/g, " ").trim();
}
const norm = (s) => String(s).toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();

// ================================================================== menus: a short list of actions under a button
const menu = { anchor: null, items: [] };

/** Opens items ([{icon, t, d, tag, run}]) under the button, from its left edge (above it, or from its right edge,
 *  when there is no room); the same button closes it. */
function openMenu(anchor, items) {
  if (menu.anchor === anchor) { closeMenu(); return; }
  closeMenu(false);
  hidePeek();
  menu.anchor = anchor;
  menu.items = items;
  const el = $("#menu");
  el.innerHTML = items.map((it, k) => `<button type="button" class="menu-item" role="menuitem" data-k="${k}">${icon(it.icon)}
    <span class="main"><span class="t">${escapeHtml(it.t)}</span>${it.d ? `<span class="d">${escapeHtml(it.d)}</span>` : ""}</span>${it.tag ? `<span class="tag">${escapeHtml(it.tag)}</span>` : ""}</button>`).join("");
  el.hidden = false;
  anchor.setAttribute("aria-expanded", "true");
  const r = anchor.getBoundingClientRect();
  const w = el.offsetWidth;
  const h = el.offsetHeight;
  const above = r.bottom + h + 16 > innerHeight && r.top > h + 16;
  const left = Math.max(12, r.left + w <= innerWidth - 12 ? r.left : r.right - w);
  el.style.left = `${left}px`;
  el.style.top = `${above ? r.top - h - 8 : r.bottom + 8}px`;
  el.style.setProperty("--origin", `${r.left + r.width / 2 - left}px ${above ? "100%" : "0%"}`);
  $(".menu-item", el)?.focus();
}

function closeMenu(refocus = true) {
  const { anchor } = menu;
  if (!anchor) return;
  menu.anchor = null;
  menu.items = [];
  $("#menu").hidden = true;
  if (anchor.isConnected) {
    anchor.setAttribute("aria-expanded", "false");
    if (refocus) anchor.focus();
  }
}

async function copyText(text, done) {
  try {
    await navigator.clipboard.writeText(text);
    toast({ title: done });
  } catch {
    toast({ kind: "error", title: "Copying is blocked in this browser" });
  }
}

function copyMenu(article, btn) {
  const a = state.messages[Number(article.dataset.msg)];
  if (!a) return;
  const cited = uniqueCitations(a.result?.citations).length;
  openMenu(btn, [
    ...(cited ? [{ icon: "verified", t: "Copy with its sources", d: "The answer, then each numbered source and its page", run: () => copyText(answerMarkdown(a, docTitle), "Copied with its sources") }] : []),
    { icon: "copy", t: "Copy the answer only", d: "Plain text, without the source numbers", run: () => copyText(stripCites(a.rendered || a.content), "Answer copied") },
  ]);
}

/** The same question again, another way: useful when an answer looks thin, or to see how the three methods differ. */
function againMenu(article, btn) {
  const i = Number(article.dataset.msg);
  const asked = state.messages[i - 1]?.content;
  if (!asked) return;
  const used = state.messages[i]?.result?.system;
  openMenu(btn, Object.entries(SYSTEMS).map(([k, sys]) => ({
    icon: { C: "trail", A: "search", B: "list" }[k], t: `Ask again with ${sys.name}`, d: sys.hint.split(" · ")[0], tag: k === used ? "Used here" : "",
    run: () => { setSystem(k, false); ask(asked); },
  })));
}

function downloadChat() {
  const name = `${fileSlug(chatName())}.md`;
  const link = Object.assign(document.createElement("a"), {
    href: URL.createObjectURL(new Blob([chatMarkdown(chatName(), state.messages, docTitle)], { type: "text/markdown;charset=utf-8" })), download: name,
  });
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
  toast({ title: "Saved as Markdown", body: name });
}

function exportMenu() {
  if (!completePairs(state.messages).length) return;
  openMenu($("#chat-export"), [
    { icon: "copy", t: "Copy the chat", d: "Markdown, with the sources under each answer", run: () => copyText(chatMarkdown(chatName(), state.messages, docTitle), "Chat copied, with its sources") },
    { icon: "download", t: "Download as Markdown", d: `${fileSlug(chatName())}.md`, run: downloadChat },
    { icon: "print", t: "Print or save as PDF", d: "The answers and their sources, without the app around them", run: () => window.print() },
  ]);
}

// ================================================================== the list of shortcuts (?)
const keys = { returnFocus: null };
const syncBackdrop = () => { $("#backdrop").hidden = $("#palette").hidden && $("#library").hidden && $("#keys").hidden; };

function openKeys() {
  closePalette();
  closeLibrary();
  closeMenu(false);
  keys.returnFocus = document.activeElement;
  $("#keys").hidden = false;
  syncBackdrop();
  $("#keys-close").focus();
}
function closeKeys() {
  if ($("#keys").hidden) return;
  $("#keys").hidden = true;
  syncBackdrop();
  keys.returnFocus?.focus?.();
}

// ================================================================== palette (⌘K)
const palette = { mode: "all", items: [], index: 0, returnFocus: null };

function openPalette(mode = "all") {
  closeLibrary();
  closeKeys();
  closeMenu(false);
  palette.mode = mode;
  palette.returnFocus = document.activeElement;
  $("#palette").hidden = false;
  $("#backdrop").hidden = false;
  const input = $("#palette-input");
  input.value = "";
  input.placeholder = mode === "docs" ? "Search documents to ask about" : "Search documents, chats and actions";
  renderPalette();
  input.focus();
}
function closePalette() {
  if ($("#palette").hidden) return;
  $("#palette").hidden = true;
  syncBackdrop();
  palette.returnFocus?.focus?.();
}

function highlight(text, q) {
  const safe = escapeHtml(text);
  const words = q.toLowerCase().split(/\s+/).filter((w) => w.length > 1).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!words.length) return safe;
  return safe.replace(new RegExp(`(${words.join("|")})`, "gi"), "<mark>$1</mark>");
}

function paletteItems(q) {
  const groups = [];
  if (palette.mode === "all") {
    const actions = [
      { icon: "plus", t: "New chat", kw: "start new conversation", run: newChat },
      { icon: "upload", t: "Upload a PDF", kw: "add file document", run: pickFiles },
      ...(state.chats.some((c) => c.conv_id === state.convId)
        ? [{ icon: "pencil", t: "Rename this chat", kw: "name title edit", run: () => { openNav(); startRename(state.convId); } }] : []),
      { icon: "library", t: "Open the library", kw: "documents browse", run: openLibrary },
      ...(completePairs(state.messages).length ? [
        { icon: "download", t: "Download this chat as Markdown", kw: "export save file sources", run: downloadChat },
        { icon: "print", t: "Print this chat, or save it as PDF", kw: "export pdf paper", run: () => window.print() }] : []),
      ...(reader.docId ? [
        { icon: "list", t: `Contents of ${docTitle(reader.docId)}`, kw: "outline sections table of contents", run: () => setSide("contents") },
        { icon: "search", t: `Find in ${docTitle(reader.docId)}`, kw: "search words text", run: () => setSide("find") }] : []),
      { icon: "keyboard", t: "Keyboard shortcuts", kw: "keys help", run: openKeys },
      ...Object.entries(SYSTEMS).map(([k, s]) => ({ icon: "search", t: `Answer with ${s.name}`, d: s.hint, kw: "system mode", tag: state.system === k ? "on" : "", run: () => setSystem(k) })),
    ].map((a) => ({ ...a, score: matchScore(`${a.t} ${a.kw}`, q) })).filter((a) => a.score);
    if (actions.length) groups.push(["Actions", q ? actions.sort((a, b) => b.score - a.score) : actions.slice(0, 3)]);
  }
  let docs = state.docs.map((d) => ({ d, score: matchScore(`${d.title} ${d.category || ""} ${d.doc_id}`, q) })).filter((x) => x.score);
  if (q) docs.sort((a, b) => b.score - a.score);
  else docs.sort((a, b) => (state.pinned.includes(b.d.doc_id) - state.pinned.includes(a.d.doc_id)) || (b.d.removable - a.d.removable));
  docs = docs.slice(0, palette.mode === "docs" ? 12 : 7).map(({ d }) => ({
    icon: "file", t: d.title, d: `${pageCount(d.num_pages)} · ${d.removable ? "uploaded" : "built-in"}${d.category ? ` · ${d.category}` : ""}`,
    tag: state.pinned.includes(d.doc_id) ? "on" : "", tagText: state.pinned.includes(d.doc_id) ? "Pinned" : "Pin",
    run: () => togglePin(d.doc_id),
  }));
  if (docs.length) groups.push(["Documents", docs]);
  if (palette.mode === "all") {
    const chats = state.chats.map((c) => ({ c, score: matchScore(c.title, q) })).filter((x) => x.score).slice(0, 5)
      .map(({ c }) => ({ icon: "chat", t: c.title, d: relativeTime(c.updated_at), run: () => openChat(c.conv_id) }));
    if (chats.length) groups.push(["Chats", chats]);
  }
  return groups;
}

function renderPalette() {
  const q = $("#palette-input").value.trim();
  const groups = paletteItems(q);
  palette.items = groups.flatMap(([, items]) => items);
  palette.index = 0;
  let k = 0;
  $("#palette-list").innerHTML = palette.items.length ? groups.map(([name, items]) => `<li class="palette-group eyebrow" role="presentation">${name}</li>${items.map((it) => {
    const i = k++;
    const tag = it.tagText ? `<span class="tag ${it.tag}">${it.tagText}</span>` : it.tag === "on" ? '<span class="tag on">Current</span>' : "";
    return `<li class="palette-item" role="option" id="pal-${i}" data-i="${i}" aria-selected="${i === palette.index}">${icon(it.icon)}
      <span class="main"><span class="t">${highlight(it.t, q)}</span>${it.d ? `<span class="d">${escapeHtml(it.d)}</span>` : ""}</span>${tag}</li>`;
  }).join("")}`).join("") : `<li class="palette-empty">Nothing matches “${escapeHtml(q)}”.</li>`;
  $("#palette-input").setAttribute("aria-activedescendant", palette.items.length ? `pal-${palette.index}` : "");
}

function movePalette(d) {
  if (!palette.items.length) return;
  palette.index = (palette.index + d + palette.items.length) % palette.items.length;
  $$(".palette-item").forEach((el) => el.setAttribute("aria-selected", String(Number(el.dataset.i) === palette.index)));
  $(`#pal-${palette.index}`)?.scrollIntoView({ block: "nearest" });
  $("#palette-input").setAttribute("aria-activedescendant", `pal-${palette.index}`);
}

function runPalette(i = palette.index) {
  const it = palette.items[i];
  if (!it) return;
  closePalette();
  it.run();
}

// ================================================================== library
const library = { returnFocus: null };

function openLibrary() {
  closePalette();
  closeKeys();
  closeMenu(false);
  library.returnFocus = document.activeElement;
  $("#library").hidden = false;
  $("#backdrop").hidden = false;
  renderLibrary();
  $("#library-search").focus();
  closeNav();
}
function closeLibrary() {
  if ($("#library").hidden) return;
  $("#library").hidden = true;
  state.confirmDoc = null;
  state.catDoc = null;
  syncBackdrop();
  library.returnFocus?.focus?.();
}

const NO_CATEGORY = "\u0000none";   // the filter for documents without a category (never written into the page)

/** The categories in use among the given documents, alphabetical, each with its count. */
function categoriesOf(docs) {
  const n = new Map();
  for (const d of docs) if (d.category) n.set(d.category, (n.get(d.category) || 0) + 1);
  return [...n].sort((a, b) => a[0].localeCompare(b[0], undefined, { sensitivity: "base" }));
}

function renderLibrary() {
  const q = state.libQuery.trim();
  const mineN = state.docs.filter((d) => d.removable).length;
  $$("#library-tabs button").forEach((b) => {
    const n = { all: state.docs.length, mine: mineN, builtin: state.docs.length - mineN }[b.dataset.tab];
    b.setAttribute("aria-selected", String(b.dataset.tab === state.libTab));
    b.innerHTML = `${{ all: "All", mine: "Uploaded", builtin: "Built-in" }[b.dataset.tab]}<span class="n">${n}</span>`;
  });
  const inTab = state.docs.filter((d) => state.libTab === "all" || (state.libTab === "mine" ? d.removable : !d.removable));
  const known = categoriesOf(state.docs).map(([c]) => c);
  if (state.libCat !== "" && state.libCat !== NO_CATEGORY && !known.includes(state.libCat)) state.libCat = "";
  const none = inTab.filter((d) => !d.category).length;
  const chips = [{ kind: "all", label: "All categories", n: inTab.length, on: state.libCat === "" },
  ...categoriesOf(inTab).map(([c, n]) => ({ kind: "cat", cat: c, label: c, n, on: state.libCat === c })),
  ...(none && none < inTab.length ? [{ kind: "none", label: "No category", n: none, on: state.libCat === NO_CATEGORY }] : [])];
  $("#library-cats-wrap").hidden = !known.length;
  $("#library-cats").innerHTML = known.length ? chips.map((c) => `<button type="button" class="cat-chip" data-kind="${c.kind}"${c.cat ? ` data-cat="${escapeHtml(c.cat)}"` : ""} aria-pressed="${c.on}">${escapeHtml(c.label)}<span class="n">${c.n}</span></button>`).join("") : "";

  let docs = inTab.filter((d) => state.libCat === "" || (state.libCat === NO_CATEGORY ? !d.category : d.category === state.libCat));
  if (q) docs = docs.map((d) => [d, matchScore(`${d.title} ${d.category || ""} ${d.description || ""}`, q)]).filter((x) => x[1]).sort((a, b) => b[1] - a[1]).map((x) => x[0]);
  const list = docs.length ? docs.map((d) => {
    const pinned = state.pinned.includes(d.doc_id);
    const acts = state.confirmDoc === d.doc_id
      ? `<div class="lib-confirm"><span>Remove it, its index and its page images?</span>
          <button type="button" class="mini-btn ghost" data-act="doc-cancel">Cancel</button>
          <button type="button" class="mini-btn danger" data-act="doc-remove" data-id="${d.doc_id}">Remove</button></div>`
      : `<button type="button" class="icon-btn" data-act="doc-cat" data-id="${d.doc_id}" aria-label="Set the category of ${escapeHtml(d.title)}" title="Category">${icon("tag")}</button>
         <button type="button" class="icon-btn" data-act="view-doc" data-id="${d.doc_id}" aria-label="View ${escapeHtml(d.title)}" title="View">${icon("eye")}</button>
         <button type="button" class="pin-btn" data-act="doc-pin" data-id="${d.doc_id}" aria-pressed="${pinned}">${icon(pinned ? "check" : "pin")}<span>${pinned ? "Pinned" : "Ask about this"}</span></button>
         ${d.removable ? `<button type="button" class="icon-btn" data-act="doc-ask-remove" data-id="${d.doc_id}" aria-label="Remove ${escapeHtml(d.title)}">${icon("trash")}</button>` : ""}`;
    const tag = d.category ? `<button type="button" class="cat-tag" data-act="doc-cat" data-id="${d.doc_id}" title="Change the category">${highlight(d.category, q)}</button>` : "";
    const edit = state.catDoc === d.doc_id ? catEditor(d, known) : "";
    const when = d.removable ? relativeTime(d.added).toUpperCase() : "";
    return `<li class="lib-row${edit ? " is-editing" : ""}">
      <span class="ico${d.removable ? " mine" : ""}" aria-hidden="true">${icon("file")}<img src="${pageURL(d.doc_id, 1, 120)}" alt="" loading="lazy" decoding="async"></span>
      <span class="tline"><button type="button" class="t" data-act="view-doc" data-id="${d.doc_id}">${highlight(d.title, q)}</button>${tag}</span>
      <span class="lib-acts">${acts}</span>
      <span class="d"><span class="m">${pageCount(d.num_pages).toUpperCase()} · ${d.removable ? "UPLOADED" : "BUILT-IN"}${when ? ` · ADDED ${when}` : ""}</span>${d.description ? ` · ${highlight(d.description, q)}` : ""}</span>
      ${edit}
    </li>`;
  }).join("") : `<li class="lib-empty">${q ? `No document matches “${escapeHtml(q)}”.` : state.libCat !== "" ? "No document here is in this category." : state.libTab === "mine" ? "You have not uploaded a PDF yet. Upload one, or drop it anywhere on the page." : "No documents yet."}</li>`;
  keepInput(".cat-input", () => { $("#library-list").innerHTML = list; });   // the list refreshes in the background
  syncCatScroll();
}

/** The category row scrolls sideways: arrows (and faded edges) show only where more chips are hidden. */
function syncCatScroll() {
  const row = $("#library-cats");
  const more = row.scrollWidth - row.clientWidth;
  $("#cats-prev").hidden = row.scrollLeft <= 2;
  $("#cats-next").hidden = row.scrollLeft >= more - 2;
  $("#library-cats-wrap").classList.toggle("fade-l", row.scrollLeft > 2);
  $("#library-cats-wrap").classList.toggle("fade-r", row.scrollLeft < more - 2);
}

/** The inline editor under a library row: type a category (a new one, or an existing one in any case), or pick one. */
function catEditor(d, known) {
  const current = d.category || "";
  const has = Boolean(current);
  const picks = known.map((c) => `<button type="button" class="cat-chip${c === current ? " on" : ""}" data-act="cat-pick" data-id="${d.doc_id}" data-cat="${escapeHtml(c)}">${escapeHtml(c)}</button>`).join("");
  return `<form class="cat-edit" data-id="${d.doc_id}">
      <label class="cat-field"><span class="sr-only">Category for ${escapeHtml(d.title)}</span>
        <input class="cat-input" type="text" maxlength="40" value="${escapeHtml(current)}" placeholder="Name a category, such as Contracts" autocomplete="off" spellcheck="false" enterkeyhint="done"></label>
      <button type="submit" class="mini-btn solid">Save</button>
      <button type="button" class="mini-btn plain" data-act="cat-cancel">Cancel</button>
      ${picks || has ? `<div class="cat-picks">${picks ? `<span class="cat-hint">Or pick</span>${picks}` : ""}${has ? `<button type="button" class="cat-clear" data-act="cat-pick" data-id="${d.doc_id}" data-cat="">Remove the category</button>` : ""}</div>` : ""}
    </form>`;
}

function editCategory(id) {
  state.confirmDoc = null;
  state.catDoc = id;
  renderLibrary();
  const input = $(".cat-input");
  input?.focus();
  input?.select();
}

/** Saves a document's category; an empty name takes it out of its category. A name that matches an existing category
 *  in any case joins it, so "legal" and "Legal" stay one category. */
async function setCategory(id, raw) {
  const typed = String(raw ?? "").replace(/\s+/g, " ").trim().slice(0, 40);
  const same = categoriesOf(state.docs).map(([c]) => c).find((c) => c.toLowerCase() === typed.toLowerCase());
  const category = typed ? same || typed : null;
  const d = state.docMap.get(id);
  const old = d?.category ?? null;
  state.catDoc = null;
  if (!d || category === old) { renderLibrary(); return; }
  d.category = category;
  renderLibrary();
  try {
    await api(`/documents/${encodeURIComponent(id)}`, { method: "PATCH", json: { category } });
  } catch (e) {
    d.category = old;
    renderLibrary();
    toast({ kind: "error", title: "The category was not saved", body: e.status === 404 ? "The document may have been removed." : e.message });
  }
}

async function removeDoc(id) {
  const title = docTitle(id);
  try {
    await api(`/documents/${encodeURIComponent(id)}`, { method: "DELETE" });
  } catch (e) {
    if (e.status !== 404) {
      const why = e.status === 403 ? "Built-in documents are part of the evaluation set and cannot be removed."
        : e.status === 409 ? "It is still being added. Remove it once it is ready." : e.message;
      toast({ kind: "error", title: "The document was not removed", body: why });
      return;
    }
  }
  state.confirmDoc = null;
  state.outlines.delete(id);
  if (reader.docId === id) closeReader();
  unpin(id);
  await loadDocs();
  toast({ title: "Removed from your library", body: title });
}

// ================================================================== the reader: a document beside the conversation
const reader = {
  docId: null, figures: [], frame: 0, target: null, userScrolled: false, drag: null, page: 1,
  side: null,          // the panel beside the pages: "contents", "find" or none
  open: new Set(),     // contents: the sections whose subsections show, by their place ("2.0" is the first under the third)
  sel: null,           // contents: the section whose summary shows
  find: { term: "", hits: [], at: -1, total: 0, pages: 0, phase: "idle", seq: 0, timer: 0 },
};
const readerOpen = () => $("#app").dataset.reader === "open";

/** Open a document beside the conversation (or move the open one). opts.page / opts.bbox put a cited block in view;
 *  opts.pin also pins the document, so the next question is about it. */
function openReader(docId, { page = 1, bbox = null, pin: pinIt = false } = {}) {
  const d = state.docMap.get(docId);
  if (!d) return;
  hidePeek();
  if (state.ev) closeEvidence();
  if (pinIt) pin(docId);
  const fresh = reader.docId !== docId || !readerOpen();
  if (fresh) buildReader(d);
  $("#app").dataset.reader = "open";
  closeNav();
  syncReaderPin();
  requestAnimationFrame(() => readerGoTo(page, bbox, !fresh));
}

function buildReader(d) {
  reader.docId = d.doc_id;
  const n = Math.max(1, d.num_pages || 1);
  $("#reader-kind").textContent = `${d.removable ? "Uploaded" : "Built-in"} · ${n} page${n === 1 ? "" : "s"}`;
  $("#reader-title").textContent = d.title;
  $("#reader-pdf").href = `/documents/${encodeURIComponent(d.doc_id)}/pdf`;
  const pages = $("#reader-pages");
  pages.style.removeProperty("--page-ar");
  pages.innerHTML = Array.from({ length: n }, (_, k) =>
    `<figure class="vpage" data-n="${k + 1}"><img alt="Page ${k + 1} of ${escapeHtml(d.title)}" src="${pageURL(d.doc_id, k + 1)}" loading="lazy" decoding="async"></figure>`).join("");
  reader.figures = $$(".vpage", pages);
  $("#reader-scroll").scrollTop = 0;
  $("#reader-total").textContent = `of ${n}`;
  Object.assign(reader, { page: 1, open: new Set(), sel: null });
  resetFind();
  setSide(store.get("folio.readerSide") === "contents" ? "contents" : null, false);   // the contents stay open from one document to the next
}

// ---------------------------------------------------------------- the panel beside the pages
/** Shows the contents, the search, or neither; the place in the document stays where it was as the pages change width. */
function setSide(mode, persist = true) {
  if (!reader.docId) return;
  const sc = $("#reader-scroll");
  const fig = reader.figures[reader.page - 1];
  const within = fig ? (sc.scrollTop - fig.offsetTop) / Math.max(1, fig.offsetHeight) : 0;
  reader.side = mode || null;
  $("#reader-side").hidden = !reader.side;
  $("#side-contents").hidden = reader.side !== "contents";
  $("#side-find").hidden = reader.side !== "find";
  $("#reader-contents").setAttribute("aria-pressed", String(reader.side === "contents"));
  $("#reader-find").setAttribute("aria-pressed", String(reader.side === "find"));
  if (persist) store.set("folio.readerSide", reader.side === "contents" ? "contents" : "");
  if (fig) {
    reader.programmatic = true;
    sc.scrollTop = fig.offsetTop + within * fig.offsetHeight;
    clearTimeout(reader.progTimer);
    reader.progTimer = setTimeout(() => { reader.programmatic = false; }, 60);
  }
  if (reader.side === "contents") showOutline();
  if (reader.side === "find") { drawFind(); $("#find-input").focus(); $("#find-input").select(); }
}

/** Go somewhere in the open document by hand (a section, a search hit, a page number): no citation is being shown any more. */
function readerNavigate(page, bbox = null) {
  state.readerCite = null;
  markActive();
  readerGoTo(page, bbox);
}

const sectionKeys = (path) => new Set(path.map((_, k) => path.slice(0, k + 1).join(".")));
const sectionAt = (sections, key) => String(key).split(".").reduce((node, k) => (node?.nodes || [])[Number(k)], { nodes: sections });

async function showOutline() {
  const id = reader.docId;
  const list = $("#outline");
  const o = loadOutline(id);
  if (o.sections === undefined) {
    list.innerHTML = `<li class="side-note">Loading the contents…</li>`;
    await o.promise;
    if (reader.docId !== id || reader.side !== "contents") return;
  }
  if (!o.sections) {
    list.innerHTML = `<li class="side-note">The contents could not be loaded. <button type="button" class="link-btn on-ink" data-act="ol-retry">Try again</button></li>`;
    return;
  }
  if (!o.sections.length) { list.innerHTML = `<li class="side-note">This document has no sections to list.</li>`; return; }
  if (!reader.open.size) {   // first time for this document: open the way down to where the reader is
    const path = outlinePath(o.sections, reader.page);
    for (const key of sectionKeys(path.slice(0, -1))) reader.open.add(key);
  }
  drawOutline();
  $("#outline .is-here:not(:has(.is-here))")?.scrollIntoView({ block: "center" });
}

function drawOutline() {
  const sections = state.outlines.get(reader.docId)?.sections;
  if (!sections) return;
  const here = sectionKeys(outlinePath(sections, reader.page));
  const level = (nodes, prefix, depth) => nodes.map((sec, k) => {
    const key = prefix === "" ? String(k) : `${prefix}.${k}`;
    const kids = sec.nodes?.length || 0;
    const open = kids > 0 && reader.open.has(key);
    const sel = reader.sel === key;
    const page = Number(sec.page) || 1;
    const end = Math.max(page, Number(sec.end) || page);
    return `<li class="ol-item${here.has(key) ? " is-here" : ""}${sel ? " is-sel" : ""}" data-key="${key}">
      <div class="ol-row" style="--d:${depth}">
        ${kids ? `<button type="button" class="ol-twist" data-act="ol-toggle" aria-expanded="${open}" aria-label="${open ? "Hide" : "Show"} the ${kids} section${kids === 1 ? "" : "s"} inside">${icon("right")}</button>` : `<span class="ol-twist" aria-hidden="true"></span>`}
        <button type="button" class="ol-go" data-act="ol-go" data-page="${page}"><span class="t">${escapeHtml(sec.title)}</span><span class="p">${page}</span></button>
      </div>
      ${sel ? `<div class="ol-detail" style="--d:${depth}">${sec.summary ? `<p>${escapeHtml(sec.summary)}</p>` : ""}
        <div class="ol-foot"><button type="button" class="link-btn on-ink" data-act="ol-ask">${icon("chat")}Ask about this section</button><span>${end > page ? `pages ${page}–${end}` : `page ${page}`}</span></div></div>` : ""}
      ${open ? `<ul>${level(sec.nodes, key, depth + 1)}</ul>` : ""}
    </li>`;
  }).join("");
  $("#outline").innerHTML = level(sections, "", 0);
}

/** The reader moved to another page: the contents show where that is, without being redrawn. */
function syncOutlineHere() {
  const sections = reader.side === "contents" && state.outlines.get(reader.docId)?.sections;
  if (!sections) return;
  const here = sectionKeys(outlinePath(sections, reader.page));
  $$("#outline .ol-item").forEach((li) => li.classList.toggle("is-here", here.has(li.dataset.key)));
}

/** Puts a question about one section in the box, for the reader to finish or send. */
function askAboutSection(key) {
  const sec = sectionAt(state.outlines.get(reader.docId)?.sections, key);
  if (!sec) return;
  const page = Number(sec.page) || 1;
  const end = Math.max(page, Number(sec.end) || page);
  pin(reader.docId);
  putQuestion(`What does the section “${String(sec.title).replace(/\s+/g, " ").trim()}” (${end > page ? `pages ${page}–${end}` : `page ${page}`}) say?`);
}

// ---------------------------------------------------------------- find: exact words in the open document
function resetFind() {
  const f = reader.find;
  clearTimeout(f.timer);
  Object.assign(f, { term: "", hits: [], at: -1, total: 0, pages: 0, phase: "idle", seq: f.seq + 1 });
  $("#find-input").value = "";
  drawFind();
}

function runFind(typed) {
  const f = reader.find;
  const id = reader.docId;
  clearTimeout(f.timer);
  f.term = typed.replace(/\s+/g, " ").trim();
  const seq = ++f.seq;
  if (f.term.length < 2) { Object.assign(f, { hits: [], at: -1, total: 0, pages: 0, phase: "idle" }); drawFind(); return; }
  f.timer = setTimeout(async () => {
    let found = null;
    try { found = await api(`/documents/${encodeURIComponent(id)}/search?q=${encodeURIComponent(f.term)}`); } catch { /* shown as a failed search */ }
    if (seq !== f.seq || reader.docId !== id) return;   // a newer search, or another document, took over
    Object.assign(f, found ? { hits: found.hits, total: found.total, pages: found.pages, at: -1, phase: "done" } : { hits: [], total: 0, pages: 0, at: -1, phase: "failed" });
    drawFind();
  }, 180);
}

function drawFind() {
  const f = reader.find;
  const listed = f.hits.length;
  $("#find-count").textContent = f.phase === "failed" ? "The search did not go through. Try again."
    : f.phase !== "done" ? (f.term.length === 1 ? "Type at least two letters." : "Exact words, anywhere in this document.")
      : !f.total ? `Nothing in this document says “${f.term}”.`
        : `${f.total} passage${f.total === 1 ? "" : "s"} on ${f.pages} page${f.pages === 1 ? "" : "s"}${f.total > listed ? ` · the first ${listed} are listed` : ""}`;
  $("#find-list").innerHTML = f.hits.map((hit, k) => `<li><button type="button" class="find-hit${k === f.at ? " is-on" : ""}" data-k="${k}">
    <span class="p">p. ${Number(hit.page)}</span><span class="s">${highlight(hit.snippet, f.term)}</span></button></li>`).join("");
}

/** Show search hit k (wrapping round): its page, with the passage marked. */
function goFind(k) {
  const f = reader.find;
  if (!f.hits.length) return;
  f.at = (k + f.hits.length) % f.hits.length;
  const hit = f.hits[f.at];
  readerNavigate(hit.page, hit.bbox);
  $$("#find-list .find-hit").forEach((el) => el.classList.toggle("is-on", Number(el.dataset.k) === f.at));
  $("#find-list .find-hit.is-on")?.scrollIntoView({ block: "nearest" });
}

/** A page image has loaded: the first one sets the shape of the pages not yet loaded, and a cited block stays in view. */
function pageLoaded(img) {
  const fig = img.closest(".vpage");
  fig.classList.add("is-loaded");
  const pages = $("#reader-pages");
  if (!pages.style.getPropertyValue("--page-ar") && img.naturalHeight) pages.style.setProperty("--page-ar", String(img.naturalWidth / img.naturalHeight));
  if (reader.target && !reader.userScrolled && reader.figures.indexOf(fig) <= reader.target.page - 1) scrollToTarget("auto");
}

/** Bring a page (and a highlighted block on it) into view. */
function readerGoTo(page, bbox, smooth = true) {
  const n = reader.figures.length;
  if (!n) return;
  page = Math.min(Math.max(page || 1, 1), n);
  $$(".vmark", $("#reader-pages")).forEach((m) => m.remove());
  const fig = reader.figures[page - 1];
  if (Array.isArray(bbox) && bbox.length === 4) {
    const [x0, y0, x1, y1] = bbox;
    const m = document.createElement("div");
    m.className = "vmark";
    Object.assign(m.style, { left: `${x0 * 100 - 0.6}%`, top: `${y0 * 100 - 0.5}%`, width: `${(x1 - x0) * 100 + 1.2}%`, height: `${(y1 - y0) * 100 + 1}%` });
    fig.appendChild(m);
  }
  reader.target = { page, bbox: Array.isArray(bbox) ? bbox : null };
  reader.userScrolled = false;
  for (let k = Math.max(0, page - 3); k < Math.min(n, page + 2); k++) $("img", reader.figures[k]).loading = "eager";
  scrollToTarget(smooth && !reduceMotion() ? "smooth" : "auto");
}

function scrollToTarget(behavior) {
  const t = reader.target;
  if (!t) return;
  const sc = $("#reader-scroll");
  const fig = reader.figures[t.page - 1];
  const y = t.bbox ? fig.offsetTop + t.bbox[1] * fig.offsetHeight - sc.clientHeight * 0.28 : fig.offsetTop - 18;
  reader.programmatic = true;
  sc.scrollTo({ top: Math.max(0, y), behavior });
  clearTimeout(reader.progTimer);
  reader.progTimer = setTimeout(() => { reader.programmatic = false; }, behavior === "smooth" ? 700 : 60);
  syncReaderPage();
}

function closeReader() {
  if (!readerOpen()) return;
  $("#app").dataset.reader = "closed";
  $("#reader-pages").innerHTML = "";
  $("#outline").innerHTML = "";
  reader.figures = [];
  reader.docId = null;
  reader.target = null;
  reader.side = null;
  resetFind();
  state.readerCite = null;
  markActive();
}

function syncReaderPage() {
  const sc = $("#reader-scroll");
  const line = sc.scrollTop + sc.clientHeight / 3;
  let n = 1;
  for (const f of reader.figures) {
    if (f.offsetTop > line) break;
    n = Number(f.dataset.n);
  }
  const moved = n !== reader.page;
  reader.page = n;
  const input = $("#reader-page-input");
  if (document.activeElement !== input) input.value = reader.figures.length ? String(n) : "";
  if (moved) syncOutlineHere();
}

function syncReaderPin() {
  if (!reader.docId) return;
  const pinned = state.pinned.includes(reader.docId);
  const b = $("#reader-pin");
  b.setAttribute("aria-pressed", String(pinned));
  b.innerHTML = `${icon(pinned ? "check" : "pin")}<span>${pinned ? "Asking about this" : "Ask about this"}</span>`;
}

const READER_MIN = 340;
function readerMax() {
  const side = getComputedStyle($("#sidebar")).position === "fixed" ? 0 : $("#sidebar").offsetWidth;
  return Math.max(READER_MIN, innerWidth - side - 400);   // the conversation keeps at least 400 px
}
function setReaderWidth(w, persist = true) {
  const app = $("#app");
  if (w == null) { app.style.removeProperty("--reader-w"); if (persist) store.set("folio.readerW", ""); return; }
  w = Math.round(Math.min(Math.max(w, READER_MIN), readerMax()));
  app.style.setProperty("--reader-w", `${w}px`);
  if (persist) store.set("folio.readerW", String(w));
}

// ================================================================== uploads
function pickFiles() { $("#file-input").click(); }

async function uploadFiles(files) {
  for (const f of files) {
    if (!/\.pdf$/i.test(f.name) && f.type !== "application/pdf") { toast({ kind: "error", title: `${f.name} is not a PDF` }); continue; }
    if (f.size > 50 * 1024 * 1024) { toast({ kind: "error", title: `${f.name} is too large`, body: "PDFs up to 50 MB can be added." }); continue; }
    const t = toast({ title: f.name.replace(/\.pdf$/i, ""), body: "Uploading…", icon: "upload", step: 0, persistent: true });
    try {
      const fd = new FormData();
      fd.append("file", f, f.name);
      const st = await api("/upload", { method: "POST", body: fd });
      track(st, t);
    } catch (e) {
      t.update({ kind: "error", body: e.message, step: null });
      t.dismissLater(9000);
    }
  }
}

async function track(st, t) {
  for (; ;) {
    const step = STAGES.indexOf(st.stage);
    t.update({ title: st.title || t.opts.title, body: `${STAGE_LABEL[st.stage] || st.stage}${st.pages ? ` · ${st.pages} page${st.pages === 1 ? "" : "s"}` : ""}`, step: step < 0 ? null : step, elapsed: st.elapsed >= 3 ? st.elapsed : null });
    if (st.stage === "ready") {
      await loadDocs();
      pin(st.doc_id);
      t.update({ kind: "done", icon: "check", body: st.warning || "Added to your library and pinned to this chat.", step: null, elapsed: null });
      t.dismissLater(7000);
      return;
    }
    if (st.stage === "failed") {
      t.update({ kind: "error", body: st.message || "Indexing failed.", step: null, elapsed: null });
      fetch(`/documents/${encodeURIComponent(st.doc_id)}`, { method: "DELETE" }).catch(() => { });
      t.dismissLater(14000);
      return;
    }
    await sleep(1500);
    try { st = await api(`/upload/${encodeURIComponent(st.doc_id)}`); } catch {
      t.update({ kind: "error", body: "Lost contact with the API while the PDF was being added.", step: null, elapsed: null });
      return;
    }
  }
}

// ================================================================== toasts
function toast(opts) {
  const o = { kind: "info", ...opts };
  const li = document.createElement("li");
  let timer = 0, started = 0, remaining = 0;
  const draw = () => {
    li.className = `toast ${o.kind}`;
    const ic = o.icon || (o.kind === "error" ? "alert" : "check");
    const steps = o.step == null ? "" : `<div class="stepper">${STAGES.map((_, k) => `<i class="${k < o.step ? "done" : k === o.step ? "now" : ""}"></i>`).join("")}</div>`;
    li.innerHTML = `<span class="ti">${icon(ic)}</span>
      <div class="tb"><b>${escapeHtml(o.title || "")}</b>${o.body ? `<small>${escapeHtml(o.body)}</small>` : ""}${steps}${o.elapsed != null ? `<span class="elapsed">${formatSeconds(o.elapsed)} elapsed</span>` : ""}</div>
      ${o.action ? `<button type="button" class="toast-act">${escapeHtml(o.action.label)}</button>` : ""}
      <button type="button" class="icon-btn on-ink tx" aria-label="Dismiss">${icon("x")}</button>`;
    li.querySelector(".tx").onclick = handle.dismiss;
    const act = li.querySelector(".toast-act");
    if (act) act.onclick = () => { handle.dismiss(); o.action.run(); };
  };
  const handle = {
    opts: o,
    update(p) { Object.assign(o, p); draw(); },
    dismiss() {
      clearTimeout(timer);
      li.classList.add("is-leaving");
      setTimeout(() => li.remove(), 240);
    },
    dismissLater(ms) {
      clearTimeout(timer);
      remaining = ms;
      started = Date.now();
      timer = setTimeout(handle.dismiss, ms);
    },
  };
  li.addEventListener("mouseenter", () => { if (timer) { clearTimeout(timer); remaining -= Date.now() - started; } });
  li.addEventListener("mouseleave", () => { if (timer) handle.dismissLater(Math.max(remaining, 1600)); });
  draw();
  $("#toasts").appendChild(li);   // @starting-style slides it in
  if (!o.persistent) handle.dismissLater(o.action ? 7000 : 4800);   // time to reach for Undo
  return handle;
}

// ================================================================== misc UI
const thread = () => $("#thread");
let stick = true;
const reduceMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

function autosize() {
  const ta = $("#question");
  ta.style.height = "auto";
  ta.style.height = `${Math.min(ta.scrollHeight, 220)}px`;
  ta.style.overflowY = ta.scrollHeight > 220 ? "auto" : "hidden";
}

function openNav() { $("#app").dataset.nav = "open"; }
function closeNav() { $("#app").dataset.nav = "closed"; }

/** The arrow back to the latest answer shows once the conversation is scrolled well away from its end. */
function syncLatest() {
  const th = thread();
  $("#to-latest").hidden = !state.messages.length || th.scrollHeight - th.scrollTop - th.clientHeight < 520;
}

/** A page a trail, a brief or a search points to: open it in the reader. */
function readPage(docId, page) {
  if (!state.docMap.has(docId)) { toast({ kind: "error", title: "That document is no longer in the library" }); return; }
  state.readerCite = null;
  openReader(docId, { page: Number(page) || 1 });
  markActive();
}

// ================================================================== wiring
function bind() {
  // composer
  const ta = $("#question");
  ta.addEventListener("input", () => {
    if (typer.frame) { cancelAnimationFrame(typer.frame); typer.frame = 0; typer.finish = null; }   // typed over a suggestion being written
    autosize();
    syncSend();
    saveDraft();
  });
  ta.addEventListener("keydown", (e) => {
    typer.finish?.();   // a key while a suggestion is being written: write the rest at once, then take the key
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#composer").requestSubmit(); }
    else if (e.key === "ArrowUp" && !ta.value && !e.shiftKey && !e.altKey && !e.metaKey && !e.ctrlKey && !state.busy) {
      const last = state.messages.findLast((m) => m.role === "user")?.content;   // the last question back, to change and ask again
      if (last) { e.preventDefault(); putQuestion(last, { animate: false }); }
    }
  });
  $("#composer").addEventListener("submit", (e) => {
    e.preventDefault();
    if (state.busy) { stopAnswer(); return; }
    typer.finish?.();
    const q = ta.value;
    if (!q.trim()) return;
    ta.value = "";
    autosize();
    syncSend();
    $("#send").classList.remove("is-armed");
    ask(q);
    saveDraft();   // after ask(): the chat has a question now, so the draft is cleared
  });
  $("#scope").addEventListener("click", (e) => {
    const b = e.target.closest("[data-act]");
    if (!b) return;
    if (b.dataset.act === "unpin") unpin(b.dataset.id);
    if (b.dataset.act === "view-doc") openReader(b.dataset.id);
    if (b.dataset.act === "add-doc") openPalette("docs");
  });
  $("#system").addEventListener("change", (e) => setSystem(e.target.value));
  $("#upload-btn").addEventListener("click", pickFiles);
  $("#file-input").addEventListener("change", (e) => { uploadFiles([...e.target.files]); e.target.value = ""; });

  // sidebar
  $("#new-chat").addEventListener("click", newChat);
  $("#open-library").addEventListener("click", openLibrary);
  $("#chat-list").addEventListener("click", (e) => {
    const b = e.target.closest("[data-act]");
    if (!b) return;
    const { act, id } = b.dataset;
    if (act === "chat-open") openChat(id);
    else if (act === "chat-rename") startRename(id);
    else if (act === "chat-ask-delete") { state.confirmChat = id; renderChats(); $(".chat-confirm .mini-btn.ghost")?.focus(); }
    else if (act === "chat-cancel") { state.confirmChat = null; renderChats(); }
    else if (act === "chat-delete") deleteChat(id);
  });
  $("#chat-list").addEventListener("dblclick", (e) => {
    const b = e.target.closest(".chat-open");
    if (b) startRename(b.dataset.id);
  });
  $("#chat-list").addEventListener("submit", (e) => { e.preventDefault(); finishRename(true, true); });
  $("#chat-list").addEventListener("keydown", (e) => {
    if (e.key === "Escape" && e.target.matches(".chat-name")) { e.stopPropagation(); finishRename(false, true); }
  });
  // leaving the field keeps the name; a redraw that only moves focus to the new field does not count
  $("#chat-list").addEventListener("focusout", (e) => {
    if (e.target.matches(".chat-name")) setTimeout(() => { if (!document.activeElement?.matches(".chat-name")) finishRename(true); });
  });
  $("#nav-toggle").addEventListener("click", openNav);
  $("#nav-scrim").addEventListener("click", closeNav);
  $("#open-palette").addEventListener("click", () => openPalette());
  $("#chat-export").addEventListener("click", exportMenu);
  $("#open-keys").addEventListener("click", openKeys);
  $("#keys-close").addEventListener("click", closeKeys);

  // menus
  $("#menu").addEventListener("click", (e) => {
    const it = menu.items[Number(e.target.closest(".menu-item")?.dataset.k)];
    if (!it) return;
    closeMenu();
    it.run();
  });
  $("#menu").addEventListener("keydown", (e) => {
    const items = $$(".menu-item", e.currentTarget);
    const at = items.indexOf(document.activeElement);
    const to = { ArrowDown: (at + 1) % items.length, ArrowUp: (at - 1 + items.length) % items.length, Home: 0, End: items.length - 1 }[e.key];
    if (to !== undefined) { e.preventDefault(); items[to]?.focus(); }
    else if (e.key === "Tab") closeMenu();
  });
  document.addEventListener("pointerdown", (e) => {   // a press anywhere else closes the menu (its own button toggles it)
    if (menu.anchor && !e.target.closest("#menu") && !menu.anchor.contains(e.target)) closeMenu(false);
  }, true);

  // thread
  const th = thread();
  th.addEventListener("scroll", () => {
    stick = th.scrollHeight - th.scrollTop - th.clientHeight < 160;
    syncLatest();
    if (menu.anchor && th.contains(menu.anchor)) closeMenu(false);   // its button scrolled away from under it
  }, { passive: true });
  $("#to-latest").addEventListener("click", () => { stick = true; th.scrollTo({ top: th.scrollHeight, behavior: reduceMotion() ? "auto" : "smooth" }); });
  // a cover or a source's small page that cannot be loaded leaves its plain icon or an empty frame
  th.addEventListener("error", (e) => { if (e.target.tagName === "IMG") e.target.remove(); }, true);
  th.addEventListener("click", (e) => {
    const b = e.target.closest(".cite, .source, [data-act]");
    if (!b) return;
    const art = b.closest(".exchange");
    if (b.classList.contains("cite") || b.classList.contains("source")) {
      if (art) showCitation(Number(art.dataset.msg), Number(b.dataset.n));
      return;
    }
    const act = b.dataset.act;
    if (act === "suggest") offer(b.dataset.q, { pin: b.dataset.pin, from: b });
    else if (act === "starter") offer(b.dataset.q);
    else if (act === "retry") retry(art);
    else if (act === "trail") toggleTrail(art, b);
    else if (act === "copy-menu") copyMenu(art, b);
    else if (act === "again-menu") againMenu(art, b);
    else if (act === "read-page") readPage(b.dataset.doc, b.dataset.page);
    else if (act === "open-contents") { readPage(b.dataset.doc, 1); setSide("contents"); }
  });
  const warmCard = (e) => { const s = e.target.closest?.(".suggestion"); if (s) warmBrief(s.dataset.pin); };
  th.addEventListener("focusin", warmCard);
  th.addEventListener("pointerdown", warmCard);
  th.addEventListener("pointerover", (e) => {
    warmCard(e);
    if (e.pointerType === "touch") return;
    const b = e.target.closest(".cite, .source");
    if (!b) return;
    const art = b.closest(".exchange");
    const msg = Number(art?.dataset.msg);
    const n = Number(b.dataset.n);
    if (state.ev && state.ev.msgIndex === msg) {
      clearTimeout(lensState.hoverTimer);
      lensState.hoverTimer = setTimeout(() => {
        if (state.ev && state.ev.msgIndex === msg && state.ev.idx !== n - 1 && n - 1 < state.ev.list.length) { state.ev.idx = n - 1; showSource(); }
      }, 90);
    } else if (b.classList.contains("cite")) showPeek(b, msg, n);
  });
  th.addEventListener("pointerout", (e) => {
    if (e.target.closest(".cite, .source")) { hidePeek(); clearTimeout(lensState.hoverTimer); }
  });

  // loupe
  $("#ev-close").addEventListener("click", closeEvidence);
  $("#ev-prev").addEventListener("click", () => stepEvidence(-1));
  $("#ev-next").addEventListener("click", () => stepEvidence(1));
  $("#ev-mode").addEventListener("click", toggleMode);
  $("#ev-read").addEventListener("click", () => {
    const c = state.ev?.list[state.ev.idx];
    if (c) readCitation(state.ev.msgIndex, state.ev.idx + 1, c);
  });

  // reader
  $("#reader-close").addEventListener("click", closeReader);
  $("#reader-pin").addEventListener("click", () => {
    togglePin(reader.docId);
    if (!$("#library").hidden) renderLibrary();
  });
  $("#reader-contents").addEventListener("click", () => setSide(reader.side === "contents" ? null : "contents"));
  $("#reader-find").addEventListener("click", () => setSide(reader.side === "find" ? null : "find"));
  $("#outline").addEventListener("click", (e) => {
    const b = e.target.closest("[data-act]");
    if (!b) return;
    const key = b.closest(".ol-item")?.dataset.key;
    const act = b.dataset.act;
    if (act === "ol-retry") { state.outlines.delete(reader.docId); showOutline(); return; }
    if (act === "ol-ask") { askAboutSection(key); return; }
    if (act === "ol-toggle") reader.open[reader.open.has(key) ? "delete" : "add"](key);
    else if (act === "ol-go") { reader.sel = key; reader.open.add(key); readerNavigate(Number(b.dataset.page)); }
    drawOutline();
    $(`#outline .ol-item[data-key="${key}"] > .ol-row [data-act="${act}"]`)?.focus();   // the list was redrawn under the pointer
  });
  const findInput = $("#find-input");
  findInput.addEventListener("input", () => runFind(findInput.value));
  $("#find-form").addEventListener("submit", (e) => e.preventDefault());
  findInput.addEventListener("keydown", (e) => {
    if (["Enter", "ArrowDown", "ArrowUp"].includes(e.key)) {   // step through the passages without leaving the field
      e.preventDefault();
      const back = e.key === "ArrowUp" || (e.key === "Enter" && e.shiftKey);
      const f = reader.find;
      goFind(f.at < 0 ? (back ? f.hits.length - 1 : 0) : f.at + (back ? -1 : 1));
    } else if (e.key === "Escape") {
      e.stopPropagation();
      if (findInput.value) { findInput.value = ""; runFind(""); }
      else { setSide(null); $("#reader-find").focus(); }
    }
  });
  $("#find-list").addEventListener("click", (e) => {
    const b = e.target.closest(".find-hit");
    if (b) goFind(Number(b.dataset.k));
  });
  const pageInput = $("#reader-page-input");
  $("#reader-jump").addEventListener("submit", (e) => {
    e.preventDefault();
    const n = parseInt(pageInput.value, 10);
    if (n >= 1) readerNavigate(Math.min(n, reader.figures.length));
    pageInput.blur();
  });
  pageInput.addEventListener("focus", () => pageInput.select());
  pageInput.addEventListener("blur", () => { pageInput.value = reader.figures.length ? String(reader.page) : ""; });
  pageInput.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); pageInput.blur(); } });
  $("#reader-pages").addEventListener("load", (e) => pageLoaded(e.target), true);
  $("#reader-pages").addEventListener("error", (e) => e.target.closest(".vpage").classList.add("is-missing"), true);
  $("#reader-scroll").addEventListener("scroll", () => {
    if (!reader.programmatic) reader.userScrolled = true;
    if (reader.frame) return;
    reader.frame = requestAnimationFrame(() => { reader.frame = 0; syncReaderPage(); });
  }, { passive: true });
  const grip = $("#reader-grip");
  grip.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault();
    grip.setPointerCapture(e.pointerId);
    grip.classList.add("is-dragging");
    document.body.style.userSelect = "none";
    reader.drag = { right: $("#reader").getBoundingClientRect().right };
  });
  grip.addEventListener("pointermove", (e) => {
    if (!reader.drag) return;
    setReaderWidth(reader.drag.right + 10 - e.clientX, false);   // the column includes the reader's 10 px outer margin
  });
  const endDrag = () => {
    if (!reader.drag) return;
    reader.drag = null;
    grip.classList.remove("is-dragging");
    document.body.style.userSelect = "";
    store.set("folio.readerW", String(parseInt(getComputedStyle($("#app")).getPropertyValue("--reader-w"), 10) || ""));
  };
  grip.addEventListener("pointerup", endDrag);
  grip.addEventListener("pointercancel", endDrag);
  grip.addEventListener("dblclick", () => setReaderWidth(null));
  grip.addEventListener("keydown", (e) => {
    if (!["ArrowLeft", "ArrowRight"].includes(e.key)) return;
    e.preventDefault();
    setReaderWidth($("#reader").offsetWidth + (e.key === "ArrowLeft" ? 32 : -32));
  });
  $("#ev-viewport").addEventListener("click", toggleMode);
  $("#ev-dots").addEventListener("click", (e) => {
    const d = e.target.closest(".ev-dot");
    if (d && state.ev) { state.ev.idx = Number(d.dataset.k); showSource(); }
  });
  new ResizeObserver(() => layoutLens(false)).observe($("#ev-viewport"));

  // palette
  const pin_ = $("#palette-input");
  pin_.addEventListener("input", renderPalette);
  pin_.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); movePalette(1); }
    else if (e.key === "ArrowUp") { e.preventDefault(); movePalette(-1); }
    else if (e.key === "Enter") { e.preventDefault(); runPalette(); }
  });
  $("#palette-list").addEventListener("mousemove", (e) => {
    const it = e.target.closest(".palette-item");
    if (it && Number(it.dataset.i) !== palette.index) movePalette(Number(it.dataset.i) - palette.index);
  });
  $("#palette-list").addEventListener("click", (e) => {
    const it = e.target.closest(".palette-item");
    if (it) runPalette(Number(it.dataset.i));
  });
  $("#backdrop").addEventListener("click", () => { closePalette(); closeLibrary(); closeKeys(); });

  // library
  $("#library-close").addEventListener("click", closeLibrary);
  $("#library-upload").addEventListener("click", pickFiles);
  $("#library-search").addEventListener("input", (e) => { state.libQuery = e.target.value; renderLibrary(); });
  $("#library-tabs").addEventListener("click", (e) => {
    const b = e.target.closest("button[data-tab]");
    if (b) { state.libTab = b.dataset.tab; renderLibrary(); }
  });
  // a document without a page image keeps its plain icon
  $("#library-list").addEventListener("error", (e) => { if (e.target.tagName === "IMG") e.target.remove(); }, true);
  $("#library-list").addEventListener("click", (e) => {
    const b = e.target.closest("[data-act]");
    if (!b) return;
    const { act, id } = b.dataset;
    if (act === "view-doc") { closeLibrary(); openReader(id, { pin: true }); }
    else if (act === "doc-pin") { togglePin(id); renderLibrary(); }
    else if (act === "doc-ask-remove") { state.confirmDoc = id; renderLibrary(); $(".lib-confirm .mini-btn.ghost")?.focus(); }
    else if (act === "doc-cancel") { state.confirmDoc = null; renderLibrary(); }
    else if (act === "doc-remove") removeDoc(id);
    else if (act === "doc-cat") editCategory(id);
    else if (act === "cat-pick") setCategory(id, b.dataset.cat);
    else if (act === "cat-cancel") { state.catDoc = null; renderLibrary(); }
  });
  $("#library-list").addEventListener("submit", (e) => {
    e.preventDefault();
    setCategory(e.target.dataset.id, $(".cat-input", e.target)?.value);
  });
  $("#library-list").addEventListener("keydown", (e) => {
    if (e.key === "Escape" && e.target.matches(".cat-input")) { e.stopPropagation(); state.catDoc = null; renderLibrary(); }
  });
  $("#library-cats").addEventListener("scroll", syncCatScroll, { passive: true });
  $("#library-cats").addEventListener("wheel", (e) => {   // a mouse wheel scrolls the row sideways
    const row = e.currentTarget;
    if (Math.abs(e.deltaY) <= Math.abs(e.deltaX) || row.scrollWidth <= row.clientWidth) return;
    e.preventDefault();
    row.scrollLeft += e.deltaY;
  }, { passive: false });
  $("#cats-prev").addEventListener("click", () => $("#library-cats").scrollBy({ left: -$("#library-cats").clientWidth * 0.7, behavior: "smooth" }));
  $("#cats-next").addEventListener("click", () => $("#library-cats").scrollBy({ left: $("#library-cats").clientWidth * 0.7, behavior: "smooth" }));
  $("#library-cats").addEventListener("click", (e) => {
    const b = e.target.closest(".cat-chip");
    if (!b) return;
    state.libCat = { all: "", none: NO_CATEGORY }[b.dataset.kind] ?? b.dataset.cat;
    renderLibrary();
    $("#library-cats [aria-pressed='true']")?.scrollIntoView({ block: "nearest", inline: "nearest", behavior: "smooth" });
  });

  // drop a PDF anywhere
  let depth = 0;
  const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
  window.addEventListener("dragenter", (e) => { if (!hasFiles(e)) return; depth++; $("#dropzone").hidden = false; });
  window.addEventListener("dragover", (e) => { if (hasFiles(e)) e.preventDefault(); });
  window.addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); if (!depth) $("#dropzone").hidden = true; });
  window.addEventListener("drop", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    depth = 0;
    $("#dropzone").hidden = true;
    uploadFiles([...e.dataTransfer.files]);
  });
  // or paste one: a PDF copied in Finder or Explorer is added like a dropped one (pasted text is left alone)
  document.addEventListener("paste", (e) => {
    const files = [...(e.clipboardData?.files || [])].filter((f) => f.type === "application/pdf" || /\.pdf$/i.test(f.name));
    if (!files.length) return;
    e.preventDefault();
    uploadFiles(files);
  });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && state.unseen) { state.unseen = false; renderTitle(); }
  });

  // keyboard
  document.addEventListener("keydown", (e) => {
    const el = document.activeElement;
    // a focused radio (the Routed/Vector/Tree switch) is not a text field: the shortcuts still apply
    const typing = el && ((/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) && el.type !== "radio") || el.isContentEditable);
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      $("#palette").hidden ? openPalette() : closePalette();
      return;
    }
    // with a document open, find searches the document, wherever the focus is: its pages are images, so the browser's
    // own find sees none of their words. A second press, from the find box, goes to the browser's find.
    if ((isMac ? e.metaKey && !e.ctrlKey : e.ctrlKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "f" && readerOpen()
      && el !== $("#find-input") && $("#palette").hidden && $("#library").hidden && $("#keys").hidden) {
      e.preventDefault();
      setSide("find");
      return;
    }
    if (e.key === "Escape") {
      if (menu.anchor) closeMenu();
      else if (!$("#palette").hidden) closePalette();
      else if (!$("#keys").hidden) closeKeys();
      else if (!$("#library").hidden) closeLibrary();
      else if (!$("#peek").hidden) hidePeek();
      else if (state.ev) closeEvidence();
      else if ($("#app").dataset.nav === "open") closeNav();
      else if (readerOpen() && $("#reader").contains(el)) closeReader();
      else if (state.busy && el === $("#question")) stopAnswer();
      return;
    }
    if (typing || e.metaKey || e.ctrlKey || e.altKey || !$("#palette").hidden || !$("#library").hidden || !$("#keys").hidden) return;
    if (e.key === "/") { e.preventDefault(); $("#question").focus(); }
    else if (e.key === "?") { e.preventDefault(); openKeys(); }
    else if (e.key.toLowerCase() === "l") { e.preventDefault(); openLibrary(); }
    else if (state.ev && e.key === "ArrowRight") { e.preventDefault(); stepEvidence(1); }
    else if (state.ev && e.key === "ArrowLeft") { e.preventDefault(); stepEvidence(-1); }
  });
  window.addEventListener("resize", () => { hidePeek(); closeMenu(false); syncLatest(); if (!$("#library").hidden) syncCatScroll(); });
  new ResizeObserver(() => setPlaceholder()).observe($("#question"));
}

async function init() {
  $("#kbd-k").textContent = isMac ? "⌘K" : "Ctrl K";
  $$("[data-mod]").forEach((el) => { el.textContent = isMac ? "⌘" : "Ctrl"; });
  $$("#system input").forEach((r) => { r.parentElement.title = SYSTEMS[r.value].hint; });
  setSystem(store.get("folio.system") || "C", false);
  const w = parseInt(store.get("folio.readerW"), 10);
  if (w) $("#app").style.setProperty("--reader-w", `${w}px`);
  bind();
  renderThread();
  renderScope();
  await Promise.all([loadDocs().then(restoreDraft), loadChats(), pollHealth()]);   // before the next paint: no flash of the first screen
  watchHealth();
  setInterval(() => { if (document.visibilityState === "visible") loadChats(); }, 30000);
  if (matchMedia("(min-width: 861px)").matches) $("#question").focus();
}

init();
