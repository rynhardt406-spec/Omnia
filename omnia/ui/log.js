"use strict";
// The journal page: one entry a day, saved by itself while you write.
const L = {
  day: "", base: "",    // the open day, and its text as last read or saved
  dirty: false,         // something was typed that is not saved yet
  saving: null, sent: "", timer: 0, since: 0, failed: "",
  live: true, typed: 0, // opened as "today", and when the last key was pressed
  file: "", exists: false, locked: "", said: "", list: [], most: 100, opens: 0,
};
const write = el("textarea", {id: "write", class: "om-write", "aria-label": "Journal entry", spellcheck: "false", readonly: true});
const longDay = d => long(d) + (d.slice(0, 4) === S.today.slice(0, 4) ? "" : " " + d.slice(0, 4));

// ---------- saving
write.oninput = e => {
  if (!e.isComposing && (e.inputType === "insertLineBreak" || /\s$/.test(e.data || ""))) undoStop();
  const now = Date.now();
  if (!L.dirty) L.since = now;
  L.dirty = true;
  L.typed = now;
  // A short pause saves, and so does five seconds without one.
  later(Math.max(0, Math.min(700, L.since + 5000 - now)));
  update();
};
// WebKit takes back all typing at once on Ctrl+Z. A nudge of the caret ends a step,
// so it goes a word, or a pause, at a time.
function undoStop(box = write) {
  const at = box.selectionStart;
  if (at !== box.selectionEnd || !at || document.activeElement !== box) return;
  box.setSelectionRange(at - 1, at - 1);
  box.setSelectionRange(at, at);
}
const later = ms => { clearTimeout(L.timer); L.timer = setTimeout(save, ms); };
// One save at a time: each starts from the text the one before it left.
const save = () => L.saving ||= saveOnce().finally(() => { L.saving = null; if (L.dirty) later(L.failed ? 5000 : 700); update(); });
async function saveOnce() {
  if (!L.dirty) return;
  if (Date.now() - L.typed > 600) undoStop();
  const sent = L.sent = write.value;
  L.dirty = false;
  L.since = Date.now();
  try {
    const r = await call("save_entry", L.day, L.base, sent);
    if (write.value === sent) put(r.text); else L.base = sent;  // typed on: the next save has the rest
    L.exists = r.exists;
    L.failed = "";
    L.said = r.merged ? "Saved, with what was changed in Obsidian" : "Saved";
  } catch (e) { L.dirty = true; L.failed = e.message; }
}
// Everything saved? Asked before leaving a day, a page or the app.
async function flush() {
  while (L.dirty || L.saving) {
    await save();
    if (L.failed) { say("Not saved: " + L.failed, true); return false; }
  }
  return true;
}
// Show text from the note without moving the caret off its words.
function put(text) { L.base = text; swap(write, text); }
function swap(box, text) {
  const old = box.value;
  if (text === old) return;
  let a = 0, b = 0;
  while (a < old.length && old[a] === text[a]) a++;
  while (b < Math.min(old.length, text.length) - a && old.at(-1 - b) === text.at(-1 - b)) b++;
  const place = n => n <= a ? n : n >= old.length - b ? n + text.length - old.length : a;
  const from = place(box.selectionStart), to = place(box.selectionEnd), top = box.scrollTop;
  box.value = text;
  box.setSelectionRange(from, to);
  box.scrollTop = top;
}

// ---------- opening a day
async function openDay(day, start = false) {
  const n = ++L.opens;
  let e;
  do {
    if (!await flush()) return false;
    e = await call("entry", day);
    if (n !== L.opens) return false;  // another day was picked meanwhile
  } while (L.dirty);
  Object.assign(L, {day, live: day === S.today, base: e.text, file: e.file, exists: e.exists, locked: e.error || "", failed: "", said: ""});
  write.value = e.text;
  write.readOnly = !!e.error;
  const end = start ? e.text.length : 0;
  write.setSelectionRange(end, end);
  write.scrollTop = start ? write.scrollHeight : 0;
  if (page !== "log") return true;
  update();
  if (start) write.focus({preventScroll: true});
  return true;
}
// The notes changed: show what is new, unless it is being written over.
async function reload() {
  if (!L.day) return;
  const day = L.day, list = await call("entries"), e = await call("entry", day);
  L.list = list;
  if (day === L.day && !L.dirty && !L.saving) {
    L.locked = e.error || "";
    write.readOnly = !!e.error;
    if (!e.error) put(e.text);
    L.exists = e.exists;
    L.file = e.file;
  }
  if (page === "log") update();
}
// A new day has begun. Someone writing past midnight can finish first.
function turnOver() {
  if (page === "log" && S && L.live && L.day && L.day !== S.today && Date.now() - L.typed > 12e5) openDay(S.today, document.activeElement === write);
}
setInterval(turnOver, 5000);

// ---------- the page
const parts = {};
function logPage() {
  const nav = (label, words, fn) => el("button", {class: "om-btn", "aria-label": words, onclick: fn}, label);
  parts.title = el("h2", {});
  parts.next = nav("›", "Day after", () => openDay(plus(L.day, 1)));
  parts.words = el("span", {class: "om-muted"});
  parts.state = el("span", {role: "status"});
  parts.file = el("button", {class: "src", title: "Open in Obsidian", onclick: async () => { if (await flush()) call("open_note", L.file).catch(x => say(x.message, true)); }});
  parts.count = el("span", {class: "om-r om-muted"});
  parts.list = el("div", {class: "entries"});
  parts.listed = "";
  requestAnimationFrame(update);
  return [
    el("section", {class: "om-panel writing", "aria-label": "Entry"},
      el("header", {class: "bar"}, parts.title, el("div", {class: "seg"},
        nav("‹", "Day before", () => openDay(plus(L.day, -1))), nav("Today", "Today", () => openDay(S.today, true)), parts.next)),
      write,
      el("footer", {}, parts.file, el("span", {class: "om-r"}, parts.words, parts.state))),
    el("section", {class: "om-panel", "aria-label": "Entries"},
      el("header", {}, el("b", {}, "LOG"), el("span", {}, "Entries"), parts.count), parts.list)];
}
// Changes what is around the text, never the text: redrawing it would lose the caret.
function update() {
  if (!parts.title || !L.day) return;
  parts.title.textContent = longDay(L.day);
  parts.next.disabled = L.day >= S.today;
  write.placeholder = L.locked ? "" : L.day === S.today ? "How was today?" : "Nothing written on this day.";
  const n = write.value.trim() ? write.value.trim().split(/\s+/).length : 0, bad = L.failed || L.locked;
  parts.words.textContent = n && !bad ? `${n} word${n > 1 ? "s" : ""}` : "";
  parts.state.className = bad ? "om-late" : "om-muted";
  parts.state.textContent = L.locked || (L.failed ? "Not saved: " + L.failed : (n ? ", " : "") + (L.dirty || L.saving ? "saving…" : L.said ? L.said.toLowerCase().replace("obsidian", "Obsidian") : n ? "saved" : "saves by itself"));
  parts.file.textContent = L.file;
  parts.file.disabled = !L.exists;
  drawList();
}
function drawList() {
  const now = JSON.stringify([L.day, L.most, S.today, L.list]);
  if (now === parts.listed) return;
  parts.listed = now;
  const had = parts.list.contains(document.activeElement);
  parts.count.textContent = L.list.length || "";
  parts.list.replaceChildren(...L.list.slice(0, L.most).map(e => el("div", {class: "om-row om-task", tabindex: 0, "aria-current": e.day === L.day && "true",
    onclick: () => openDay(e.day, e.day === S.today),
    onkeydown: k => { if (k.key === "Enter") { k.preventDefault(); k.stopPropagation(); openDay(e.day, true); } }},
    el("span", {class: "t"}, e.title), el("span", {class: "om-r om-muted"}, e.day === S.today ? "today" : nice(e.day)))),
    ...(L.list.length > L.most ? [el("button", {class: "earlier", onclick: () => { L.most += 200; update(); }}, "Older entries")] : []),
    ...(L.list.length ? [] : [el("p", {class: "none"}, "Your entries show up here.")]));
  const row = parts.list.querySelector("[aria-current]");
  if (had) row?.focus({preventScroll: true});
  row?.scrollIntoView({block: "nearest"});
}

PAGES.log = {
  hint: "Add a line to today, or look for a day or a word", label: "Add to the journal, or look in it",
  keys: [["/", "add or find"], ["← →", "day"], ["T", "today"], ["Esc", "stop writing"]],
  value: () => S.wrote ? "written today" : "journal",
  draw: logPage, update, load: reload, exit: flush,
  async enter() { await openDay(S.today, true); reload(); },
  land: did => openDay(did.day),
  async options(typed) {
    const {day, found} = await call("look_back", typed), when = d => d === S.today ? "today" : nice(d);
    return [
      ...(day ? [{code: "LOG", label: `Open ${longDay(day)}`, note: L.list.some(e => e.day === day) ? "written" : "empty", go: () => openDay(day, true)}] : []),
      {code: "LOG", label: `Add “${typed}”`, note: "today", args: ["add_line", S.today, typed]},
      ...found.map(f => ({code: "LOG", label: f.text, note: when(f.day), go: () => openDay(f.day)}))];
  },
  key(e) {
    if (e.ctrlKey || e.altKey || e.metaKey) return false;
    if (e.key === "ArrowLeft") openDay(plus(L.day, -1));
    else if (e.key === "ArrowRight") { if (L.day < S.today) openDay(plus(L.day, 1)); }
    else if (e.key === "t" || e.key === "T") openDay(S.today, true);
    else if (e.key === "Enter" && !document.activeElement.closest("button,a")) write.focus();
    else return false;
    return true;
  },
  // The window is closing: hand over what is typed at once. app.py waits for it.
  closing() { if (L.dirty) { L.dirty = false; clearTimeout(L.timer); return call("save_entry", L.day, L.saving ? L.sent : L.base, write.value).catch(e => { L.dirty = true; L.failed = e.message; update(); }) && ""; } },
};
write.onkeydown = e => {
  if (e.key === "Escape") write.blur();
  else if (e.ctrlKey && e.key === "s") { save(); e.preventDefault(); }
};
write.onblur = () => { if (L.dirty) save(); };
