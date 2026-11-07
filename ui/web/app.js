// CtrlAsk: the web app over the RAG API (same origin). Chat with streamed, cited answers; the loupe shows each cited
// block on its page; library, uploads, saved chats and a command palette. No build step, no dependencies.
import {
  escapeHtml, numberLiveCites, uniqueCitations, stripCites, renderMarkdown, parseSSE, lensTransform,
  relativeTime, formatCost, formatSeconds, newId, pathLabel, matchScore, displayTitle,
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
  busy: null,        // the answer being streamed: {controller, msgIndex, text, el}
  failed: new Map(), // msgIndex -> error text, for questions whose answer failed
  ev: null,          // the loupe: {msgIndex, list, idx, mode}
  confirmChat: null, renameChat: null, confirmDoc: null,
  libTab: "all", libQuery: "", libCat: "", catDoc: null,
  health: null,
};

const store = {
  get(k) { try { return localStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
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

async function loadDocs() {
  try { state.docs = (await api("/documents")).map((d) => ({ ...d, title: displayTitle(d.title) })); } catch { return; }
  state.docMap = new Map(state.docs.map((d) => [d.doc_id, d]));
  state.pinned = state.pinned.filter((id) => state.docMap.has(id));
  renderLibCount();
  renderScope();
  if (!state.messages.length && !state.busy) renderThread();
  if (!$("#library").hidden) renderLibrary();
}

async function pollHealth() {
  try {
    const h = await api("/health");
    const changed = state.health && h.documents !== state.health.documents;
    state.health = h;
    renderSpend();
    if (changed) loadDocs();
  } catch { /* the API is restarting */ }
}

async function loadChats() {
  try { state.chats = await api("/conversations?limit=60"); } catch { state.chats = []; }
  renderChats();
  renderTitle();
}

// ================================================================== rendering: sidebar
function renderChats() {
  const html = state.chats.map((c) => {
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
  }).join("");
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

function renderTitle() {
  const saved = state.chats.find((c) => c.conv_id === state.convId)?.title;
  const first = state.messages.find((m) => m.role === "user")?.content;
  const title = saved || first || "New chat";
  $("#chat-title").textContent = title;
  document.title = title === "New chat" ? "CtrlAsk · answers with their sources" : `${title} · CtrlAsk`;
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
  syncSend();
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
        <span class="doc">${escapeHtml(d.num_pages ? `${d.title} · ${d.num_pages} pages` : d.title)}</span><span class="q">${escapeHtml(STARTERS[i])}</span>
      </button>`).join("")}
    </div>
  </section>`;
}

function answerHTML(a, question) {
  const res = a.result || {};
  const cites = uniqueCitations(res.citations);
  const body = renderMarkdown(a.rendered || numberLiveCites(a.content || ""));
  const sources = cites.length ? `<div class="sources" aria-label="Sources">${cites.map((c, k) => `
    <button type="button" class="source" data-n="${k + 1}">
      <span class="n">${k + 1}</span>
      <span class="d">${escapeHtml(docTitle(c.doc_id))}</span>
      <span class="p">PAGE ${c.page}${c.in_context ? "" : ' · <span class="warn">NOT IN CONTEXT</span>'}</span>
      <span class="s">${escapeHtml(sourceSnippet(c))}</span>
    </button>`).join("")}</div>` : "";
  const deep = res.path && res.path !== "fast";
  const meta = res.path ? `<div class="meta">
      <span class="path${deep ? " deep" : ""}"><i></i>${escapeHtml([SYSTEMS[res.system]?.name, pathLabel(res.path)].filter(Boolean).join(" · "))}</span>
      <span>${formatSeconds(res.latency)}</span><span>${formatCost(res.cost)}</span>
      <span class="spacer"></span>
      <button type="button" class="meta-btn" data-act="copy">${icon("copy")}<span>Copy</span></button>
    </div>` : "";
  const sq = res.standalone_question;
  const searched = sq && norm(sq) !== norm(question) ? `<div class="searched">Searched as <b>${escapeHtml(sq)}</b></div>` : "";
  return `<div class="answer">${body}</div>${sources}${meta}${searched}`;
}

function errorHTML(text) {
  return `<div class="error-card" role="alert">${icon("alert")}<div class="body"><div>${escapeHtml(text)}</div>
    <div class="acts"><button type="button" class="btn-soft" data-act="retry">${icon("retry")}<span>Try again</span></button></div></div></div>`;
}

function renderThread() {
  const inner = $("#thread-inner");
  if (!state.messages.length) {
    inner.innerHTML = heroHTML();
    renderTitle();
    return;
  }
  const out = [];
  state.messages.forEach((m, i) => {
    if (m.role !== "user") return;
    const a = state.messages[i + 1]?.role === "assistant" ? state.messages[i + 1] : null;
    const pending = !a && state.busy?.msgIndex === i;
    const fail = !a && !pending ? state.failed.get(i) : null;
    out.push(`<article class="exchange" data-msg="${a ? i + 1 : i}" data-q="${i}">
      <h2 class="question">${escapeHtml(m.content)}</h2>
      ${a ? answerHTML(a, m.content) : pending ? liveHTML() : fail ? errorHTML(fail) : ""}
    </article>`);
  });
  inner.innerHTML = out.join("");
  if (state.busy) {
    state.busy.el = $(`article[data-q="${state.busy.msgIndex}"]`);
    paintLive();
  }
  renderTitle();
  markActive();
}

function liveHTML() {
  return `<div class="status" role="status"><span class="steps"><b class="on"></b><b></b><b></b></span><span class="label"></span></div>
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
  state.busy = { controller, msgIndex, text: "", phase: "start", el: null };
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
    if (state.busy?.controller === controller) state.busy = null;
    setBusy(false);
  }
}

function finish(res) {
  const i = state.busy.msgIndex;
  state.busy = null;
  state.messages.splice(i + 1, 0, { role: "assistant", content: res.answer, rendered: res.rendered, result: res });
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

// ================================================================== chats
function showChat(id, messages = [], pinned = []) {
  state.convId = id;
  state.messages = messages;
  state.pinned = pinned;
  state.lastPinned = new Set(pinned);
  state.failed.clear();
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
  q.value = "";
  autosize();
  syncSend();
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
  const url = `/page/${encodeURIComponent(c.doc_id)}/${c.page}`;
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

// ================================================================== palette (⌘K)
const palette = { mode: "all", items: [], index: 0, returnFocus: null };

function openPalette(mode = "all") {
  closeLibrary();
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
  if ($("#library").hidden) $("#backdrop").hidden = true;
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
      ...Object.entries(SYSTEMS).map(([k, s]) => ({ icon: "search", t: `Answer with ${s.name}`, d: s.hint, kw: "system mode", tag: state.system === k ? "on" : "", run: () => setSystem(k) })),
    ].map((a) => ({ ...a, score: matchScore(`${a.t} ${a.kw}`, q) })).filter((a) => a.score);
    if (actions.length) groups.push(["Actions", q ? actions.sort((a, b) => b.score - a.score) : actions.slice(0, 3)]);
  }
  let docs = state.docs.map((d) => ({ d, score: matchScore(`${d.title} ${d.category || ""} ${d.doc_id}`, q) })).filter((x) => x.score);
  if (q) docs.sort((a, b) => b.score - a.score);
  else docs.sort((a, b) => (state.pinned.includes(b.d.doc_id) - state.pinned.includes(a.d.doc_id)) || (b.d.removable - a.d.removable));
  docs = docs.slice(0, palette.mode === "docs" ? 12 : 7).map(({ d }) => ({
    icon: "file", t: d.title, d: `${d.num_pages || "?"} pages · ${d.removable ? "uploaded" : "built-in"}${d.category ? ` · ${d.category}` : ""}`,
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
  if ($("#palette").hidden) $("#backdrop").hidden = true;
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
    return `<li class="lib-row${edit ? " is-editing" : ""}">
      <span class="ico${d.removable ? " mine" : ""}" aria-hidden="true">${icon("file")}<img src="/page/${encodeURIComponent(d.doc_id)}/1" alt="" loading="lazy" decoding="async"></span>
      <span class="tline"><button type="button" class="t" data-act="view-doc" data-id="${d.doc_id}">${highlight(d.title, q)}</button>${tag}</span>
      <span class="lib-acts">${acts}</span>
      <span class="d"><span class="m">${d.num_pages || "?"} PAGES · ${d.removable ? "UPLOADED" : "BUILT-IN"}</span>${d.description ? ` · ${highlight(d.description, q)}` : ""}</span>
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
  if (reader.docId === id) closeReader();
  unpin(id);
  await loadDocs();
  toast({ title: "Removed from your library", body: title });
}

// ================================================================== the reader: a document beside the conversation
const reader = { docId: null, figures: [], frame: 0, target: null, userScrolled: false, drag: null };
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
  const id = encodeURIComponent(d.doc_id);
  const pages = $("#reader-pages");
  pages.style.removeProperty("--page-ar");
  pages.innerHTML = Array.from({ length: n }, (_, k) =>
    `<figure class="vpage" data-n="${k + 1}"><img alt="Page ${k + 1} of ${escapeHtml(d.title)}" src="/page/${id}/${k + 1}" loading="lazy" decoding="async"></figure>`).join("");
  reader.figures = $$(".vpage", pages);
  $("#reader-scroll").scrollTop = 0;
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
  reader.figures = [];
  reader.docId = null;
  reader.target = null;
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
  $("#reader-page").textContent = reader.figures.length ? `Page ${n} of ${reader.figures.length}` : "";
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
      <button type="button" class="icon-btn on-ink tx" aria-label="Dismiss">${icon("x")}</button>`;
    li.querySelector(".tx").onclick = handle.dismiss;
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
  if (!o.persistent) handle.dismissLater(4800);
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

async function copyAnswer(article, btn) {
  const a = state.messages[Number(article.dataset.msg)];
  if (!a) return;
  try {
    await navigator.clipboard.writeText(stripCites(a.rendered || a.content));
    btn.innerHTML = `${icon("check")}<span>Copied</span>`;
    setTimeout(() => { btn.innerHTML = `${icon("copy")}<span>Copy</span>`; }, 1600);
  } catch {
    toast({ kind: "error", title: "Copying is blocked in this browser" });
  }
}

// ================================================================== wiring
function bind() {
  // composer
  const ta = $("#question");
  ta.addEventListener("input", () => { autosize(); syncSend(); });
  ta.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#composer").requestSubmit(); }
  });
  $("#composer").addEventListener("submit", (e) => {
    e.preventDefault();
    if (state.busy) { stopAnswer(); return; }
    const q = ta.value;
    if (!q.trim()) return;
    ta.value = "";
    autosize();
    syncSend();
    ask(q);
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

  // thread
  const th = thread();
  th.addEventListener("scroll", () => { stick = th.scrollHeight - th.scrollTop - th.clientHeight < 160; }, { passive: true });
  th.addEventListener("click", (e) => {
    const b = e.target.closest(".cite, .source, [data-act]");
    if (!b) return;
    const art = b.closest(".exchange");
    if (b.classList.contains("cite") || b.classList.contains("source")) {
      if (art) showCitation(Number(art.dataset.msg), Number(b.dataset.n));
      return;
    }
    const act = b.dataset.act;
    if (act === "suggest") {
      state.pinned = [b.dataset.pin];
      renderScope();
      ask(b.dataset.q);
    } else if (act === "copy") copyAnswer(art, b);
    else if (act === "retry") retry(art);
  });
  th.addEventListener("pointerover", (e) => {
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
  $("#backdrop").addEventListener("click", () => { closePalette(); closeLibrary(); });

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
    if (e.key === "Escape") {
      if (!$("#palette").hidden) closePalette();
      else if (!$("#library").hidden) closeLibrary();
      else if (!$("#peek").hidden) hidePeek();
      else if (state.ev) closeEvidence();
      else if ($("#app").dataset.nav === "open") closeNav();
      else if (readerOpen() && $("#reader").contains(el)) closeReader();
      else if (state.busy && el === $("#question")) stopAnswer();
      return;
    }
    if (typing || e.metaKey || e.ctrlKey || e.altKey || !$("#palette").hidden || !$("#library").hidden) return;
    if (e.key === "/") { e.preventDefault(); $("#question").focus(); }
    else if (e.key.toLowerCase() === "l") { e.preventDefault(); openLibrary(); }
    else if (state.ev && e.key === "ArrowRight") { e.preventDefault(); stepEvidence(1); }
    else if (state.ev && e.key === "ArrowLeft") { e.preventDefault(); stepEvidence(-1); }
  });
  window.addEventListener("resize", () => { hidePeek(); if (!$("#library").hidden) syncCatScroll(); });
  new ResizeObserver(() => setPlaceholder()).observe($("#question"));
}

async function init() {
  $("#kbd-k").textContent = isMac ? "⌘K" : "Ctrl K";
  $$("#system input").forEach((r) => { r.parentElement.title = SYSTEMS[r.value].hint; });
  setSystem(store.get("folio.system") || "C", false);
  const w = parseInt(store.get("folio.readerW"), 10);
  if (w) $("#app").style.setProperty("--reader-w", `${w}px`);
  bind();
  renderThread();
  renderScope();
  await Promise.all([loadDocs(), loadChats(), pollHealth()]);
  setInterval(pollHealth, 10000);
  setInterval(() => { if (document.visibilityState === "visible") loadChats(); }, 30000);
  if (matchMedia("(min-width: 861px)").matches) $("#question").focus();
}

init();
