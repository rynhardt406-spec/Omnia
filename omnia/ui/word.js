"use strict";
// The Bible page: a chapter on the left, what goes with it on the right.
const W = {
  books: [], sections: [], versions: [], version: "", beside: "",
  at: null,              // the open chapter {b, c}
  ch: null,              // its text, highlights and notes, as Bridge.chapter gave them
  sel: null,             // chosen verses {a, z}, and {phrase, nth, version} if only some words
  tab: "notes", picking: null, adding: null, back: [], opens: 0,
  progress: null, memory: [], mine: [], filter: "", refs: null, said: null, found: null, shown: "", busy: "",
};
const N = {b: 0, c: 0, a: 0, z: 0, base: "", dirty: false, saving: null, timer: 0, since: 0, failed: "", said: "", aims: 0};
const COLOURS = ["yellow", "green", "blue", "purple", "red"];
const verseNote = el("textarea", {id: "versenote", class: "om-write", spellcheck: "false", "aria-label": "Note"});
const wp = {};
const chapterName = (b, c) => `${W.books[b].short} ${c}`;
const refName = (b, c, a, z) => chapterName(b, c) + (a ? ":" + (z > a ? `${a}-${z}` : a) : "");
const oops = e => say(e.message, true);
const button = (label, onclick, props = {}) => el("button", {class: "om-btn", onclick, ...props}, label);

// ---------- opening a chapter
async function openChapter(b, c, a = 0, z = a, keep = true) {
  const n = ++W.opens;
  if (!await flushNote()) return false;
  let ch;
  try { ch = await call("chapter", b, c, W.version, W.beside); } catch (e) { oops(e); return false; }
  if (n !== W.opens) return false;  // another chapter was picked meanwhile
  const moved = !W.at || W.at.b !== b || W.at.c !== c;
  if (moved && W.at && keep) W.back = [...W.back.slice(-30), {...W.at, a: W.sel?.a || 0, z: W.sel?.z || 0}];
  Object.assign(W, {at: {b, c}, ch, sel: a ? {a, z} : null, picking: null, adding: null});
  if (moved) W.refs = W.said = null;
  if (page !== "word") return true;
  S.word = S.word === "read today" || S.word.endsWith("to read") ? S.word : chapterName(b, c);
  side();
  await aimNote();
  repaint();
  if (a) wp.scroll.querySelector(`[data-v="${a}"]`)?.scrollIntoView({block: "center"});
  else if (moved) wp.scroll.scrollTop = 0;
  loadTab();
  return true;
}
const goTo = p => openChapter(p.b, p.c, p.a, p.z);
function turn(n) {
  if (!W.at) return;
  let {b, c} = W.at;
  c += n;
  if (c < 1) { if (!b) return; c = W.books[--b].counts.length; }
  else if (c > W.books[b].counts.length) { if (b === W.books.length - 1) return; b++; c = 1; }
  return openChapter(b, c, 0, 0, false);
}
function goBack() { const p = W.back.pop(); if (p) openChapter(p.b, p.c, p.a, p.z, false); }
// The notes changed, here or in Obsidian: show what is new.
async function reloadChapter() {
  if (!W.at) return;
  const n = W.opens, {b, c} = W.at, had = W.versions.join();
  try {
    const all = await call("bible"), ch = await call("chapter", b, c, W.version, W.beside);
    if (n !== W.opens) return;
    if (all.versions.join() !== had && !W.adding) return start(true);
    W.ch = ch;
    if (!N.dirty && !N.saving) { N.base = noteText(); swap(verseNote, N.base); }
  } catch (e) { return oops(e); }
  if (page === "word") { repaint(); loadTab(); }
}
async function start(again = false) {
  try {
    const all = await call("bible");
    Object.assign(W, {books: all.books, sections: all.sections, versions: all.versions, version: all.version, beside: all.beside});
    if (!W.at || again) await openChapter(...(W.at ? [W.at.b, W.at.c] : [all.at.b, all.at.c]), 0, 0, false);
  } catch (e) { oops(e); }
}
function readIn(version, beside = W.beside) {
  if (beside === version) beside = "";
  Object.assign(W, {version, beside});
  if (W.sel?.phrase) W.sel = {a: W.sel.a, z: W.sel.z};
  W.refs = null;
  return openChapter(W.at.b, W.at.c, W.sel?.a, W.sel?.z);
}
const compare = () => readIn(W.version, W.beside ? "" : W.versions.find(v => v !== W.version) || "");

// ---------- the text
// The words of a verse, cut where a highlight begins or ends.
function pieces(text, marks) {
  const paint = Array(text.length).fill("");
  for (const m of marks) {
    if (!m.phrase) { paint.fill(m.color); continue; }
    const rx = new RegExp(m.phrase.split(/\s+/).map(w => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+"), "g");
    let hit, n = 0;
    while ((hit = rx.exec(text)) && ++n < m.nth);
    if (hit) paint.fill(m.color, hit.index, hit.index + hit[0].length);
  }
  const out = [];
  for (let i = 0, j; i < text.length; i = j) {
    for (j = i; j < text.length && paint[j] === paint[i]; j++);
    out.push(paint[i] ? el("mark", {class: paint[i]}, text.slice(i, j)) : text.slice(i, j));
  }
  return out;
}
function verses() {
  const cols = W.ch.columns, {marks, notes} = W.ch, numbers = [...new Set(cols.flatMap(c => c.verses.map(v => v.n)))].sort((a, b) => a - b);
  if (!numbers.length) return [el("p", {class: "none"}, `${chapterName(W.at.b, W.at.c)} is not in ${W.version}.`)];
  return [cols.length > 1 && el("div", {class: "versions"}, ...cols.map(c => el("span", {}, c.version))), ...numbers.flatMap(n => {
    const over = marks.filter(m => m.a <= n && n <= m.z), noted = notes.some(x => x.a <= n && n <= x.z);
    const found = cols.map(c => c.verses.find(v => v.n === n));
    return [found[0]?.head && el("h3", {}, found[0].head),
      el("div", {class: "verse", "data-v": n},
        ...cols.map((c, i) => el("p", {"data-version": c.version},
          el("sup", {class: noted ? "noted" : "", title: noted ? "Has a note" : null}, n),
          el("span", {class: "vt"}, ...pieces(found[i]?.text || "", over.filter(m => !m.phrase || m.version === c.version || !m.version))))))];
  })].filter(Boolean);
}
function markChosen() {
  for (const v of wp.scroll.querySelectorAll(".verse")) {
    const on = W.sel && !W.sel.phrase && +v.dataset.v >= W.sel.a && +v.dataset.v <= W.sel.z;
    v.classList.toggle("chosen", !!on);
  }
}
async function choose(sel) {
  W.sel = sel;
  markChosen();
  tools();
  await aimNote();
  if (W.tab === "refs") W.refs = null;
  loadTab();
}
// A click takes a verse, Shift+click a run of them, and dragging takes words.
function onPick(e) {
  if (e.button || !W.ch) return;
  const sel = getSelection(), verse = e.target.closest(".verse");
  if (!sel.isCollapsed && sel.toString().trim()) {
    const r = sel.getRangeAt(0), from = verseAt(r.startContainer), to = verseAt(r.endContainer);
    if (from && to) {
      if (from.n !== to.n) { sel.removeAllRanges(); return choose({a: Math.min(from.n, to.n), z: Math.max(from.n, to.n)}); }
      const text = from.vt.textContent, len = (node, off) => { const x = document.createRange(); x.setStart(from.vt, 0); x.setEnd(node, off); return x.toString().length; };
      let a = from.vt.contains(r.startContainer) ? len(r.startContainer, r.startOffset) : 0;
      let z = from.vt.contains(r.endContainer) ? len(r.endContainer, r.endOffset) : text.length;
      const letter = i => /[\p{L}\p{N}'’]/u.test(text[i] || "");
      while (a < z && !letter(a)) a++;
      while (z > a && !letter(z - 1)) z--;
      while (a > 0 && letter(a - 1)) a--;    // whole words
      while (z < text.length && letter(z)) z++;
      if (z > a) {
        const raw = text.slice(a, z), flat = s => s.replace(/\s+/g, " ");
        const nth = flat(text.slice(0, a)).split(flat(raw)).length;
        return choose(a === 0 && z >= text.trimEnd().length - 1 ? {a: from.n, z: from.n} : {a: from.n, z: from.n, phrase: flat(raw), nth, version: from.vt.parentNode.dataset.version});
      }
    }
  }
  if (!verse) return;
  const n = +verse.dataset.v, s = W.sel;
  if (e.shiftKey && s) choose({a: Math.min(s.a, n), z: Math.max(s.z, n)});
  else choose(s && !s.phrase && s.a === n && s.z === n ? null : {a: n, z: n});
}
function verseAt(node) {
  const e = node.nodeType === 1 ? node : node.parentElement, verse = e.closest(".verse");
  return verse && {n: +verse.dataset.v, vt: e.closest("p")?.querySelector(".vt") || verse.querySelector(".vt")};
}
const colour = c => {
  if (!W.sel) return say("Choose a verse first.");
  const {a, z, phrase = "", nth = 1, version = W.version} = W.sel;
  getSelection().removeAllRanges();
  return act("highlight", W.at.b, W.at.c, a, z, c, phrase, nth, version);
};
function copyVerses() {
  const {a, z, phrase} = W.sel, text = phrase || W.ch.columns[0].verses.filter(v => v.n >= a && v.n <= z).map(v => v.text.replace(/\n/g, " ")).join(" ");
  call("copy", `“${text}” ${refName(W.at.b, W.at.c, a, z)} (${W.sel.version || W.version})`).then(() => say("Copied"), oops);
}
const learn = () => W.sel ? act("memorise", W.at.b, W.at.c, W.sel.a, W.sel.z, W.version) : say("Choose a verse first.");
const toggleRead = () => act("mark_read", W.at.b, W.at.c, W.ch.read !== S.today);

// ---------- the note being written
const noteText = () => W.ch?.notes.find(n => n.a === N.a && n.z === N.z)?.text || "";
verseNote.oninput = e => {
  if (!e.isComposing && (e.inputType === "insertLineBreak" || /\s$/.test(e.data || ""))) undoStop(verseNote);
  const now = Date.now();
  if (!N.dirty) N.since = now;
  N.dirty = true;
  noteLater(Math.max(0, Math.min(700, N.since + 5000 - now)));
  noteState();
};
verseNote.onblur = () => { if (N.dirty) saveNote(); };
verseNote.onkeydown = e => {
  if (e.key === "Escape") verseNote.blur();
  else if (e.ctrlKey && e.key === "s") { saveNote(); e.preventDefault(); }
};
const noteLater = ms => { clearTimeout(N.timer); N.timer = setTimeout(saveNote, ms); };
const saveNote = () => N.saving ||= saveNoteOnce().finally(() => { N.saving = null; if (N.dirty) noteLater(N.failed ? 5000 : 700); noteState(); });
async function saveNoteOnce() {
  if (!N.dirty) return;
  const sent = N.sent = verseNote.value;
  N.dirty = false;
  N.since = Date.now();
  try {
    const r = await call("save_verse_note", N.b, N.c, N.a, N.z, N.base, sent);
    if (verseNote.value === sent && r.text.trim() !== sent.trim()) { N.base = r.text; swap(verseNote, r.text); } else N.base = sent;
    N.failed = "";
    N.said = r.merged ? "saved, with what was changed in Obsidian" : "saved";
  } catch (e) { N.dirty = true; N.failed = e.message; }
}
async function flushNote() {
  while (N.dirty || N.saving) {
    await saveNote();
    if (N.failed) { say("Not saved: " + N.failed, true); return false; }
  }
  return true;
}
// Point the note at the chosen verses, or at the whole chapter.
async function aimNote() {
  const a = W.sel?.a || 0, z = W.sel?.z || 0, {b, c} = W.at, n = ++N.aims;
  if (N.b === b && N.c === c && N.a === a && N.z === z && (N.dirty || N.saving)) return;
  const wrote = N.dirty || N.saving;
  if (!await flushNote() || n !== N.aims) return;
  if (wrote) { const ch = await call("chapter", b, c, W.version, W.beside); if (n !== N.aims) return; W.ch = ch; repaint(); }
  Object.assign(N, {b, c, a, z, said: ""});
  N.base = noteText();
  verseNote.value = N.base;
  verseNote.scrollTop = 0;
  noteState();
  drawTab();
}
function noteState() {
  if (!wp.noteFor) return;
  wp.noteFor.textContent = W.at ? refName(N.b, N.c, N.a, N.z) : "";
  verseNote.placeholder = N.a ? "What do you see in this verse?" : "Notes on the whole chapter. Click a verse to write about that one.";
  wp.noteState.className = "om-r " + (N.failed ? "om-late" : "om-muted");
  wp.noteState.textContent = N.failed ? "Not saved: " + N.failed : N.dirty || N.saving ? "saving…" : N.said || "saves by itself";
}
const writeNote = () => { showTab("notes"); verseNote.focus(); };

// ---------- the page
const TABS = [["notes", "Notes"], ["refs", "Links"], ["mine", "Saved"], ["plan", "Plan"], ["memory", "Learn"], ["found", "Found"]];
function wordPage() {
  wp.bar = el("header", {class: "bar"});
  wp.scroll = el("div", {class: "scripture", onmouseup: onPick, tabindex: -1});
  wp.tools = el("footer", {class: "tools"});
  wp.tabs = el("header", {class: "tabs", role: "tablist"});
  wp.body = el("div", {class: "study"});
  wp.noteFor = el("b", {});
  wp.noteState = el("span", {role: "status"});
  wp.noteBox = el("div", {class: "notebox"}, el("div", {class: "notehead"}, wp.noteFor, wp.noteState), verseNote);
  wp.under = el("div", {});
  W.shown = "";
  requestAnimationFrame(repaint);
  return [el("section", {class: "om-panel reader", "aria-label": "Bible"}, wp.bar, wp.scroll, wp.tools),
    el("section", {class: "om-panel", "aria-label": "Study"}, wp.tabs, wp.body)];
}
function repaint() {
  if (!wp.bar || !W.at || !W.ch || page !== "word") return;
  drawBar();
  const what = W.adding ? "add" + JSON.stringify([W.adding, W.busy]) : !W.versions.length ? "none" + W.busy : W.picking ? "pick" + JSON.stringify([W.picking, W.progress?.read, W.at]) : JSON.stringify([W.at, W.version, W.beside, W.ch.columns, W.ch.marks, W.ch.notes.map(n => [n.a, n.z])]);
  if (what !== W.shown) {
    const top = wp.scroll.scrollTop, same = W.shown[0] === what[0];
    W.shown = what;
    wp.scroll.className = "scripture" + (W.adding || W.picking || !W.versions.length ? " panelled" : W.beside ? " two" : "");
    wp.scroll.replaceChildren(...(W.adding ? addForm() : !W.versions.length ? welcome() : W.picking ? picker() : verses()));
    wp.scroll.scrollTop = same ? top : 0;
  }
  markChosen();
  tools();
  drawTabs();
  drawTab();
  noteState();
}
function drawBar() {
  const read = W.ch.read, seg = (...kids) => el("div", {class: "seg"}, ...kids);
  wp.bar.replaceChildren(
    el("h2", {}, el("button", {class: "chapter", "aria-expanded": String(!!W.picking), title: "Choose a book and chapter", onclick: openPicker}, chapterName(W.at.b, W.at.c) + " ▾")),
    ...(W.back.length ? [button("Back", goBack, {title: `Back to ${chapterName(W.back.at(-1).b, W.back.at(-1).c)}`})] : []),
    seg(button("‹", () => turn(-1), {"aria-label": "Chapter before"}), button("›", () => turn(1), {"aria-label": "Next chapter"})),
    seg(...W.versions.map(v => button(v, () => readIn(v), {"aria-pressed": String(v === W.version)})), button("+", () => { W.adding = {}; repaint(); }, {title: "Add a Bible from an EPUB", "aria-label": "Add a Bible"})),
    W.versions.length > 1 && button("Compare", compare, {"aria-pressed": String(!!W.beside)}) || "",
    W.beside && W.versions.length > 2 ? seg(...W.versions.filter(v => v !== W.version).map(v => button(v, () => readIn(W.version, v), {"aria-pressed": String(v === W.beside), title: `Show ${v} beside ${W.version}`}))) : "",
    button(read === S.today ? "✓ Read" : "Mark read", toggleRead, {"aria-pressed": String(read === S.today), title: read ? "Last read " + (read === S.today ? "today" : nice(read)) : "Not read yet"}));
}
function tools() {
  if (!wp.tools) return;
  const s = W.sel, none = W.adding || W.picking || !W.versions.length;
  wp.tools.hidden = !!none;
  if (none) return;
  wp.tools.replaceChildren(
    el("span", {class: "which"}, s ? refName(W.at.b, W.at.c, s.a, s.z) + (s.phrase ? ` “${s.phrase}”` : "") : "Click a verse, or drag over some words"),
    ...(s ? [el("div", {class: "seg"}, ...COLOURS.map((c, i) => button("", () => colour(c), {class: "om-btn dye " + c, "aria-label": `Highlight ${c}`, title: `${c} (${i + 1})`})), button("None", () => colour(""), {title: "Take the colour off (0)"})),
      button("Note", writeNote), button("Learn", learn), button("Copy", copyVerses)] : []));
}

// ---------- choosing a book, adding a Bible
async function openPicker() {
  if (W.picking || W.adding) { W.picking = W.adding = null; return repaint(); }
  try { W.progress = await call("progress"); } catch (e) { return oops(e); }
  W.picking = {b: W.at.b};
  repaint();
  wp.scroll.querySelector(".open")?.scrollIntoView({block: "center"});
}
function picker() {
  const read = new Set(W.progress.read.map(([b, c]) => b + ":" + c));
  return W.sections.flatMap(([name, lo, hi]) => [
    lo === 0 && el("h2", {}, "Old Testament"), lo === 39 && el("h2", {}, "New Testament"),
    el("h3", {}, name),
    el("div", {class: "books"}, ...W.books.slice(lo, hi).flatMap((k, i) => {
      const b = lo + i, done = k.counts.filter((_, c) => read.has(b + ":" + (c + 1))).length, open = W.picking.b === b;
      return [el("button", {class: "book" + (open ? " open" : ""), "aria-expanded": String(open), onclick: () => { W.picking = {b: open ? -1 : b}; repaint(); }},
        el("span", {}, k.name), el("span", {class: "om-muted"}, done ? `${done}/${k.counts.length}` : k.counts.length)),
      open && el("div", {class: "chapters"}, ...k.counts.map((_, c) => button(c + 1, () => openChapter(b, c + 1),
        {class: "om-btn" + (read.has(b + ":" + (c + 1)) ? " read" : ""), "aria-current": b === W.at.b && c + 1 === W.at.c && "true", "aria-label": `${k.short} ${c + 1}`})))].filter(Boolean);
    }))].filter(Boolean));
}
const welcome = () => [el("div", {class: "about"}, el("h2", {}, "Add your Bible"),
  el("p", {}, "Choose an EPUB of the Bible. Every chapter becomes a note in your vault, sorted by testament and book."),
  el("div", {class: "om-wrap"}, button("Choose EPUB", pickBible, {class: "om-btn p", disabled: !!W.busy})), W.busy && el("p", {class: "om-muted"}, W.busy))];
function addForm() {
  const x = W.adding, name = el("input", {value: x.name || "", maxlength: 16, spellcheck: "false", placeholder: "NIV"});
  name.oninput = () => { x.name = name.value; W.shown = "add" + JSON.stringify([x, W.busy]); };
  return [el("div", {class: "about"}, el("h2", {}, "Add a Bible"),
    ...(x.path ? [
      el("p", {}, x.title || x.file), el("p", {class: "om-muted"}, x.file),
      el("form", {class: "addform", onsubmit: e => { e.preventDefault(); addBible(name.value); }},
        el("label", {class: "om-field"}, "Short name", name),
        el("div", {class: "om-wrap"}, ...["NIV", "NKJV"].filter(v => !W.versions.includes(v)).map(v => button(v, () => { x.name = v; repaint(); }, {type: "button"}))),
        el("div", {class: "om-wrap"}, el("button", {class: "om-btn p", disabled: !!W.busy}, "Add it"), button("Cancel", () => { W.adding = null; repaint(); }, {type: "button", disabled: !!W.busy})))]
      : [el("p", {}, "Choose an EPUB without copy protection. The NIV and NKJV belong to their publishers, so they have to come from a copy you own."),
        el("div", {class: "om-wrap"}, button("Choose EPUB", pickBible, {class: "om-btn p", disabled: !!W.busy}), button("Cancel", () => { W.adding = null; repaint(); }))]),
    W.busy ? el("p", {class: "om-muted", role: "status"}, W.busy) : x.failed ? el("p", {class: "om-late", role: "alert"}, x.failed) : "")];
}
async function pickBible() {
  if (W.busy) return;
  try {
    const x = await call("pick_bible");
    if (x) W.adding = x;
  } catch (e) { W.adding = {failed: e.message}; }
  repaint();
}
async function addBible(name) {
  if (W.busy) return;
  W.busy = "Reading the EPUB. This takes a few seconds…";
  W.adding.failed = "";
  repaint();
  try {
    const r = await call("add_bible", W.adding.path, name);
    Object.assign(W, {adding: null, busy: "", versions: [...W.versions, r.version]});
    await readIn(r.version);
    W.versions = (await call("bible")).versions;
    repaint();
    const odd = [r.missing.length && `without ${r.missing.length > 4 ? r.missing.length + " books" : r.missing.join(", ")}`, r.thin.length && `with verses missing in ${r.thin.slice(0, 4).join(", ")}${r.thin.length > 4 ? " and more" : ""}`].filter(Boolean).join(", ");
    say(`Added ${r.version}: ${r.books} books, ${r.verses.toLocaleString("en")} verses${odd ? ", " + odd : ""}`, !!odd);
  } catch (e) { W.busy = ""; if (W.adding) W.adding.failed = e.message; repaint(); }
}

// ---------- the right side
function drawTabs() {
  wp.tabs.replaceChildren(...TABS.filter(([t]) => t !== "found" || W.found).map(([t, words]) =>
    el("button", {role: "tab", "aria-selected": String(t === W.tab), onclick: () => showTab(t)}, words)));
}
function showTab(t) { W.tab = t; drawTabs(); drawTab(); loadTab(); }
// Fetch what the open tab shows. Notes come with the chapter.
async function loadTab() {
  if (!W.at || page !== "word") return;
  const {b, c} = W.at, tab = W.tab, a = W.sel?.a || 1;
  try {
    if (tab === "refs") {
      const n = W.opens;
      const [refs, said] = await Promise.all([W.refs?.of === `${b}:${c}:${a}` ? W.refs : call("crossrefs", b, c, a, W.version).then(list => ({of: `${b}:${c}:${a}`, a, list})), call("mentions", b, c)]);
      if (n !== W.opens || a !== (W.sel?.a || 1)) return;
      Object.assign(W, {refs, said});
    } else if (tab === "mine") W.mine = await call("my_verses", W.version);
    else if (tab === "plan") W.progress = await call("progress");
    else if (tab === "memory") W.memory = await call("memory");
    else return;
  } catch (e) { return oops(e); }
  if (tab === W.tab) drawTab();
}
const none = text => el("p", {class: "none"}, text);
const head = (text, right) => el("h3", {class: "om-row sub"}, el("span", {}, text), right != null && el("span", {class: "om-r om-muted"}, right));
// One place in the Bible, with its words.
const hit = (p, props = {}) => el("div", {class: "om-row om-task hit", tabindex: 0, onclick: () => goTo(p),
  onkeydown: e => { if (e.key === "Enter" && e.target === e.currentTarget) { e.preventDefault(); goTo(p); } }, ...props},
  el("span", {class: "t"}, el("b", {class: p.kind || ""}, p.ref), " ", ...bold(p.text)));
function bold(text) {
  const words = W.tab === "found" && W.found?.words;
  if (!words) return [text];
  const rx = new RegExp(`(\\b(?:${words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/'/g, "['’]")).join("|")}))`, "gi");
  return text.split(rx).map((s, i) => i % 2 ? el("em", {}, s) : s);
}
let drawnTab = "";
function drawTab() {
  if (!wp.body) return;
  const data = {notes: () => [W.ch.notes, W.ch.exists, N.b, N.c, N.a, N.z], refs: () => [W.refs, W.said, W.at], mine: () => [W.mine, W.filter], plan: () => [W.progress, S.today], memory: () => [W.memory, W.trying, S.today], found: () => W.found}[W.tab]();
  const now = W.tab + JSON.stringify(data);
  if (now === drawnTab && wp.body.firstChild) return;
  const top = drawnTab.startsWith(W.tab) ? wp.body.scrollTop : 0;
  drawnTab = now;
  if (W.tab === "notes") {  // the box stays put, so writing goes on
    wp.under.replaceChildren(...notesTab());
    if (wp.body.firstChild !== wp.noteBox) wp.body.replaceChildren(wp.noteBox, wp.under);
  } else wp.body.replaceChildren(...{refs: refsTab, mine: mineTab, plan: planTab, memory: memoryTab, found: foundTab}[W.tab]());
  wp.body.scrollTop = top;
}
function notesTab() {
  const {b, c} = W.at, list = W.ch.notes.filter(n => n.a !== N.a || n.z !== N.z);
  return [list.length ? head("Also in this chapter", list.length) : "",
    ...list.map(n => el("div", {class: "om-row om-task hit", tabindex: 0, onclick: () => pickNote(n), onkeydown: e => { if (e.key === "Enter") { e.preventDefault(); pickNote(n); } }},
      el("span", {class: "t"}, el("b", {}, n.a ? "Verse " + (n.z > n.a ? `${n.a}-${n.z}` : n.a) : "Whole chapter"), " ", n.text))),
    W.ch.exists ? el("button", {class: "src pad", title: "Open in Obsidian", onclick: async () => { if (await flushNote()) call("open_note", W.ch.file).catch(oops); }}, W.ch.file) : ""];
}
function pickNote(n) {
  choose(n.a ? {a: n.a, z: n.z} : null);
  wp.scroll.querySelector(`[data-v="${n.a}"]`)?.scrollIntoView({block: "center"});
}
function refsTab() {
  if (!W.refs) return [none("Looking…")];
  return [head(`Verses that go with ${refName(W.at.b, W.at.c, W.refs.a)}`, W.refs.list.length || ""),
    ...(W.refs.list.length ? W.refs.list.map(r => hit(r)) : [none("None are listed for this verse.")]),
    head(`Your notes about ${chapterName(W.at.b, W.at.c)}`, W.said.length || ""),
    ...(W.said.length ? W.said.map(n => el("div", {class: "om-row om-task hit", tabindex: 0, title: `Open ${n.file} in Obsidian`, onclick: () => call("open_link", n.file).catch(oops),
      onkeydown: e => { if (e.key === "Enter") { e.preventDefault(); call("open_link", n.file).catch(oops); } }}, el("span", {class: "t"}, el("b", {}, n.name), " ", n.text)))
      : [none("No other note in your vault names this chapter.")]),
    el("p", {class: "none"}, "Verse links: openbible.info, CC BY")];
}
function mineTab() {
  const kinds = [["", "All"], ["note", "Notes"], ...COLOURS.map(c => [c, ""])], list = W.mine.filter(m => !W.filter || m.kind === W.filter);
  return [el("div", {class: "om-wrap pad"}, el("div", {class: "seg"}, ...kinds.map(([k, words]) => button(words, () => { W.filter = k; drawTab(); }, {class: "om-btn" + (words ? "" : " dye " + k), "aria-pressed": String(W.filter === k), "aria-label": words || `Only ${k}`})))),
    ...(list.length ? list.slice(0, 400).map(m => hit(m)) : [none(W.mine.length ? "None of these." : "Verses you highlight or write about show up here.")])];
}
function meter(words, n, all, right) {
  return el("div", {class: "meter"}, el("span", {}, words), el("span", {class: "track"}, el("i", {style: `width:${all ? 100 * n / all : 0}%`})), el("span", {class: "om-muted"}, right || `${n} / ${all}`));
}
function planTab() {
  const p = W.progress, plan = p?.plan;
  if (!p) return [none("Looking…")];
  const books = new Map(p.read.map(([b]) => [b, p.read.filter(r => r[0] === b).length]));
  return [
    ...(plan ? [head(plan.name, `until ${nice(plan.end)}`), meter("Done", plan.done, plan.all),
      plan.over ? el("p", {class: "none"}, "The last day has passed. Carry on here, or start a new plan below.") : "",
      ...(plan.today.length ? plan.today.map(x => el("div", {class: "om-row om-task", tabindex: 0, onclick: () => openChapter(x.b, x.c), onkeydown: e => { if (e.key === "Enter") { e.preventDefault(); openChapter(x.b, x.c); } else if (e.key === " ") { e.preventDefault(); act("mark_read", x.b, x.c, !x.done); } }},
        el("input", {type: "checkbox", tabindex: -1, checked: x.done, "aria-label": `Read: ${x.ref}`, onclick: e => { e.stopPropagation(); e.preventDefault(); act("mark_read", x.b, x.c, !x.done); }}),
        el("span", {class: "t"}, x.ref), el("span", {class: "om-r om-muted"}, "today"))) : [none("You have read all of it.")]),
      el("div", {class: "pad"}, button("Stop this plan", () => act("stop_plan")))] : [head("Start a reading plan"), planForm(p)]),
    head("All reading", p.streak ? `${p.streak} day${p.streak > 1 ? "s" : ""} in a row` : null), meter("Whole Bible", p.read.length, p.total),
    ...[...books].sort((a, b) => a[0] - b[0]).map(([b, n]) => meter(W.books[b].name, n, W.books[b].counts.length)),
    plan?.over || plan && !plan.today.length ? el("div", {}, head("Start a new plan"), planForm(p)) : ""];
}
function planForm(p) {
  let kind = p.plans[0];
  const until = el("input", {value: "in 365 days", spellcheck: "false"}), names = p.plans.map(n => button(n, () => { kind = n; names.forEach(x => x.ariaPressed = String(x === names[p.plans.indexOf(n)])); }, {type: "button", "aria-pressed": String(n === kind)}));
  return el("form", {class: "pad addform", onsubmit: e => { e.preventDefault(); act("start_plan", kind, until.value); }},
    el("div", {class: "om-wrap"}, ...names), el("label", {class: "om-field"}, "Finish by", until),
    el("div", {class: "om-wrap"}, ...[30, 90, 365].map(n => button(`${n} days`, () => { until.value = `in ${n} days`; }, {type: "button"}))),
    el("div", {}, el("button", {class: "om-btn p"}, "Start")));
}
// A verse to say from memory: first letters as a hint, then the words.
function memoryTab() {
  const due = W.memory.filter(m => m.next <= S.today), m = due[0], open = W.trying === m?.raw;
  const hint = t => t.replace(/([\p{L}\p{N}])([\p{L}\p{N}'’]*)/gu, (_, a, rest) => a + "·".repeat(rest.length));
  return [
    ...(m ? [head("Say it from memory", `${due.length} today`), el("div", {class: "card"}, el("b", {}, `${m.ref} (${m.version})`), el("p", {}, open ? m.text : hint(m.text)),
      el("div", {class: "om-wrap"}, ...(open ? [button("I knew it", () => act("review", m.raw, true), {class: "om-btn p"}), button("Not yet", () => act("review", m.raw, false))] : [button("Show it", () => { W.trying = m.raw; drawTab(); }, {class: "om-btn p"})])))]
      : [none(W.memory.length ? "Nothing to go over today." : "Choose a verse and press Learn. It comes back after a day, then less and less often.")]),
    W.memory.length ? head("Your verses", W.memory.length) : "",
    ...W.memory.map(x => hit(x))
      .map((r, i) => { const x = W.memory[i]; r.append(el("span", {class: "om-r om-muted"}, x.next <= S.today ? "today" : nice(x.next), " ", el("button", {class: "src", "aria-label": `Forget ${x.ref}`, title: "Take off the list", onclick: e => { e.stopPropagation(); act("forget", x.raw); }}, "×"))); return r; })];
}
const foundTab = () => [head(`“${W.found.typed}” in ${W.found.version}`, W.found.count), ...W.found.found.map(f => hit(f)),
  W.found.count > W.found.found.length ? none(`These are the first ${W.found.found.length}. Add a word to narrow it down.`) : ""];

PAGES.word = {
  hint: "Go to a verse or find words: John 3:16", label: "Go to a place in the Bible, or find words in it",
  keys: [["/", "find"], ["← →", "chapter"], ["↑ ↓", "verse"], ["1-5", "highlight"], ["N", "note"]],
  value: () => S.word,
  draw: wordPage, update: repaint, load: reloadChapter, exit: flushNote,
  async enter() { await start(); repaint(); loadTab(); },
  async options(typed) {
    if (!W.at) return [];
    const version = W.version, r = await call("look_up", typed, version), all = {...r, typed, version};
    const see = {code: "WORD", label: r.count ? `Show all verses with “${typed}”` : `Nothing in ${version || "your Bible"} has “${typed}”`, note: r.count ? String(r.count) : "", go: () => { if (r.count) { W.found = all; showTab("found"); } }};
    return [...(r.place ? [{code: "WORD", label: `Open ${r.place.ref}`, note: "", go: () => goTo(r.place)}] : []),
      ...(r.count || !r.place ? [see] : []), ...r.found.slice(0, 5).map(f => ({code: "WORD", label: f.text, note: f.ref, go: () => goTo(f)}))];
  },
  key(e) {
    if (e.ctrlKey || e.metaKey || e.altKey || !W.at) return false;
    const k = e.key, row = document.activeElement.closest?.(".om-task");
    if (k === "ArrowLeft") turn(-1);
    else if (k === "ArrowRight") turn(1);
    else if ((k === "ArrowDown" || k === "ArrowUp") && !row && !W.picking && !W.adding) moveVerse(k === "ArrowDown" ? 1 : -1, e.shiftKey);
    else if (k >= "1" && k <= "5") colour(COLOURS[k - 1]);
    else if (k === "0") colour("");
    else if (k === "n" || k === "N") writeNote();
    else if (k === "Backspace") goBack();
    else if (k === "Escape") { if (W.picking || W.adding && !W.busy) { W.picking = W.adding = null; repaint(); } else { getSelection().removeAllRanges(); choose(null); } }
    else return false;
    return true;
  },
  closing() { if (N.dirty) { N.dirty = false; clearTimeout(N.timer); return call("save_verse_note", N.b, N.c, N.a, N.z, N.saving ? N.sent : N.base, verseNote.value).catch(e => { N.dirty = true; N.failed = e.message; noteState(); }) && ""; } },
};
function moveVerse(n, more) {
  const all = [...wp.scroll.querySelectorAll(".verse")].map(v => +v.dataset.v), s = W.sel;
  if (!all.length) return;
  const at = s ? all[Math.max(0, Math.min(all.length - 1, all.indexOf(n > 0 ? s.z : s.a) + n))] : n > 0 ? all[0] : all.at(-1);
  choose(more && s ? {a: Math.min(s.a, at), z: Math.max(s.z, at)} : {a: at, z: at});
  wp.scroll.querySelector(`[data-v="${at}"]`).scrollIntoView({block: "nearest"});
}
