"use strict";
// The calendar page. Events come from Calendar.md (E) and from Google (G);
// tasks with a day are drawn between them.
let E = {events: [], today: [], bad: []}, G = null, gShown = "";
const C = {view: "month", month: "", sel: "", from: "", to: "", jump: null, panel: false, fetching: false, tap: null};

const monthOf = d => d.slice(0, 7);
const shift = (month, n) => { const d = at(month + "-01"); d.setMonth(d.getMonth() + n); return monthOf(iso(d)); };
const FULL = "January February March April May June July August September October November December".split(" ");
const LONG = "Sunday Monday Tuesday Wednesday Thursday Friday Saturday".split(" ");
const long = s => { const d = at(s); return `${LONG[d.getDay()]} ${d.getDate()} ${FULL[d.getMonth()]}`; };
const titled = month => `${FULL[+month.slice(5) - 1]} ${month.slice(0, 4)}`;
const between = (a, b) => Math.round((at(b) - at(a)) / 864e5);

// ---------- which days are on the page
function monthSpan(month) {
  const first = month + "-01", last = plus(shift(month, 1) + "-01", -1);
  return [plus(first, -((at(first).getDay() + 6) % 7)), plus(last, (7 - at(last).getDay()) % 7)];
}
const spanOf = () => C.view === "days" ? [C.from, C.to] : monthSpan(C.month);
// Called with the date in the notes' reply, so also when midnight passes.
function newDay(today) {
  if (!C.sel || C.sel === S?.today && today !== S.today && !editing) {
    C.sel = today;
    C.month = monthOf(today);
    [C.from, C.to] = [today, plus(today, 60)];
  }
}
// Make sure a day is on the page, and select it.
function look(day, end = day) {
  if (C.sel >= day && C.sel <= end) day = C.sel;
  C.sel = day;
  const [lo, hi] = monthSpan(C.month);
  if (day < lo || day > hi) C.month = monthOf(day);
  if (day < C.from || day > C.to) [C.from, C.to] = [day, plus(day, 60)];
  C.jump = day;
}
async function show(day) { if (leave()) { look(day); C.month = monthOf(day); draw(); await refresh(); pull(); } }

// ---------- Google
let pulls = 0;
async function pull(ask = false) {
  if (!S?.google) { if (G) { G = null; gShown = ""; draw(); } return; }
  const [lo, hi] = spanOf(), n = ++pulls;
  let g;
  try { g = await call("google", plus(lo, -35), plus(hi, 35), ask); }
  catch (e) { g = {step: "error", calendars: [], events: [], today: [], trouble: [e.message]}; }
  if (n !== pulls || !S.google) return;
  const text = JSON.stringify(g);
  if (text === gShown) return;
  G = g;
  gShown = text;
  draw();
}
// Google's news arrives a while after asking, so look often just after that,
// and while someone is signing in. Otherwise once a minute is enough.
let beat = 0, asks = -1e9;
const since = () => performance.now() - asks;
function freshen(min = 6e4) {
  const ask = since() > min;
  if (ask) asks = performance.now();
  return pull(ask);
}
setInterval(() => {
  if (!S?.google) return;
  if (since() > 3e5) freshen();
  else if (G?.step !== "ready" || since() < 3e4 || ++beat % 15 === 0) pull();
}, 4000);

const targets = () => [{id: "note", name: "Obsidian"}, ...(G?.calendars || []).filter(c => c.write)];
const target = () => targets().find(c => c.id === S.add_to) || targets()[0];
const openAccounts = () => call("open_accounts").catch(e => say(e.message, true));
async function link() {
  C.panel = true;
  await call("google_link", true);
  S.google = true;
  draw();
  await freshen(0);
  if (G?.step === "none") openAccounts();
}
async function unlink() {
  await call("google_link", false);
  S.google = false;
  C.panel = false;
  await pull();
  await refresh();
  draw();
  say("Google Calendar is no longer shown. Nothing was deleted.");
}
function googlePanel() {
  const btn = (label, fn, c = "") => el("button", {class: "om-btn " + c, onclick: fn}, label);
  const p = (...x) => el("p", {}, ...x), accounts = btn("Open Online Accounts", openAccounts, "p"), stop = btn("Stop linking", unlink);
  const body = {
    none: () => [p("1. In the Online Accounts window, choose Google and sign in."), p("2. Leave Calendar switched on."), p("3. Come back here. Your calendars show up by themselves."),
      p(el("span", {class: "om-muted"}, "Google will ask about GNOME: that is the part of Linux Mint that signs in. Omnia never sees your password.")), el("div", {class: "om-wrap"}, accounts, stop)],
    waiting: () => [p("Signed in. Fetching your calendars, which can take a minute…"), el("div", {class: "om-wrap"}, stop)],
    off: () => [p("Calendar is switched off for this Google account. Switch it on in Online Accounts."), el("div", {class: "om-wrap"}, accounts, stop)],
    error: () => [el("div", {class: "om-wrap"}, stop)],
  }[G?.step];
  const list = () => [
    G.step === "expired" && el("div", {class: "om-wrap"}, el("span", {class: "om-late"}, "Google wants you to sign in again."), accounts),
    ...G.calendars.map(c => el("label", {class: "pickcal"},
      el("input", {type: "checkbox", checked: !S.hidden.includes(c.id), onchange: async e => { await call("google_show", c.id, e.target.checked); await refresh(); pull(); }}),
      el("span", {}, c.name), el("span", {class: "om-muted"}, c.account + (c.write ? "" : ", read-only")))),
    el("div", {class: "om-wrap"}, el("span", {class: "om-muted"}, "New events go to"), ...choices(targets(), target().id, async id => { S.add_to = id; await call("add_to", id); })),
    el("div", {class: "om-wrap"}, btn("Add another account", openAccounts), btn("Unlink", unlink))];
  return el("section", {class: "google", "aria-label": "Google Calendar"},
    ...(G ? (body || list)() : [p("Looking for your Google calendars…")]),
    ...(G?.trouble || []).map(t => el("p", {class: "om-late"}, t)));
}
// A row of buttons of which one is on.
function choices(list, now, pickIt) {
  const all = list.map(c => el("button", {class: "om-btn", type: "button", "aria-pressed": String(c.id === now),
    onclick: () => { all.forEach((b, i) => b.setAttribute("aria-pressed", String(list[i] === c))); pickIt(c.id); }}, c.name));
  return all;
}

// ---------- what is on each day
const isTask = x => !x.src;
const starts = (e, d) => e.start && e.day === d ? e.start : "";
function agenda(lo, hi) {
  const days = new Map();
  const put = (d, x) => { if (d >= lo && d <= hi) days.has(d) ? days.get(d).push(x) : days.set(d, [x]); };
  for (const e of [...E.events, ...(G?.events || [])])
    for (let d = e.day < lo ? lo : e.day; d <= e.end && d <= hi; d = plus(d, 1)) put(d, e);
  for (const t of S.tasks) if (t.due) put(t.due, t);
  const order = (x, d) => isTask(x) ? `3${+x.done}${x.rank}` : e2(x, d);
  const e2 = (e, d) => starts(e, d) ? "2" + e.start + e.text : e.day < e.end ? "0" + e.day + e.text : "1" + e.text;
  for (const [d, list] of days) list.sort((a, b) => { const x = order(a, d), y = order(b, d); return x < y ? -1 : x > y ? 1 : 0; });
  return days;
}
const hours = (e, d) => !e.start ? "all day" : e.day === e.end ? e.start + (e.stop ? "–" + e.stop : "")
  : d === e.day ? "from " + e.start : d === e.end && e.stop ? "until " + e.stop : "all day";
function nextUp() {
  const now = new Date(), t = String(now.getHours()).padStart(2, "0") + ":" + String(now.getMinutes()).padStart(2, "0");
  const today = [...E.today, ...(G?.today || [])], next = today.map(e => starts(e, S.today)).filter(s => s >= t && s).sort()[0];
  return next ? "next " + next : today.length ? `${today.length} today` : "calendar";
}

// ---------- one event in a list of a day
const eventKey = (e, d) => ["Event", d, e.src, e.file || e.cal, e.line ?? e.uid + e.rid, e.day].join("\n");
function eventRow(e, d) {
  const k = eventKey(e, d);
  if (editing?.k === k) return editing.form ||= eventForm(e);
  const r = el("div", {class: "om-row om-task", tabindex: 0, "data-key": k,
    onclick: () => openItem(e, d), onfocus: () => focusKey = k,
    onkeydown: x => {
      if (x.target !== r) return;
      if (x.key === "Enter") openItem(e, d);
      else if (x.key === "Delete") removeEvent(e);
      else return;
      x.preventDefault();
    }},
    el("span", {class: "when"}, hours(e, d)),
    el("span", {class: "t"}, ...words(e.text)),
    el("span", {class: "om-r om-muted"}, [e.day < e.end && d < e.end && "to " + nice(e.end), e.repeat && "repeats", e.where].filter(Boolean).join(", ")));
  r.item = e;
  r.day = d;
  return r;
}
const removeEvent = e => e.locked ? say(e.locked, true) : act(e.repeat && !e.odd ? "skip_event" : "delete_event", e);
function openItem(x, d) {
  if (x.locked) return say(x.locked);
  const k = isTask(x) ? key(x, "Day") : eventKey(x, d);
  if (editing?.k === k || !leave()) return;
  C.sel = d;
  editing = {k, t: x, where: isTask(x) ? "Day" : d};
  say("");
  draw();
}
function addOn(d) {
  if (editing?.k === "new\n" + d || !leave()) return;
  C.sel = d;
  editing = {k: "new\n" + d, t: {src: "new", day: d}, where: d};
  say("");
  draw();
}
function followEvent() {
  const {t, where} = editing;
  if (t.src === "new") return true;
  const same = t.src === "google" ? (G?.events || []).find(e => e.cal === t.cal && e.uid === t.uid && e.rid === t.rid)
    : E.events.filter(e => e.raw === t.raw && e.day === t.day).sort((a, b) => Math.abs(a.line - t.line) - Math.abs(b.line - t.line))[0];
  if (same && t.src === "note") t.line = same.line;
  editing.k = same ? eventKey(t, where) : null;
  return !!same;
}
// The rows of one day, with the form for a new one when it is open there.
const dayRows = (d, items) => [
  ...items.map(x => isTask(x) ? row(x, "Day") : eventRow(x, d)),
  editing?.k === "new\n" + d && (editing.form ||= eventForm(editing.t))].filter(Boolean);

function eventForm(e) {
  const fresh = e.src === "new", series = e.src === "google" && !!e.repeat;
  let kind = "event", to = target().id;
  const input = (value, placeholder = "") => el("input", {value, placeholder, spellcheck: "false"});
  const field = (label, i, c = "") => el("label", {class: "om-field " + c}, el("span", {}, label), i);
  const btn = (label, fn, c = "") => el("button", {class: "om-btn " + c, type: "button", onclick: fn}, label);
  const first = e.first || e.day, last = e.src === "google" ? e.end : e.last;
  const text = input(fresh ? "" : e.text), start = input(e.start || "", "9:00"), stop = input(e.stop || "", "10:00"), repeat = input(e.repeat || "", "every mon and wed until 4 jun");
  const when = input(typable(first) + (last && last > first ? " to " + typable(last) : ""), "fri, or 5 jan to 8 jan");
  const note = el("p", {class: "bad", role: "alert"});
  const gone = fn => () => { closeEdit(); fn(); };
  const times = el("div", {class: "times"}, field("Day" + (e.repeat ? " it starts" : ""), when), field("From", start, "ev"), field("To", stop, "ev"));
  const again = [field("Repeat", repeat), el("div", {class: "om-wrap"}, ...[["Never", ""], ["Every week", "every week"], ["Every weekday", "every weekday"], ["Every month", "every month"]].map(([l, v]) => btn(l, () => { repeat.value = v; repeat.focus(); })))];
  const dest = fresh && targets().length > 1 && el("div", {class: "om-wrap ev"}, el("span", {class: "om-muted"}, "Keep it in"), ...choices(targets(), to, id => to = id));
  const run = async () => {
    if (fresh && kind === "task") {
      const due = when.value.trim() ? await call("date", when.value) : null;
      if (when.value.trim() && !due) throw new Error(`“${when.value.trim()}” is not a day I know. Try fri or 5 jan.`);
      const said = await call("add", text.value, due, false);
      return due ? {said, day: due} : said;
    }
    const values = [text.value, when.value, start.value, stop.value, series ? "" : repeat.value];
    return fresh ? call("add_event", to, ...values) : call("edit_event", e, ...values);
  };
  const form = el("form", {class: "edit",
    onsubmit: saver(note, run, e.src === "google" || fresh && !!G),
    onkeydown: x => { if (x.key === "Escape") { x.stopPropagation(); closeEdit(); } }},
    fresh && el("div", {class: "om-wrap"}, ...choices([{id: "event", name: "Event"}, {id: "task", name: "Task"}], kind, id => { kind = id; form.classList.toggle("astask", id === "task"); text.focus(); })),
    field(fresh ? "What" : "Event", text),
    series ? el("p", {class: "om-muted"}, "Its days and times repeat, so change those in Google Calendar.") : times,
    e.src !== "google" && el("div", {class: "again ev"}, ...again),
    dest, note,
    el("div", {class: "om-wrap"}, el("button", {class: "om-btn p"}, "Save"), btn("Cancel", closeEdit),
      e.src === "note" && btn("Open note", () => call("open_note", e.file).catch(x => note.textContent = x.message)),
      !fresh && e.repeat && !e.odd && btn("Skip this day", gone(() => act("skip_event", e))),
      !fresh && btn(e.repeat ? "Delete all" : "Delete", gone(() => act("delete_event", e)), "w")));
  return opened(form, text);
}

// ---------- the page
function bar() {
  const google = el("button", {class: "om-btn", "aria-pressed": S.google ? String(C.panel) : null, onclick: () => { if (!S.google) return link(); C.panel = !C.panel; draw(); }},
    S.google ? "Google" : "Link Google Calendar", S.google && G && (["off", "expired", "error"].includes(G.step) || G.trouble.length > 0) && el("span", {class: "om-late"}, " !"));
  const view = choices([{id: "month", name: "Month"}, {id: "days", name: "Days"}], C.view, setView);
  return el("header", {class: "bar"}, el("h2", {id: "title"}, titled(C.month)),
    el("div", {class: "seg"}, el("button", {class: "om-btn", "aria-label": "Month before", onclick: () => step(-1)}, "‹"),
      el("button", {class: "om-btn", onclick: () => show(S.today)}, "Today"),
      el("button", {class: "om-btn", "aria-label": "Month after", onclick: () => step(1)}, "›")),
    el("div", {class: "seg", role: "group", "aria-label": "View"}, ...view), google);
}
function setView(v) {
  if (!leave()) return draw();
  C.view = v;
  if (v === "days") { [C.from, C.to] = [C.sel, plus(C.sel, 60)]; C.jump = C.sel; } else C.month = monthOf(C.sel);
  call("view", v);
  draw();
  refresh();
  pull();
}
function step(n) {
  const month = shift(C.month, n);
  show(month === monthOf(S.today) ? S.today : month + "-01");
}
const calendar = () => [bar(), S.google && C.panel && googlePanel(),
  S.unread.length > 0 && el("p", {class: "om-body om-late"}, `Could not read ${S.unread.join(", ")}. The rest is shown.`), ...(C.view === "days" ? daysView() : monthView())].filter(Boolean);

function monthView() {
  const [lo, hi] = monthSpan(C.month), days = agenda(lo, hi), weeks = (between(lo, hi) + 1) / 7, main = $("main");
  // Rows share the window, and leave room for the two lists below.
  const narrow = main.clientWidth < 500, high = narrow ? 48 : Math.max(88, Math.min(148, Math.floor((main.clientHeight - 320) / weeks)));
  const room = narrow ? 0 : Math.floor((high - 28) / 20), cells = [];
  for (let d = lo; d <= hi; d = plus(d, 1)) cells.push(cell(d, days.get(d) || [], room));
  const loose = S.tasks.filter(t => !t.due && !t.done).reverse(), items = days.get(C.sel) || [];
  const day = el("section", {class: "om-panel", "aria-label": long(C.sel), "data-day": C.sel},
    el("header", {}, el("b", {}, "DAY"), el("span", {}, long(C.sel)), el("button", {class: "plus", onclick: () => addOn(C.sel)}, "+ Add")), ...dayRows(C.sel, items));
  if (day.children.length < 2) day.append(el("p", {class: "none"}, "Nothing on this day."));
  return [
    el("div", {class: "dow", "aria-hidden": "true"}, ..."Mon Tue Wed Thu Fri Sat Sun".split(" ").map(x => el("span", {}, x))),
    el("div", {class: "month", role: "grid", "aria-label": titled(C.month), style: `grid-auto-rows:${high}px`}, ...cells),
    el("div", {class: "om-grid"}, day,
      el("section", {class: "om-panel", "aria-label": "Tasks with no day"},
        el("header", {}, el("b", {}, "TASK"), el("span", {}, "No day yet"), el("span", {class: "om-r om-muted"}, loose.length ? "drag onto a day" : "")),
        ...(loose.length ? loose.map(t => row(t, "Loose")) : [el("p", {class: "none"}, "Every task has a day.")])))];
}
function cell(d, items, room) {
  const n = +d.slice(8), fits = items.length <= room ? room : Math.max(0, room - 1), more = items.length - fits;
  return el("div", {class: "cell" + (monthOf(d) === C.month ? "" : " out") + (d === S.today ? " today" : "") + (items.length * 2 <= room ? " airy" : ""), role: "gridcell", "data-day": d,
    tabindex: d === C.sel ? 0 : -1, "aria-selected": String(d === C.sel), "aria-label": `${long(d)}, ${items.length || "nothing"} on it`, onclick: () => tap(d)},
    el("b", {}, n === 1 ? `1 ${MON[at(d).getMonth()]}` : n),
    ...items.slice(0, fits).map(x => chip(x, d)),
    more > 0 && el("span", {class: "more"}, room ? `+${more} more` : `+${more}`));
}
function chip(x, d) {
  const task = isTask(x), from = !task && starts(x, d);
  const c = el("div", {class: "chip" + (task ? " task" + (x.done ? " done" : x.due < S.today ? " old" : "") : from ? "" : " allday"), title: (task ? "" : hours(x, d) + " ") + x.text,
    onclick: e => { e.stopPropagation(); C.tap = null; openItem(x, d); }}, task ? el("i", {}) : from && el("time", {}, from), !task && from && " ", x.text.replace(/\[\[(?:[^\]|]+\|)?([^\]]+)\]\]/g, "$1"));
  c.item = x;
  c.day = d;
  return c;
}
// One tap selects, a second one adds. Timed here because the first redraws the cell.
function tap(d) {
  const now = performance.now(), twice = C.tap?.d === d && now - C.tap.t < 450;
  C.tap = twice ? null : {d, t: now};
  if (twice) return addOn(d);
  if (!leave()) return;
  C.sel = d;
  draw();
  focusCell();
}
const focusCell = () => main.querySelector('.cell[aria-selected="true"]')?.focus({preventScroll: true});

function daysView() {
  const days = agenda(C.from, C.to), out = [el("button", {class: "earlier", onclick: () => extend(-1)}, "Earlier days")];
  for (let d = C.from; d <= C.to; d = plus(d, 1)) {
    if (d === C.from || d.endsWith("-01")) out.push(el("h3", {class: "newmonth"}, titled(monthOf(d))));
    const x = at(d), rows = dayRows(d, days.get(d) || []);
    out.push(el("section", {class: "day" + (d === S.today ? " today" : "") + (x.getDay() % 6 ? "" : " rest"), "data-day": d, "aria-label": long(d), onclick: e => { if (!e.target.closest(".om-task,form,button")) tap(d); }},
      el("div", {class: "date" + (d === C.sel ? " sel" : "")}, el("span", {}, DAY[x.getDay()]), el("b", {}, x.getDate()), d === S.today && el("span", {class: "now"}, "today")),
      el("div", {class: "items"}, ...rows),
      el("button", {class: "plus", "aria-label": `Add on ${long(d)}`, onclick: () => addOn(d)}, "+")));
  }
  return out;
}
// The list goes on for as long as you scroll, in both directions.
async function extend(way) {
  if (C.fetching) return;
  C.fetching = true;
  if (way > 0) { C.to = plus(C.to, 60); if (between(C.from, C.to) > 400) C.from = plus(C.from, 60); }
  else { C.from = plus(C.from, -30); if (between(C.from, C.to) > 400) C.to = plus(C.to, -30); }
  try { await refresh(); } finally { C.fetching = false; }
  pull();
}
function topDay() {
  const y = main.querySelector(".bar")?.getBoundingClientRect().bottom;
  for (const r of main.querySelectorAll(".day")) { const b = r.getBoundingClientRect(); if (b.bottom > y + 4) return {d: r.dataset.day, y: b.top}; }
}
// A redraw must not move the days under someone's eyes. Returns what to do after it.
function holdScroll() {
  const jump = C.jump, was = C.view === "days" && !jump && topDay();
  C.jump = null;
  return () => {
    if (C.view !== "days") return;
    const d = jump || was?.d, r = d && main.querySelector(`.day[data-day="${d}"]`);
    const head = r?.previousElementSibling.matches(".newmonth") ? r.previousElementSibling.offsetHeight : 0;
    if (r) main.scrollTop += r.getBoundingClientRect().top - (jump ? main.querySelector(".bar").getBoundingClientRect().bottom + head : was.y);
    lastTop = main.scrollTop;  // only a person scrolling up asks for earlier days
    onScroll();
  };
}
let lastTop = 0;
function onScroll() {
  if (page !== "cal" || C.view !== "days") return;
  const top = topDay(), up = main.scrollTop < lastTop;
  lastTop = main.scrollTop;
  if (top) { C.month = monthOf(top.d); $("title").textContent = titled(C.month); }
  if (main.scrollHeight - main.scrollTop - main.clientHeight < 600) extend(1);
  else if (up && main.scrollTop < 40) extend(-1);
}
const main = $("main");
main.onscroll = onScroll;
let sized = 0;
window.onresize = () => { cancelAnimationFrame(sized); sized = requestAnimationFrame(() => S && page === "cal" && C.view === "month" && draw()); };

function calKey(e) {
  if (e.ctrlKey || e.altKey || e.metaKey) return false;
  const onCell = !document.activeElement.closest(".om-task,button,a"), move = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7}[e.key];
  if (e.key === "t" || e.key === "T") show(S.today);
  else if (e.key === "PageUp" && C.view === "month") step(-1);
  else if (e.key === "PageDown" && C.view === "month") step(1);
  else if (e.key === "Enter" && onCell) addOn(C.sel);
  else if (move && onCell && C.view === "month") {
    const day = plus(C.sel, move);
    if (monthOf(day) === C.month) { C.sel = day; draw(); } else { look(day); C.month = monthOf(day); draw(); refresh(); pull(); }
    focusCell();
  } else return false;
  return true;
}

// ---------- dragging something to another day
let drag = null, dropped = 0;
main.addEventListener("pointerdown", e => {
  if (page !== "cal" || e.button || e.target.closest("input,button,a,form")) return;
  const from = e.target.closest(".chip,.om-task");
  if (from?.item) drag = {x: e.clientX, y: e.clientY, item: from.item, day: from.day, ghost: null};
});
const over = e => document.elementFromPoint(e.clientX, e.clientY)?.closest("[data-day]");
function endDrag() {
  drag?.ghost?.remove();
  document.querySelectorAll(".drop").forEach(x => x.classList.remove("drop"));
  document.body.classList.remove("dragging");
  drag = null;
}
window.addEventListener("pointermove", e => {
  if (!drag) return;
  if (!e.buttons) return endDrag();
  if (!drag.ghost) {
    if (Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 6) return;
    const x = drag.item, no = x.locked || x.repeat && !isTask(x) && (x.src === "google" ? "This event repeats. Change its day in Google Calendar." : "This event repeats. Open it to change the day it starts.");
    if (no) { say(no); dropped = performance.now(); return endDrag(); }
    document.body.append(drag.ghost = el("div", {class: "ghost"}, x.text));
    document.body.classList.add("dragging");
  }
  drag.ghost.style.transform = `translate(${e.clientX + 10}px,${e.clientY + 10}px)`;
  const box = main.getBoundingClientRect(), to = over(e);
  if (e.clientY > box.bottom - 40) main.scrollTop += 14; else if (e.clientY < box.top + 70) main.scrollTop -= 14;
  document.querySelectorAll(".drop").forEach(x => x !== to && x.classList.remove("drop"));
  to?.classList.add("drop");
});
window.addEventListener("pointerup", e => {
  if (!drag) return;
  const {item, day, ghost} = drag, to = ghost && over(e)?.dataset.day;
  endDrag();
  if (!ghost) return;
  dropped = performance.now();
  if (!to || !leave()) return;
  if (isTask(item)) { if (to !== item.due) act("move", item.file, item.line, item.raw, to); }
  else if (to !== day) act("move_event", item, between(day, to));
});
window.addEventListener("pointercancel", endDrag);
window.addEventListener("blur", endDrag);
// Letting go also counts as a click on what is underneath: swallow that one.
window.addEventListener("click", e => { if (performance.now() - dropped < 120) { e.stopPropagation(); e.preventDefault(); } }, true);

// ---------- what the command line offers
const spoken = e => [e.when.split(" to ").map(d => d === S.today ? "today" : nice(d)).join(" to "), e.start && e.start + (e.stop ? "–" + e.stop : ""), e.repeat].filter(Boolean).join(", ");
const eventPick = (e, to, how = "") => ({code: "CAL", label: `Add “${e.text}”${how}${targets().length > 1 ? ` to ${to.name}` : ""}`, note: spoken(e), args: ["add_event", to.id, e.text, e.when, e.start, e.stop, e.repeat]});
async function calOptions(typed) {
  const {event, task} = await call("preview_event", typed, C.sel), first = target();
  const plain = {text: typed, when: C.sel, start: "", stop: "", repeat: ""};
  return [eventPick(event, first), ...targets().filter(c => c.id !== first.id).map(c => eventPick(event, c)),
    {code: "TASK", label: `Add “${task.text}” as a task`, note: [task.high && "important", task.due === S.today ? "today" : nice(task.due)].filter(Boolean).join(", "), args: ["add", task.text, task.due, task.high]},
    ...(event.text !== typed ? [eventPick(plain, first, " exactly as typed")] : [])];
}
// On the task page, words with a time in them could be an event.
async function timed(typed) {
  const {event} = await call("preview_event", typed, S.today);
  return event.start ? [eventPick(event, target(), " as an event")] : [];
}

PAGES.cal = {
  hint: "Write an event: Dentist tue 9:00-10:00", label: "Add to the calendar",
  keys: [["/", "add"], ["Arrows", "day"], ["Enter", "new"], ["PgDn", "month"], ["T", "today"]],
  value: nextUp, draw: calendar, options: calOptions, key: calKey,
  land: did => look(did.day, did.end),
  enter() { look(C.sel); draw(); refresh(); pull(); },
};
