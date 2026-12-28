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
};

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
const late = s => { const n = Math.round((at(S.today) - at(s)) / 864e5); return `${n} day${n > 1 ? "s" : ""} late`; };

// ---------- state
let S = null, shown = "", focusKey = null, busy = false;
let editing = null;  // {k, t, form}: the one open editor
// A task can show in two panels, so the panel is part of its key.
const key = (t, where) => where + "\n" + t.file + "\n" + t.line;

async function refresh() {
  try {
    const s = await call("state"), text = JSON.stringify(s);
    if (text === shown) return;  // a redraw could swallow a click
    const unread = S && S.unread.join(", ");
    S = s;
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
  try {
    const said = await call(name, ...args);
    await refresh();
    say(said, false, name !== "undo" && S.canUndo);
    return true;
  } catch (e) {
    await refresh();
    say(e.message, true);
    return false;
  } finally { busy = false; }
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
  const note = t.file.replace(/\.md$/i, "");
  let right = null;
  if (t.done) right = t.doneOn && t.doneOn !== S.today ? nice(t.doneOn) : "done";
  else if (t.due && t.due < S.today) right = el("span", {class: "om-late"}, late(t.due));
  else if (t.due && t.due > S.today) right = nice(t.due);
  else if (t.due && where === "Tasks") right = "today";
  else if (t.repeat) right = "repeats";
  const src = note !== "Tasks" && el("button", {class: "src", tabindex: -1, title: `Open ${t.file} in Obsidian`,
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
  return r;
}
const tick = t => act("toggle", t.file, t.line, t.raw);
const remove = t => act("delete", t.file, t.line, t.raw);
function edit(t, k) {
  if (editing) { say("Save or cancel the task you are editing first."); editing.form.querySelector("input").focus(); return; }
  editing = {k, t, where: k.split("\n")[0]};
  say("");
  draw();
}
function closeEdit() { focusKey = editing.k; editing = null; draw(true); }
// Notes can change while an editor is open: follow its task to its new line.
function followEdit() {
  const {t, where} = editing;
  const same = S.tasks.filter(x => x.file === t.file && x.raw === t.raw).sort((a, b) => Math.abs(a.line - t.line) - Math.abs(b.line - t.line))[0];
  if (same) t.line = same.line;
  editing.k = same ? key(t, where) : null;  // never sit in for a different task
  return !!same;
}

function editor(t, k) {
  let high = t.rank < 2;
  const text = el("input", {value: t.text, spellcheck: "false"});
  const when = el("input", {value: t.due ? nice(t.due) : "", placeholder: "fri, 5 jan, tomorrow", spellcheck: "false"});
  let typed = false;
  when.oninput = () => { typed = true; note.textContent = ""; };
  const note = el("p", {class: "bad", role: "alert"});
  const set = v => () => { when.value = v; typed = true; when.focus(); };
  const imp = el("button", {class: "om-btn", type: "button", "aria-pressed": String(high), onclick: () => { high = !high; imp.setAttribute("aria-pressed", high); }}, "Important");
  const btn = (label, fn, c = "") => el("button", {class: "om-btn " + c, type: "button", onclick: fn}, label);
  const form = el("form", {class: "edit", "data-key": k,
    onsubmit: async e => {
      e.preventDefault();
      if (busy) return;
      busy = true;
      try {
        const said = await call("edit", t.file, t.line, t.raw, text.value, typed ? when.value : t.due || "", high);
        focusKey = editing.k;
        editing = null;
        await refresh();
        draw(true);
        say(said, false, said !== "Nothing changed" && S.canUndo);
      } catch (x) { note.textContent = x.message; } finally { busy = false; }
    },
    onkeydown: e => { if (e.key === "Escape") { e.stopPropagation(); closeEdit(); } }},
    el("label", {class: "om-field"}, "Task", text),
    el("label", {class: "om-field"}, "Day", when),
    el("div", {class: "om-wrap"}, btn("Today", set("today")), btn("Tomorrow", set("tomorrow")), btn("Next week", set("next week")), btn("No date", set("")), imp),
    note,
    el("div", {class: "om-wrap"}, el("button", {class: "om-btn p"}, "Save"), btn("Cancel", closeEdit),
      btn("Open note", () => call("open_note", t.file).catch(x => note.textContent = x.message)),
      btn("Delete", () => { focusKey = editing.k; editing = null; draw(true); remove(t); }, "w")));
  requestAnimationFrame(() => { text.focus(); text.setSelectionRange(text.value.length, text.value.length); form.scrollIntoView({block: "nearest"}); });
  return form;
}

const panel = (title, right, tasks, empty) => el("section", {class: "om-panel", "aria-label": title},
  el("header", {}, el("b", {}, "TASK"), el("span", {}, title), el("span", {class: "om-r om-muted"}, right)),
  ...(tasks.length ? tasks.map(t => row(t, title)) : [el("p", {class: "none"}, empty)]));

function draw(focusRow = false) {
  document.documentElement.dataset.theme = S.theme;
  $("theme").textContent = S.theme === "night" ? "Day theme" : "Night theme";
  $("vault").textContent = S.vault ? "Vault: " + S.vault : "Folder: " + S.folder;
  const g = sort(S.tasks), left = g.today.filter(t => !t.done).length, main = $("main"), top = main.scrollTop;
  const was = document.activeElement, hadRow = focusRow || was.classList.contains("om-task"), order = [...document.querySelectorAll("[data-key]")].map(e => e.dataset.key);
  side(`${g.today.length - left} of ${g.today.length}`);
  if (S.missing) {
    main.replaceChildren(el("p", {class: "om-body om-late"}, `The folder ${S.folder} is missing. Put it back and Omnia will carry on.`));
    return;
  }
  const found = !editing || followEdit(), caret = editing?.form?.contains(was) && was.tagName === "INPUT" && [was.selectionStart, was.selectionEnd];
  main.replaceChildren(
    el("div", {class: "om-grid"},
      panel("Today", `${left} left`, g.today, "Nothing for today."),
      panel("Next 7 days", g.week.length, g.week, "Nothing planned.")),
    el("div", {class: "om-grid"},
      panel("Tasks", g.all.length, g.all, "Every task you add shows up here."),
      panel("Done", g.done.length, g.done.slice(0, 50), "Finished tasks move here the next day.")));
  main.scrollTop = top;
  if (editing && !(editing.form?.isConnected)) {
    // Its task is gone or was reworded outside: keep what was typed in view.
    main.prepend(editing.form);
    if (!found) editing.form.querySelector(".bad").textContent = "This task was changed in Obsidian. Copy what you need, then press Cancel.";
  }
  if (caret) { was.focus(); was.setSelectionRange(...caret); }
  // Keep the keyboard where it was, or on the next row if that one left.
  if (hadRow) {
    const rows = [...document.querySelectorAll(".om-task")];
    (rows.find(r => r.dataset.key === focusKey) || rows[Math.min(order.indexOf(focusKey), rows.length - 1)])?.focus();
  }
}

// ---------- sidebar: only TASK exists so far
const FN = [["DAY", "home"], ["TASK"], ["CAL", "calendar"], ["PLAN", "planning"], ["NOTE", "notes"], ["LOG", "journal"], ["WORD", "Bible"], ["PRAY", "prayer"], ["FOOD", "diet"], ["GYM", "training"], ["BOOK", "reading"], ["FILM", "films"], ["PICS", "photos"], ["HEAT", "habits"], ["WEEK", "review"], ["LINK", "links"]];
const side = count => $("side").replaceChildren(...FN.map(([c, d]) => c === "TASK"
  ? el("button", {"aria-current": "page"}, el("b", {}, c), el("span", {}, count))
  : el("button", {disabled: true, title: "Not built yet"}, el("b", {}, c), el("span", {}, d))));

// ---------- command line
const cmd = $("cmd"), menu = $("menu");
let picks = [], pick = 0, asked = 0;
async function suggest() {
  const typed = cmd.value.trim(), n = ++asked;
  if (!typed) { picks = []; return paint(); }
  const p = await call("preview", typed);
  if (n !== asked) return;  // a newer keystroke is on its way
  picks = [p];
  if (p.due || p.high) picks.push({text: typed, due: null, high: false, plain: true});
  pick = 0;
  paint();
}
function paint() {
  menu.replaceChildren(...picks.map((p, i) => el("li", {role: "option", "aria-selected": String(i === pick),
    onpointerdown: e => { e.preventDefault(); pick = i; submit(); }},
    el("b", {}, "TASK"), el("span", {}, p.plain ? `Add “${p.text}” exactly as typed` : `Add “${p.text}”`),
    el("span", {class: "om-muted"}, [p.high && "important", p.due ? (p.due === S.today ? "today" : nice(p.due)) : "no date"].filter(Boolean).join(", ")))));
  menu.hidden = !picks.length;
  cmd.setAttribute("aria-expanded", String(!!picks.length));
}
async function submit() {
  const typed = cmd.value.trim();
  if (!typed) return cmd.focus();
  if (busy) return;
  // Enter can beat the preview, so read the words again if it has.
  const plain = pick && picks[pick].plain && picks[pick].text === typed;
  let p = picks[pick];
  if (!plain) {
    busy = true;
    try { p = await call("preview", typed); } catch (e) { return say(e.message, true); } finally { busy = false; }
  }
  if (await act("add", p.text, p.due, p.high)) { cmd.value = ""; picks = []; asked++; paint(); }
}
cmd.oninput = () => { pick = 0; return suggest(); };
cmd.onfocus = suggest;
cmd.onblur = () => { menu.hidden = true; };
cmd.onkeydown = e => {
  if (e.isComposing) return;
  if (e.key === "Enter") submit();
  else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && picks.length) { pick = (pick + 1) % picks.length; paint(); }
  else if (e.key === "Escape") { cmd.value = ""; suggest(); cmd.blur(); }
  else return;
  e.preventDefault();
};
$("go").onpointerdown = e => e.preventDefault();
$("go").onclick = submit;

// ---------- keys, clock, theme
$("undo").onclick = () => act("undo");
$("theme").onclick = async () => { if (!S) return; S.theme = S.theme === "night" ? "day" : "night"; document.documentElement.dataset.theme = S.theme; $("theme").textContent = S.theme === "night" ? "Day theme" : "Night theme"; await call("theme", S.theme); };
document.addEventListener("keydown", e => {
  if (e.target.tagName === "INPUT" || editing) return;
  if (e.key === "/") cmd.focus();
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
refresh();
