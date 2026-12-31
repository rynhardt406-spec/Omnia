"use strict";
// Talks to app.py: call("add", ...) resolves with what Bridge.add returned.
const $ = id => document.getElementById(id);
const waiting = new Map();
let nextId = 1;
const call = (name, ...args) => new Promise((ok, no) => {
  const id = nextId++;
  waiting.set(id, [ok, no]);
  webkit.messageHandlers.omnia.postMessage(JSON.stringify({id, do: name, args}));
});
window.omnia = {
  reply(r) {
    const [ok, no] = waiting.get(r.id);
    waiting.delete(r.id);
    "error" in r ? no(new Error(r.error)) : ok(r.ok);
  },
  changed: () => refresh(),
  woke: () => { freshen(); PAGES[page].load?.(); },
  closing: () => PAGES[page].closing?.(),
  stuck: () => say("What you wrote is not saved. Copy it first, or close again to leave it.", true),
};

// Each page puts itself in here. It has:
//   hint, label, keys   what the command line and the key list say
//   value()             its words in the sidebar
//   draw()              what goes in the page
//   options(typed)      what the command line offers
// and if it needs them: update() instead of a second draw, enter() and exit()
// around being open, load() when the notes changed, land(did) after a change,
// key(event) for its own keys.
const PAGES = {};

const el = (tag, props = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props))
    k.startsWith("on") ? e[k] = v : k === "class" ? e.className = v : v === true ? e.setAttribute(k, "") : v !== false && v != null && e.setAttribute(k, v);
  e.append(...kids.filter(k => k != null && k !== false));
  return e;
};

// ---------- dates (plain YYYY-MM-DD strings, compared as text)
const at = iso => new Date(iso + "T12:00:00");
const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const plus = (s, n) => { const d = at(s); d.setDate(d.getDate() + n); return iso(d); };
const DAY = "Sun Mon Tue Wed Thu Fri Sat".split(" "), MON = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
const nice = s => { const d = at(s); return `${DAY[d.getDay()]} ${d.getDate()} ${MON[d.getMonth()]}` + (d.getFullYear() === at(S.today).getFullYear() || s < plus(S.today, 200) && s > S.today ? "" : ` ${d.getFullYear()}`); };
// For a day someone may type over: it has to read back as the same day.
const typable = s => { const d = at(s); return `${DAY[d.getDay()]} ${d.getDate()} ${MON[d.getMonth()]}` + (s >= S.today && s < plus(S.today, 300) ? "" : ` ${d.getFullYear()}`); };
const late = s => { const n = Math.round((at(S.today) - at(s)) / 864e5); return `${n} day${n > 1 ? "s" : ""} late`; };

// ---------- state
let S = null, shown = "", focusKey = null, busy = false, page = "task";
let editing = null;  // {k, t, where, form}: the one open editor
// A task can show in two panels, so the panel is part of its key.
const key = (t, where) => where + "\n" + t.file + "\n" + t.line;

async function refresh() {
  try {
    const s = await call("state");
    newDay(s.today);
    const span = spanOf(), [ev, life] = await Promise.all([call("events", ...span), call("life", ...lifeOf())]), text = JSON.stringify([s, ev, span, life]);
    PAGES[page].load?.();
    if (text === shown) return;  // a redraw could swallow a click
    const unread = S && S.unread.join(", ");
    s.unread.push(...ev.bad);
    s.shopping = s.tasks.filter(t => t.file === "Shopping.md");
    s.tasks = s.tasks.filter(t => t.file !== "Shopping.md");
    S = s;
    E = ev;
    V = life;
    shown = text;
    draw();
    if (S.unread.join(", ") !== (unread || "")) say(S.unread.length ? `Could not read ${S.unread.join(", ")}.` : "", !!S.unread.length);
  } catch (e) { say(e.message, true); }
}
function say(text, bad = false, undo = false) {
  $("msg").textContent = text;
  $("msg").className = bad ? "om-late" : "";
  $("undo").hidden = !undo;
}
// Run a change, report it, then reload from the notes.
async function act(name, ...args) {
  if (busy) return false;  // a double click or a held key counts once
  busy = true;
  const slow = setTimeout(() => say("Waiting for Google…"), 600);
  try {
    const did = await call(name, ...args);
    clearTimeout(slow);
    await landed(did, name === "undo" || args.some(a => a?.src === "google" || G?.calendars.some(c => c.id === a)));
    say(did.said || did, false, name !== "undo" && S.canUndo);
    return true;
  } catch (e) {
    clearTimeout(slow);
    await refresh();
    say(e.message, true);
    return false;
  } finally { busy = false; }
}
// After a change: reload, and look at the day it ended up on.
async function landed(did, google) {
  if (did.day) await PAGES[page].land?.(did);
  await refresh();
  if (google) await pull();
}

// ---------- task page
function sort(tasks) {
  const end = plus(S.today, 7), g = {today: [], week: [], all: [], done: []};
  for (const t of tasks) {
    if (t.done) { (t.doneOn === S.today ? g.today : g.done).push(t); continue; }
    g.all.unshift(t);  // every open task, newest first
    if (t.due && t.due <= end) (t.due <= S.today ? g.today : g.week).push(t);
  }
  const by = (...f) => (a, b) => { for (const k of f) { const x = k(a), y = k(b); if (x < y) return -1; if (x > y) return 1; } return 0; };
  g.today.sort(by(t => t.done, t => t.due || "", t => t.rank));
  g.week.sort(by(t => t.due, t => t.rank));
  g.done.sort(by(t => t.doneOn || "")).reverse();
  return g;
}

// [[links]] open in Obsidian; everything else is shown as written.
function words(text) {
  return text.split(/(\[\[[^\]]+\]\])/).filter(Boolean).map(p => {
    const m = /^\[\[([^\]|]+)(?:\|([^\]]+))?\]\]$/.exec(p);
    return m ? el("a", {onclick: e => { e.stopPropagation(); call("open_link", m[1]).catch(x => say(x.message, true)); }}, `[[${m[2] || m[1]}]]`) : p;
  });
}

function row(t, where) {
  const k = key(t, where);
  if (editing?.k === k) return editing.form ||= editor(t, k);
  const onDay = where === "Day";  // under a heading that already names the day
  const note = t.file.replace(/\.md$/i, "");
  let right = null;
  if (t.done) right = t.doneOn && t.doneOn !== S.today ? nice(t.doneOn) : "done";
  else if (t.due && t.due < S.today) right = el("span", {class: "om-late"}, late(t.due));
  else if (t.due && t.due > S.today && !onDay) right = nice(t.due);
  else if (t.due && where === "Tasks") right = "today";
  else if (t.repeat) right = "repeats";
  const src = note !== "Tasks" && where !== "Shopping list" && el("button", {class: "src", tabindex: -1, title: `Open ${t.file} in Obsidian`,
    onclick: e => { e.stopPropagation(); call("open_note", t.file).catch(x => say(x.message, true)); }}, note.split("/").pop());
  const r = el("div", {class: "om-row om-task", tabindex: 0, "data-key": k,
    onclick: () => edit(t, k), onfocus: () => focusKey = k,
    onkeydown: e => {
      if (e.target !== r) return;
      if (e.key === " ") tick(t);
      else if (e.key === "Enter") edit(t, k);
      else if (e.key === "Delete") remove(t);
      else return;
      e.preventDefault();
    }},
    el("input", {type: "checkbox", tabindex: -1, checked: t.done, "aria-label": `Done: ${t.text}`,
      onclick: e => { e.stopPropagation(); e.preventDefault(); tick(t); }}),
    el("span", {class: "t"}, !t.done && t.rank < 2 && el("span", {class: "hi", title: "Important"}, "! "), ...words(t.text)),
    el("span", {class: "om-r om-muted"}, right, right && src ? ", " : null, src));
  r.item = t;
  return r;
}
const tick = t => act("toggle", t.file, t.line, t.raw);
const remove = t => act("delete", t.file, t.line, t.raw);
function edit(t, k) {
  if (!leave()) return;
  editing = {k, t, where: k.split("\n")[0]};
  say("");
  draw();
}
// Close the open editor if nothing was typed in it.
const typedIn = form => JSON.stringify([...form.querySelectorAll("input,[aria-pressed]")].map(i => i.value + i.ariaPressed));
function leave() {
  if (editing?.form && editing.form.was !== typedIn(editing.form)) {
    say("Save or cancel what you are editing first.");
    editing.form.querySelector("input").focus();
    return false;
  }
  editing = null;
  return true;
}
function closeEdit() { focusKey = editing.k; editing = null; draw(true); }
// Notes can change while an editor is open: follow its task to its new line.
function followEdit() {
  const {t, where} = editing;
  if (t.src) return followEvent();
  if (t.kind) return followLine();
  const same = [...S.tasks, ...S.shopping].filter(x => x.file === t.file && x.raw === t.raw).sort((a, b) => Math.abs(a.line - t.line) - Math.abs(b.line - t.line))[0];
  if (same) t.line = same.line;
  editing.k = same ? key(t, where) : null;  // never sit in for a different task
  return !!same;
}

function editor(t, k) {
  let high = t.rank < 2;
  const text = el("input", {value: t.text, spellcheck: "false"});
  const when = el("input", {value: t.due ? typable(t.due) : "", placeholder: "fri, 5 jan, tomorrow", spellcheck: "false"});
  let typed = false;
  when.oninput = () => { typed = true; note.textContent = ""; };
  const note = el("p", {class: "bad", role: "alert"});
  const set = v => () => { when.value = v; typed = true; when.focus(); };
  const imp = el("button", {class: "om-btn", type: "button", "aria-pressed": String(high), onclick: () => { high = !high; imp.setAttribute("aria-pressed", high); }}, "Important");
  const btn = (label, fn, c = "") => el("button", {class: "om-btn " + c, type: "button", onclick: fn}, label);
  const form = el("form", {class: "edit", "data-key": k,
    onsubmit: saver(note, () => call("edit", t.file, t.line, t.raw, text.value, typed ? when.value : t.due || "", high)),
    onkeydown: e => { if (e.key === "Escape") { e.stopPropagation(); closeEdit(); } }},
    el("label", {class: "om-field"}, "Task", text),
    el("label", {class: "om-field"}, "Day", when),
    el("div", {class: "om-wrap"}, btn("Today", set("today")), btn("Tomorrow", set("tomorrow")), btn("Next week", set("next week")), btn("No date", set("")), imp),
    note,
    el("div", {class: "om-wrap"}, el("button", {class: "om-btn p"}, "Save"), btn("Cancel", closeEdit),
      btn("Open note", () => call("open_note", t.file).catch(x => note.textContent = x.message)),
      btn("Delete", () => { closeEdit(); remove(t); }, "w")));
  return opened(form, text);
}
// What every editor does on Save. run() resolves with what was done.
const saver = (note, run, google = false) => async e => {
  e.preventDefault();
  if (busy) return;
  busy = true;
  const slow = setTimeout(() => note.textContent = "Waiting for Google…", 600);
  try {
    const did = await run(), said = did.said || did;
    clearTimeout(slow);
    focusKey = editing?.k;
    editing = null;
    await landed(did, google);
    draw(true);
    say(said, false, said !== "Nothing changed" && S.canUndo);
  } catch (x) { clearTimeout(slow); note.textContent = x.message; } finally { busy = false; }
};
function opened(form, first) {
  form.was = typedIn(form);
  requestAnimationFrame(() => { first.focus(); first.setSelectionRange(first.value.length, first.value.length); form.scrollIntoView({block: "nearest"}); });
  return form;
}

const panel = (title, right, tasks, empty) => el("section", {class: "om-panel", "aria-label": title},
  el("header", {}, el("b", {}, "TASK"), el("span", {}, title), el("span", {class: "om-r om-muted"}, right)),
  ...(tasks.length ? tasks.map(t => row(t, title)) : [el("p", {class: "none"}, empty)]));

function draw(focusRow = false) {
  document.documentElement.dataset.theme = S.theme;
  $("theme").textContent = S.theme === "night" ? "Day theme" : "Night theme";
  $("vault").textContent = S.vault ? "Vault: " + S.vault : "Folder: " + S.folder;
  const main = $("main"), top = main.scrollTop, view = PAGES[page];
  const was = document.activeElement, hadRow = focusRow || was.classList.contains("om-task"), order = [...document.querySelectorAll("[data-key]")].map(e => e.dataset.key);
  side();
  around();
  if (S.missing) {
    main.className = "";
    main.replaceChildren(el("p", {class: "om-body om-late"}, `The folder ${S.folder} is missing. Put it back and Omnia will carry on.`));
    return;
  }
  if (view.update && main.className === "at-" + page) return view.update();
  const found = !editing || followEdit(), caret = editing?.form?.contains(was) && was.tagName === "INPUT" && [was.selectionStart, was.selectionEnd];
  const settle = page === "cal" && holdScroll();
  main.className = "at-" + page;
  main.replaceChildren(...view.draw());
  main.scrollTop = top;
  if (settle) settle();
  if (was.matches(".cell")) focusCell();
  if (editing && !(editing.form?.isConnected)) {
    // Its task is gone or was reworded outside: keep what was typed in view.
    page === "cal" ? main.querySelector(".bar").after(editing.form) : main.prepend(editing.form);
    if (!found) editing.form.querySelector(".bad").textContent = `This ${editing.t.src ? "event" : editing.t.kind ? "line" : "task"} was changed in ${editing.t.src === "google" ? "Google" : "Obsidian"}. Copy what you need, then press Cancel.`;
  }
  if (caret) { was.focus(); was.setSelectionRange(...caret); }
  // Keep the keyboard where it was, or on the next row if that one left.
  if (hadRow) {
    const rows = [...document.querySelectorAll(".om-task")];
    const next = rows.find(r => r.dataset.key === focusKey) || rows[Math.min(order.indexOf(focusKey), rows.length - 1)];
    // Focus scrolls to its row, which would undo a jump to another day.
    const box = main.getBoundingClientRect(), y = next?.getBoundingClientRect();
    if (!settle || C.view === "month" || y && y.top > box.top + 44 && y.bottom < box.bottom) next?.focus();
  }
}

PAGES.task = {
  hint: "Write a task, then a day: Call Sam fri", label: "Add a task",
  keys: [["/", "add"], ["Space", "tick"], ["Enter", "edit"], ["Del", "delete"]],
  value() {
    const today = S.tasks.filter(t => t.done ? t.doneOn === S.today : t.due && t.due <= S.today);
    return `${today.filter(t => t.done).length} of ${today.length}`;
  },
  draw() {
    const g = sort(S.tasks);
    return [
      el("div", {class: "om-grid"},
        panel("Today", `${g.today.filter(t => !t.done).length} left`, g.today, "Nothing for today."),
        panel("Next 7 days", g.week.length, g.week, "Nothing planned.")),
      el("div", {class: "om-grid"},
        panel("Tasks", g.all.length, g.all, "Every task you add shows up here."),
        panel("Done", g.done.length, g.done.slice(0, 50), "Finished tasks move here the next day."))];
  },
  async options(typed) {
    const p = await call("preview", typed);
    const task = (p, how = "") => ({code: "TASK", label: `Add “${p.text}”${how}`, note: [p.high && "important", p.due ? (p.due === S.today ? "today" : nice(p.due)) : "no date"].filter(Boolean).join(", "), args: ["add", p.text, p.due, p.high]});
    return [task(p), ...(p.due || p.high ? [task({text: typed, due: null, high: false}, " exactly as typed")] : []), ...await timed(typed)];
  },
};

// ---------- sidebar: the pages that exist open, the rest wait
const FN = [["DAY", "home"], ["TASK", "tasks"], ["CAL", "calendar"], ["LOG", "journal"], ["WORD", "Bible"], ["FOOD", "diet"], ["GYM", "training"], ["BOOK", "reading"], ["FILM", "films"], ["PICS", "photos"], ["HEAT", "habits"]];
const side = () => $("side").replaceChildren(...FN.map(([code, words]) => {
  const name = code.toLowerCase(), built = PAGES[name];
  return el("button", built ? {"aria-current": name === page && "page", onclick: () => go(name)} : {disabled: true, title: "Not built yet"},
    el("b", {}, code), el("span", {}, built ? built.value() : words));
}));
async function go(name) {
  if (name === page) return PAGES[page].enter?.();
  if (!leave() || PAGES[page].exit && !await PAGES[page].exit()) return;
  page = name;
  say("");
  $("main").scrollTop = 0;
  draw();
  PAGES[page].enter?.();
}
// The parts around the page that say what it does.
function around() {
  const p = PAGES[page];
  $("code").textContent = page.toUpperCase();
  $("cmd").placeholder = p.hint;
  $("cmd").ariaLabel = p.label;
  $("keys").replaceChildren(...p.keys.flatMap(([k, v]) => [el("span", {class: "om-key"}, k), ` ${v} \u00a0`]));
}

// ---------- command line
const cmd = $("cmd"), menu = $("menu");
let picks = [], pick = 0, asked = 0, pickedFor = "";
const about = typed => [page, C.sel, typed].join("\n");
// What Enter could do with the typed words, best first. Each has args to act on, or go().
async function options(typed) {
  const to = typed.toLowerCase(), code = to.toUpperCase();
  return [...(Object.hasOwn(PAGES, to) && to !== page ? [{code, label: `Go to ${code}`, note: "page", go: () => go(to)}] : []), ...await PAGES[page].options(typed)];
}
async function suggest() {
  const typed = cmd.value.trim(), n = ++asked;
  if (!typed) { picks = []; return paint(); }
  const found = await options(typed);
  if (n !== asked) return;  // a newer keystroke is on its way
  picks = found;
  pickedFor = about(typed);
  pick = 0;
  paint();
}
function paint() {
  menu.replaceChildren(...picks.map((p, i) => el("li", {role: "option", "aria-selected": String(i === pick),
    onpointerdown: e => { e.preventDefault(); pick = i; submit(); }},
    el("b", {}, p.code), el("span", {}, p.label), el("span", {class: "om-muted"}, p.note))));
  menu.hidden = !picks.length;
  cmd.setAttribute("aria-expanded", String(!!picks.length));
}
async function submit() {
  const typed = cmd.value.trim();
  if (!typed) return cmd.focus();
  if (busy) return;
  let p = picks[pick];
  if (!p || pickedFor !== about(typed)) {  // Enter can beat the preview
    busy = true;
    try { p = (await options(typed))[0]; } catch (e) { return say(e.message, true); } finally { busy = false; }
  }
  if (!p.go && page === "cal" && !leave() || PAGES[page].exit && !await PAGES[page].exit()) return;
  if (p.go || await act(...p.args)) { cmd.value = ""; picks = []; asked++; paint(); }
  if (p.go) { cmd.blur(); p.go(); }
}
cmd.oninput = () => { pick = 0; return suggest(); };
cmd.onfocus = suggest;
cmd.onblur = () => { menu.hidden = true; };
cmd.onkeydown = e => {
  if (e.isComposing) return;
  if (e.key === "Enter") submit();
  else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && picks.length) { pick = (pick + (e.key === "ArrowDown" ? 1 : picks.length - 1)) % picks.length; paint(); }
  else if (e.key === "Escape") { cmd.value = ""; suggest(); cmd.blur(); }
  else return;
  e.preventDefault();
};
$("go").onpointerdown = e => e.preventDefault();
$("go").onclick = submit;

// ---------- keys, clock, theme
$("undo").onclick = () => act("undo");
$("theme").onclick = async () => { if (!S) return; S.theme = S.theme === "night" ? "day" : "night"; document.documentElement.dataset.theme = S.theme; $("theme").textContent = S.theme === "night" ? "Day theme" : "Night theme"; await call("theme", S.theme); };
// Undo inside a text box: WebKitGTK leaves these keys to the app.
document.addEventListener("keydown", e => {
  const k = e.key.toLowerCase();
  if (e.target === cmd && !cmd.value && e.ctrlKey && !e.altKey && !e.shiftKey && k === "z") { e.preventDefault(); return act("undo"); }  // nothing typed: the last change
  if (!e.ctrlKey || e.altKey || !/^(INPUT|TEXTAREA)$/.test(e.target.tagName) || k !== "z" && k !== "y") return;
  e.preventDefault();
  document.execCommand(k === "y" || e.shiftKey ? "redo" : "undo");
});
document.addEventListener("keydown", e => {
  if (/^(INPUT|TEXTAREA)$/.test(e.target.tagName) || editing) return;
  if (e.key === "/") cmd.focus();
  else if (PAGES[page].key?.(e)) ;
  else if (e.ctrlKey && e.key === "z") act("undo");
  else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    const rows = [...document.querySelectorAll(".om-task")], i = rows.indexOf(document.activeElement);
    rows[i < 0 ? 0 : Math.max(0, Math.min(rows.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))]?.focus();
  } else return;
  e.preventDefault();
});
const clock = () => { const d = new Date(); $("clock").textContent = `${DAY[d.getDay()]} ${d.getDate()} ${MON[d.getMonth()]} ${d.getFullYear()}, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`; };
clock();
setInterval(clock, 5000);
