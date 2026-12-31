"use strict";
// Food, training, films, books and habits. Their data comes with every refresh, in V.
let V = null;
const F = {food: "", gym: "", lift: "", book: "", heat: "", year: 0, tonight: 0};
const lifeOf = () => {
  const today = localToday();
  if (F.was !== today) { for (const k of ["food", "gym", "heat"]) if (!F[k] || F[k] === F.was) F[k] = today; F.was = today; F.year ||= +today.slice(0, 4); }
  return [F.food, F.gym, F.lift];
};
const localToday = () => iso(new Date());
const fmt = n => (+n || 0).toLocaleString("en", {maximumFractionDigits: 2});
const dayWord = d => d === S.today ? "Today" : d === plus(S.today, -1) ? "Yesterday" : nice(d);
const showIn = (k, v) => { if (!leave()) return; F[k] = v; return refresh().then(() => draw()); };
const fillIn = words => { cmd.value = words; cmd.focus(); suggest(); };
const small = (label, onclick, props = {}) => el("button", {class: "om-btn", onclick, ...props}, label);
const box = (code, title, right, ...kids) => el("section", {class: "om-panel", "aria-label": title}, el("header", {}, el("b", {}, code), el("span", {}, title), el("span", {class: "om-r om-muted"}, right ?? "")), ...kids);
const nothing = text => el("p", {class: "none"}, text);
const grid = (cols, ...kids) => { const g = el("div", {class: "om-grid"}, ...kids); g.style.setProperty("--c", cols); g.classList.add("own"); return g; };
const gauge = (words, n, all, right) => el("div", {class: "meter"}, el("span", {}, words), el("span", {class: "track"}, el("i", {style: `width:${all ? Math.min(100, 100 * n / all) : 0}%`})), el("span", {class: "om-muted"}, right));
const big = (n, words) => el("div", {class: "stat"}, el("span", {class: "om-big"}, n), el("span", {class: "om-muted"}, words));
// ‹ day › in a panel's heading.
function dayNav(k) {
  const d = F[k];
  return el("span", {class: "seg daynav"}, small("‹", () => showIn(k, plus(d, -1)), {"aria-label": "Day before"}), small(dayWord(d), () => showIn(k, S.today), {title: "Back to today"}),
    small("›", () => showIn(k, plus(d, 1)), {"aria-label": "Day after", disabled: d >= S.today}));
}
const rated = n => n ? el("span", {class: "rate"}, el("span", {class: "marks", "aria-hidden": "true"}, ...[1, 2, 3, 4, 5].map(i => el("i", {class: n >= i ? "f" : n >= i - .5 ? "h" : ""}))), ` ${n}`) : el("span", {class: "om-muted"}, "Not rated");

// ---------- one line that can be edited
const allLines = () => [...V.food.rows.map(r => ({...r, kind: "food"})), ...V.gym.rows.map(r => ({...r, kind: "gym"})), ...V.gym.plan.map(r => ({...r, kind: "plan"})),
  ...V.films.seen.map(r => ({...r, kind: "film"})), ...V.films.watch.map(r => ({...r, kind: "watch"})), ...V.habits.map(r => ({...r, kind: "habit"})), ...V.books.flatMap(b => b.quotes.map(q => ({...q, kind: "quote"})))];
function followLine() {
  const {t, where} = editing;
  if (t.kind === "book") return V.books.some(b => b.file === t.file);
  if (t.kind === "goals" || t.kind === "dinner" || t.kind === "boxd") return true;
  const same = allLines().filter(x => x.kind === t.kind && x.file === t.file && x.raw === t.raw).sort((a, b) => Math.abs(a.line - t.line) - Math.abs(b.line - t.line))[0];
  if (same) t.line = same.line;
  editing.k = same ? key(t, where) : null;
  return !!same;
}
const LABEL = {food: "What you ate", gym: "Exercise", plan: "Every week", film: "Film", watch: "Film", habit: "Habit", quote: "Highlight"};
const dropLine = t => act("life_remove", {file: t.file, line: t.line, raw: t.raw});
function lineForm(t, k) {
  const text = el("input", {value: t.typed, spellcheck: "false"}), day = t.day && el("input", {value: t.day === S.today ? "today" : typable(t.day), spellcheck: "false"}), note = el("p", {class: "bad", role: "alert"});
  return opened(el("form", {class: "edit", "data-key": k, onkeydown: escapes, onsubmit: saver(note, () => call("life_change", t.kind, {file: t.file, line: t.line, raw: t.raw}, text.value, day ? day.value : null))},
    el("label", {class: "om-field"}, LABEL[t.kind], text), day && el("label", {class: "om-field"}, "Day", day), note,
    el("div", {class: "om-wrap"}, el("button", {class: "om-btn p"}, "Save"), small("Cancel", closeEdit, {type: "button"}), small("Delete", () => { closeEdit(); dropLine(t); }, {type: "button", class: "om-btn w"}))), text);
}
const escapes = e => { if (e.key === "Escape") { e.stopPropagation(); closeEdit(); } };
function lineRow(t, kind, where, cells, props = {}) {
  t = {...t, kind};
  const k = key(t, where);
  if (editing?.k === k) return editing.form ||= lineForm(editing.t, k);
  const open = () => { if (!leave()) return; editing = {k, t, where}; say(""); draw(); };
  const r = el("div", {class: "om-row om-task cells", tabindex: 0, "data-key": k, onfocus: () => focusKey = k, onclick: open, ...props,
    onkeydown: e => { if (e.target !== r) return; if (e.key === "Enter") open(); else if (e.key === "Delete") dropLine(t); else return; e.preventDefault(); e.stopPropagation(); }}, ...cells);
  return r;
}
// A form that is not about one line: goals, a dinner, a book.
function ownForm(t, where, open, build) {
  const k = key(t, where);
  if (editing?.k === k) return editing.form ||= build(k);
  return open(() => { if (!leave()) return; editing = {k, t, where}; say(""); draw(); }, k);
}
const t = (words, cls = "t") => el("span", {class: cls}, words);
const lifeOptions = (kind, day = () => null, file = () => null) => async typed => (await call("life_options", kind, typed, day(), file())).map(o => ({
  code: page.toUpperCase(), label: o.label, note: /^\d{4}-/.test(o.note) ? nice(o.note) : o.note,
  ...(o.fill ? {go: () => fillIn(o.fill)} : o.book ? {go: () => showIn("book", o.book)} : {args: o.do})}));
const dayKeys = k => e => {
  if (e.ctrlKey || e.altKey || e.metaKey) return false;
  if (e.key === "ArrowLeft") showIn(k, plus(F[k], -1));
  else if (e.key === "ArrowRight") { if (F[k] < S.today) showIn(k, plus(F[k], 1)); }
  else if (e.key.toLowerCase() === "t") showIn(k, S.today);
  else return false;
  return true;
};

// ---------- food
function foodMeters(f) {
  return [gauge("Energy", f.kcal, f.goal.kcal, `${fmt(f.kcal)} / ${fmt(f.goal.kcal)} kcal`), gauge("Protein", f.protein, f.goal.protein, `${fmt(f.protein)} / ${fmt(f.goal.protein)} g`),
    gauge("Water", f.cups, f.goal.cups, `${f.cups} / ${f.goal.cups} cups`)];
}
function goalsForm(k) {
  const g = V.food.goal, [a, b, c] = [g.kcal, g.protein, g.cups].map(v => el("input", {value: v, inputmode: "numeric"})), note = el("p", {class: "bad", role: "alert"});
  return opened(el("form", {class: "edit", "data-key": k, onkeydown: escapes, onsubmit: saver(note, () => call("goals", a.value, b.value, c.value))},
    el("div", {class: "three"}, el("label", {class: "om-field"}, "kcal", a), el("label", {class: "om-field"}, "g protein", b), el("label", {class: "om-field"}, "cups", c)), note,
    el("div", {class: "om-wrap"}, el("button", {class: "om-btn p"}, "Save"), small("Cancel", closeEdit, {type: "button"}))), a);
}
function dinnerRow({day, dinner}) {
  const item = {kind: "dinner", file: "Dinners.md", line: day, day};
  return ownForm(item, "Dinners", (open, k) => el("div", {class: "om-row om-task cells", tabindex: 0, "data-key": k, onfocus: () => focusKey = k, onclick: open, onkeydown: e => {
    if (e.key === "Enter") open(); else if (e.key === "Delete" && dinner) act("dinner", day, ""); else return; e.preventDefault(); e.stopPropagation(); }},
    el("span", {class: "when" + (day === S.today ? " om-amber" : "")}, nice(day).slice(0, 3)), t(dinner?.text || "", "t" + (dinner ? "" : " om-muted")), el("span", {class: "om-r om-muted"}, dinner?.min ? `${dinner.min} min` : dinner ? "" : "plan")), k => {
    const text = el("input", {value: dinner?.typed || "", placeholder: "Salmon and potatoes, 35 min", spellcheck: "false"}), note = el("p", {class: "bad", role: "alert"});
    return opened(el("form", {class: "edit", "data-key": k, onkeydown: escapes, onsubmit: saver(note, () => call("dinner", day, text.value))}, el("label", {class: "om-field"}, `Dinner on ${long(day)}`, text), note,
      el("div", {class: "om-wrap"}, el("button", {class: "om-btn p"}, "Save"), small("Cancel", closeEdit, {type: "button"}))), text);
  });
}
PAGES.food = {
  hint: "What did you eat? Oats 430 kcal 18 g", label: "Add food, water, a dinner or shopping",
  keys: [["/", "add"], ["← →", "day"], ["W", "water"], ["Enter", "edit"]],
  value: () => { const f = V?.food; return f?.day === S.today && f.kcal ? `${fmt(Math.max(0, f.goal.kcal - f.kcal))} left` : "diet"; },
  draw() {
    const f = V.food, left = f.goal.kcal - f.kcal, prot = f.goal.protein - f.protein, gone = S.shopping.filter(x => x.done).length;
    return [grid("1.3fr 1fr",
      box("FOOD", "Eaten", dayNav("food"), ...f.rows.map(r => lineRow(r, "food", "Eaten", [t(r.text), el("span", {class: "om-r n"}, r.kcal ? `${fmt(r.kcal)} kcal` : ""), el("span", {class: "om-r n"}, r.protein ? `${fmt(r.protein)} g` : "")])),
        f.rows.length ? el("div", {class: "om-row cells total"}, t("Total"), el("span", {class: "om-r n"}, `${fmt(f.kcal)} kcal`), el("span", {class: "om-r n"}, `${fmt(f.protein)} g`)) : nothing("Nothing yet. Type what you ate at the top, with kcal and protein if you know them.")),
      box("FOOD", left < 0 ? "Over your goal" : "Left to eat", `of ${fmt(f.goal.kcal)}`, el("div", {class: "stats"}, big(fmt(Math.abs(left)), left < 0 ? "kcal over" : "kcal"), big(fmt(Math.max(0, prot)), "g protein")), ...foodMeters(f),
        el("div", {class: "om-wrap pad"}, small("+ Water", () => act("water", F.food, V.food.cups + 1), {class: "om-btn p"}), small("− Water", () => act("water", F.food, V.food.cups - 1), {disabled: !f.cups}),
          ownForm({kind: "goals", file: "Food.md", line: 0}, "Goals", open => small("Goals", open), goalsForm)))),
    grid("1.3fr 1fr", box("FOOD", "Dinners this week", "", ...f.week.map(dinnerRow)),
      box("TASK", "Shopping list", gone ? small("Clear ticked", () => act("tidy")) : S.shopping.length || "", ...S.shopping.map(x => row(x, "Shopping list")), S.shopping.length ? "" : nothing("Type: buy oats")))];
  },
  options: lifeOptions("food", () => F.food),
  key(e) { if (e.key.toLowerCase() === "w" && !e.ctrlKey) { act("water", F.food, V.food.cups + 1); return true; } return dayKeys("food")(e); },
};

// ---------- training
// A line through the best set of each day, with the days spaced as they were.
function curve(points) {
  const heavy = points.some(p => p[1]), val = p => heavy ? p[1] : p[2], words = p => heavy ? `${p[1]} kg x ${p[2]}` : `${p[2]} reps`;
  const out = el("output", {class: "om-muted"}, points.length > 1 ? "Point at the line to read a day." : "The line starts with your second day.");
  const lo = Math.min(...points.map(val)), hi = Math.max(...points.map(val)), first = points[0][0], days = Math.max(1, between(first, points.at(-1)[0]));
  const x = p => 44 + 420 * (points.length > 1 ? between(first, p[0]) / days : .5), y = v => hi === lo ? 80 : 132 - 104 * (v - lo) / (hi - lo);
  const svg = (tag, props, ...kids) => { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const k in props) e.setAttribute(k, props[k]); e.append(...kids); return e; };
  const pt = svg("circle", {class: "pt", r: 5, cx: x(points.at(-1)), cy: y(val(points.at(-1)))});
  const s = svg("svg", {class: "curve", viewBox: "0 0 560 180", role: "img", "aria-label": `From ${words(points[0])} to ${words(points.at(-1))}`},
    ...[...new Set([lo, (lo + hi) / 2, hi])].flatMap(v => [svg("line", {class: "ax", x1: 44, x2: 464, y1: y(v), y2: y(v)}), svg("text", {x: 36, y: y(v) + 4, "text-anchor": "end"}, fmt(v))]),
    svg("polyline", {class: "ln", points: points.map(p => `${x(p)},${y(val(p))}`).join(" ")}), pt,
    svg("text", {x: 474, y: y(val(points.at(-1))) + 4, class: "now"}, words(points.at(-1))), svg("text", {x: 44, y: 172}, nice(first)), points.length > 1 ? svg("text", {x: 464, y: 172, "text-anchor": "end"}, nice(points.at(-1)[0])) : "");
  s.onpointermove = e => {
    const b = s.getBoundingClientRect(), at = (e.clientX - b.x) * 560 / b.width, p = points.reduce((a, c) => Math.abs(x(c) - at) < Math.abs(x(a) - at) ? c : a);
    pt.setAttribute("cx", x(p)); pt.setAttribute("cy", y(val(p)));
    out.textContent = `${nice(p[0])}: ${words(p)}`;
  };
  return [s, out];
}
PAGES.gym = {
  hint: "Add a set: Squat 100x5x3", label: "Add training",
  keys: [["/", "add"], ["← →", "day"], ["Enter", "edit"], ["Del", "delete"]],
  value: () => { const g = V?.gym; if (!g) return "training"; if (g.week.includes(S.today)) return "trained"; return g.plan.find(p => p.wd === (at(S.today).getDay() + 6) % 7)?.text || "training"; },
  draw() {
    const g = V.gym, wd = (at(S.today).getDay() + 6) % 7, chosen = g.best.find(b => b.lift === g.lift);
    return [grid("1.2fr 1fr",
      box("GYM", "Training", dayNav("gym"), ...g.rows.map(r => lineRow(r, "gym", "Training", r.lift ? [t(r.text), el("span", {class: "om-r n"}, r.kg ? `${fmt(r.kg)} kg` : ""), el("span", {class: "om-r n"}, `${r.reps}${r.sets > 1 ? ` x ${r.sets}` : ""}`), el("span", {class: "om-r w om-" + (r.was === "new best" ? "done" : "muted")}, r.was)] : [t(r.text)])),
        g.rows.length ? g.volume ? el("div", {class: "om-row cells total"}, t("Volume"), el("span", {class: "om-r"}, `${fmt(g.volume)} kg`)) : "" : nothing("Nothing yet. Type a lift at the top: weight x reps x sets. Or something else: Run 5 km 28 min.")),
      box("GYM", chosen ? `${g.lift}, best set` : "Progress", g.curve.length ? `${g.curve.length} day${g.curve.length > 1 ? "s" : ""}` : "", g.curve.length ? el("div", {class: "om-body"}, ...curve(g.curve)) : nothing("Add a lift and its progress is drawn here."))),
    grid("1fr 1fr 1fr",
      box("GYM", "Every week", `${g.week.length} day${g.week.length === 1 ? "" : "s"} trained`, ...g.plan.map(p => lineRow(p, "plan", "Every week", [el("span", {class: "when" + (p.wd === wd ? " om-amber" : "")}, "Mon Tue Wed Thu Fri Sat Sun".split(" ")[p.wd]), t(p.text), el("span", {class: "om-r om-muted"}, g.week.includes(plus(S.today, p.wd - wd)) ? "done" : p.time)])), g.plan.length ? "" : nothing("Plan your week: mon 17:30 Legs")),
      box("GYM", "Records", g.best.length || "", ...g.best.map(b => el("div", {class: "om-row om-task cells", tabindex: 0, "data-key": "Records\n" + b.lift, "aria-current": b.lift === g.lift && "true", onclick: () => showIn("lift", b.lift), onkeydown: enterRow(() => showIn("lift", b.lift))}, t(b.lift), el("span", {class: "om-r"}, b.kg ? `${fmt(b.kg)} x ${b.reps}` : `x ${b.reps}`), el("span", {class: "om-r n om-muted"}, nice(b.day).split(" ").slice(1).join(" ")))), g.best.length ? "" : nothing("Your best sets show up here.")),
      box("GYM", "Earlier", "", ...g.recent.filter(r => r.day !== g.day).slice(0, 12).map(r => el("div", {class: "om-row om-task cells", tabindex: 0, "data-key": "Earlier\n" + r.day, onclick: () => showIn("gym", r.day), onkeydown: enterRow(() => showIn("gym", r.day))}, t(r.text), el("span", {class: "om-r om-muted"}, nice(r.day)))), g.recent.some(r => r.day !== g.day) ? "" : nothing("Days you trained show up here.")))];
  },
  options: lifeOptions("gym", () => F.gym), key: dayKeys("gym"),
};
const enterRow = go => e => { if (e.key === "Enter" && e.target === e.currentTarget) { e.preventDefault(); e.stopPropagation(); go(); } };

// ---------- covers for books and films
const shade = title => "k" + (1 + [...title].reduce((n, c) => (n * 31 + c.charCodeAt(0)) >>> 0, 7) % 4);
const unitOf = (n, unit) => n === 1 ? unit.replace(/s$/, "") : unit;
const cover = (title, under, poster) => poster ? el("div", {class: "cover poster"}, el("img", {src: poster, alt: "", loading: "lazy"}), el("span", {}, title))
  : el("div", {class: "cover " + shade(title)}, el("span", {}, title), el("small", {}, under));

// ---------- films
const stars = (label, pick) => el("div", {class: "seg", role: "group", "aria-label": label}, ...[1, 2, 3, 4, 5].map(n => small(n, () => pick(n), {"aria-label": `${n} of 5`})));
// Letterboxd: looked at when the page opens, and every half hour while it stays open.
const LB = {busy: false, at: 0, said: "", failed: ""};
async function boxdRun(name, ...args) {
  if (LB.busy) return;
  Object.assign(LB, {busy: true, failed: ""});
  if (page === "film" && !editing) draw();
  try {
    const said = await call(name, ...args);
    if (said) { LB.said = said; if (name !== "boxd_sync" || !said.startsWith("No new")) say(said, false, name === "boxd_import"); }
    LB.at = Date.now();
  } catch (e) { LB.failed = e.message; LB.at = Date.now(); }
  LB.busy = false;
  await refresh();
  if (page === "film" && !editing) draw();
}
const boxdLook = () => { if (S?.letterboxd && page === "film" && Date.now() - LB.at > 18e5) boxdRun("boxd_sync"); };
setInterval(boxdLook, 6e4);
function boxdForm(k) {
  const name = el("input", {value: S.letterboxd, placeholder: "yourname", spellcheck: "false", autocapitalize: "off"}), note = el("p", {class: "bad", role: "alert"});
  return opened(el("form", {class: "edit", "data-key": k, onkeydown: escapes, onsubmit: saver(note, async () => { note.textContent = "Looking on Letterboxd…"; const r = await call("boxd_link", name.value); Object.assign(LB, {at: Date.now(), failed: "", said: r}); return r; })},
    el("label", {class: "om-field"}, "Your Letterboxd name", name), el("p", {class: "om-muted"}, "The last part of your profile's address: letterboxd.com/yourname. No password is needed."), note,
    el("div", {class: "om-wrap"}, el("button", {class: "om-btn p"}, "Connect"), small("Cancel", closeEdit, {type: "button"}))), name);
}
function boxdPanel() {
  const user = S.letterboxd, unsent = V.films.unsent, busy = {disabled: LB.busy};
  return box("FILM", "Letterboxd", user || "not connected",
    LB.failed ? el("p", {class: "none late", role: "alert"}, LB.failed) : nothing(LB.busy ? "Looking on Letterboxd…" : user ? `${LB.said || "Your new diary entries come in by themselves"}.`.replace(/\.\.$/, ".") : "Connect your profile and the films you log there show up here, with their posters."),
    el("div", {class: "om-wrap pad"}, user ? small("Look now", () => boxdRun("boxd_sync"), {class: "om-btn p", ...busy}) : "",
      ownForm({kind: "boxd", file: FILM_NOTE, line: 0}, "Letterboxd", open => small(user ? "Change name" : "Connect", open, {class: user ? "om-btn" : "om-btn p", ...busy}), boxdForm),
      user ? small("Disconnect", () => boxdRun("boxd_link", ""), busy) : "", small("Import full history", () => boxdRun("boxd_import"), {title: "From the .zip that Letterboxd makes under Settings, Data, Export your data", ...busy}),
      user && unsent ? small(`Send ${unsent} film${unsent > 1 ? "s" : ""}`, () => boxdRun("boxd_export"), {title: "Makes a file for Letterboxd's import page", ...busy}) : ""),
    el("footer", {}, "Full history: on letterboxd.com, Settings, Data, Export your data. Then choose that .zip here."));
}
const FILM_NOTE = "Films.md";
PAGES.film = {
  hint: "A film you saw: Ikiru 1952 4.5", label: "Add a film you saw, or one to watch",
  keys: [["/", "add"], ["Enter", "edit"], ["Del", "delete"]],
  value: () => V?.films.watch.length ? `${V.films.watch.length} to watch` : "films",
  draw() {
    const {seen, watch} = V.films, year = S.today.slice(0, 4), these = seen.filter(f => f.day.startsWith(year)), pick = watch[F.tonight % Math.max(1, watch.length)];
    const counts = [5, 4, 3, 2, 1].map(n => seen.filter(f => f.rating && Math.max(1, Math.floor(f.rating)) === n).length), most = Math.max(...counts, 1);
    const ref = f => ({file: f.file, line: f.line, raw: f.raw});
    return [grid("1fr", box("FILM", "Diary", `${these.length} film${these.length === 1 ? "" : "s"} in ${year}`, seen.length ? el("div", {class: "shelf"}, ...seen.slice(0, F.films || 24).map(f => lineRow(f, "film", "Diary", [cover(f.title, f.year, f.poster), rated(f.rating), el("div", {class: "om-muted"}, nice(f.day))], {class: "om-task item"}))) : nothing("Type a film you saw at the top, with its year and your rating out of 5."),
        seen.length > (F.films || 24) ? el("button", {class: "earlier", onclick: () => { F.films = (F.films || 24) + 48; draw(); }}, "Older films") : "")),
    grid("1.2fr 1fr 1fr",
      box("FILM", "Watchlist", watch.length || "", ...watch.slice(0, F.watch || 12).map(f => lineRow(f, "watch", "Watchlist", [t(f.title), el("span", {class: "om-r om-muted"}, [f.year, f.min && `${f.min} min`].filter(Boolean).join(", "))])),
        watch.length > (F.watch || 12) ? el("button", {class: "earlier", onclick: () => { F.watch = Infinity; draw(); }}, `Show all ${watch.length}`) : "", watch.length ? "" : nothing("Type a film without a rating to keep it for later.")),
      box("FILM", "Tonight", watch.length > 1 ? "from your list" : "", pick ? el("div", {class: "om-body tonight"}, el("span", {class: "om-big"}, pick.title), el("span", {class: "om-muted"}, [pick.year, pick.min && `${pick.min} min`].filter(Boolean).join(", ")),
        el("div", {class: "om-wrap"}, small("Watched it", () => act("saw", ref(pick), null), {class: "om-btn p"}), watch.length > 1 ? small("Pick another", () => { let n; do n = Math.floor(Math.random() * watch.length); while (n === F.tonight % watch.length); F.tonight = n; draw(); }) : ""),
        el("div", {class: "om-wrap"}, el("span", {class: "om-muted"}, "Watched, rated"), stars("Watched it, rated", n => act("saw", ref(pick), n)))) : nothing("Films from your watchlist are proposed here.")),
      box("FILM", "How you rate", "", ...counts.map((n, i) => gauge(`${5 - i} of 5`, n, most, n)))),
    grid("1fr", boxdPanel())];
  },
  options: lifeOptions("film"), enter: boxdLook,
};

// ---------- books
function bookForm(b, k) {
  const author = el("input", {value: b.author, spellcheck: "false"}), pages = el("input", {value: b.pages || "", inputmode: "numeric"}), rating = el("input", {value: b.rating || "", placeholder: "0.5 to 5"}), note = el("p", {class: "bad", role: "alert"});
  let status = b.status;
  const pick = ["want to read", "reading", "read"].map(s => small(s[0].toUpperCase() + s.slice(1), () => { status = s; pick.forEach((x, i) => x.setAttribute("aria-pressed", String(["want to read", "reading", "read"][i] === s))); }, {type: "button", "aria-pressed": String(s === status)}));
  return opened(el("form", {class: "edit", "data-key": k, onkeydown: escapes, onsubmit: saver(note, () => call("set_book", b.file, author.value, pages.value, status, rating.value))},
    el("label", {class: "om-field"}, "Author", author), el("div", {class: "three two2"}, el("label", {class: "om-field"}, "Pages", pages), el("label", {class: "om-field"}, "Rating", rating)), el("div", {class: "seg"}, ...pick), note,
    el("div", {class: "om-wrap"}, el("button", {class: "om-btn p"}, "Save"), small("Cancel", closeEdit, {type: "button"}))), author);
}
const openBook = () => V.books.find(b => b.file === F.book) || V.books[0];
PAGES.book = {
  hint: "Pages, or a book: Gilead by Marilynne Robinson 247", label: "Add pages, a highlight or a book",
  keys: [["/", "pages or a book"], ["Enter", "open"]],
  value: () => { const b = V?.books.find(x => x.status === "reading"); return b ? b.today ? `${b.today} page${b.today > 1 ? "s" : ""}` : b.at ? `at p. ${b.at}` : b.title.slice(0, 12) : "reading"; },
  draw() {
    const b = openBook(), year = S.today.slice(0, 4), done = V.books.filter(x => x.finished.startsWith(year)).length;
    if (!b) return [grid("1fr", box("BOOK", "Shelf", "", nothing("Type a book at the top: Gilead by Marilynne Robinson 247")))];
    const item = {kind: "book", file: b.file, line: 0};
    return [grid("1fr 1.4fr",
      box("BOOK", b.title, b.author, ...(b.status === "read" ? [el("div", {class: "stats"}, big(b.rating || "–", "of 5"), b.pages ? big(b.pages, "pages") : ""), el("div", {class: "om-wrap pad"}, el("span", {class: "om-muted"}, "Rate it"), stars("Rate it", n => act("set_book", b.file, b.author, b.pages || "", "read", n)))]
        : [el("div", {class: "stats"}, big(b.at || 0, b.pages ? `of ${b.pages} pages` : "pages read"), b.left ? big(b.left, `day${b.left > 1 ? "s" : ""} left at ${b.pace} a day`) : ""), b.pages ? gauge("Read", b.at, b.pages, `${Math.round(100 * b.at / b.pages)}%`) : "", b.today ? el("p", {class: "none"}, `${b.today} pages today`) : ""]),
        el("div", {class: "om-wrap pad"}, b.status === "read" ? "" : small("Log pages", () => fillIn(b.title + " " + (b.at || "")), {class: "om-btn p"}), small("Highlight", () => fillIn(`${b.title} p. ${b.at || 1} `)),
          ownForm(item, "Book", open => small("Edit", open), k => bookForm(b, k)), small("Open note", () => call("open_note", b.file).catch(e => say(e.message, true)))), el("footer", {}, b.file)),
      box("BOOK", "Your highlights", b.quotes.length || "", ...b.quotes.map(q => lineRow(q, "quote", "Highlights", [t(q.text), el("span", {class: "om-r om-muted"}, `p. ${q.page}`)])), b.quotes.length ? "" : nothing("Type a page and the words: p. 141 number our days"))),
    grid("1fr", box("BOOK", "Shelf", `${done} read in ${year}`, el("div", {class: "shelf"}, ...V.books.map(x => el("div", {class: "om-task item", tabindex: 0, "data-key": "Shelf\n" + x.file, "aria-current": x === b && "true", onclick: () => { showIn("book", x.file); $("main").scrollTop = 0; }, onkeydown: enterRow(() => showIn("book", x.file))},
      cover(x.title, x.author), x.status === "read" ? rated(x.rating) : el("span", {}, x.status === "reading" ? "Reading" : "Want to read"), el("div", {class: "om-muted"}, x.status === "read" ? x.finished ? nice(x.finished) : "read" : x.pages ? x.at ? `p. ${x.at} of ${x.pages}` : `${x.pages} pages` : ""))))))];
  },
  options: lifeOptions("book", () => null, () => openBook()?.file || null),
  land() {},
};

// ---------- habits
// A year of days, a column per week. value(day) is 0 to 1; words(day) says what it was.
function yearMap(year, name, value, words, pick) {
  const first = `${year}-01-01`, pad = (at(first).getDay() + 6) % 7, out = el("output", {class: "om-muted"}, pick ? words(F.heat) : "Point at a day to read it."), days = [];
  for (let d = first; d <= `${year}-12-31`; d = plus(d, 1)) {
    const v = d > S.today ? 0 : value(d);
    days.push(el("i", {class: (v ? "abcd"[Math.min(3, Math.ceil(v * 4) - 1)] : "") + (d > S.today ? " later" : "") + (d === (pick ? F.heat : S.today) ? " t" : ""), "data-day": d}));
  }
  const map = el("div", {class: "heat", role: "img", "aria-label": `${name} in ${year}`, onpointerover: e => { if (e.target.dataset.day) out.textContent = words(e.target.dataset.day); }, onclick: e => { const d = e.target.dataset.day; if (pick && d && d <= S.today) pick(d); }},
    ...Array.from({length: pad}, () => el("i", {class: "x"})), ...days);
  if (pick) map.classList.add("picks");
  return el("div", {class: "om-body year"}, el("div", {class: "months"}, ...MON.map(m => el("span", {}, m))), map, out);
}
const doneShare = (h, d) => { const v = h.days[d] || 0; return h.goal ? Math.min(1, v / h.goal) : v ? 1 : 0; };
const didOn = d => V.habits.filter(h => doneShare(h, d) >= 1).length;
const allHabits = (year, pick) => yearMap(year, "All habits", d => V.habits.reduce((n, h) => n + doneShare(h, d), 0) / Math.max(1, V.habits.length), d => `${nice(d)}: ${didOn(d)} of ${V.habits.length}`, pick);
function streakOf(h) {
  let d = doneShare(h, S.today) >= 1 ? S.today : plus(S.today, -1), n = 0;
  while (doneShare(h, d) >= 1) { n++; d = plus(d, -1); }
  return n;
}
function habitRow(h, d, where, change = true) {
  const done = doneShare(h, d) >= 1, v = h.days[d], toggle = e => {
    e?.stopPropagation(); e?.preventDefault();
    if (h.from) return go(h.from.toLowerCase());
    if (h.goal && !v) return fillInHeat(h.name + " ");
    act("tick", h.name, d, v ? null : 1);
  };
  const cells = [el("input", {type: "checkbox", tabindex: -1, checked: done, "aria-label": `Done: ${h.name}`, onclick: toggle}), t(h.name), el("span", {class: "om-r om-muted"}, [h.goal ? `${fmt(v || 0)} / ${fmt(h.goal)} ${h.unit}`.trim() : "", h.from && `from ${h.from}`, streakOf(h) > 1 && `${streakOf(h)} days in a row`].filter(Boolean).join(", "))];
  const r = change ? lineRow(h, "habit", where, cells) : el("div", {class: "om-row om-task cells", tabindex: 0, "data-key": where + "\n" + h.name, onclick: toggle}, ...cells);
  if (r.tagName === "DIV") { const old = r.onkeydown; r.onkeydown = e => { if (e.key === " " && e.target === r) toggle(e); else old?.(e); }; }
  return r;
}
const fillInHeat = async words => { if (page !== "heat") await go("heat"); fillIn(words); };
PAGES.heat = {
  hint: "Mark a habit, or a new one: Sleep 8 h", label: "Mark or add a habit",
  keys: [["/", "add"], ["← →", "day"], ["Space", "tick"], ["Enter", "edit"]],
  value: () => V ? V.habits.length ? `${didOn(S.today)} of ${V.habits.length}` : "habits" : "habits",
  draw() {
    const y = F.year, now = +S.today.slice(0, 4), turnYear = n => { F.year += n; draw(); };
    const own = V.habits.filter(h => !h.from), top = m => { const v = Object.values(m.days).sort((a, b) => a - b); return v[Math.floor(v.length * .9)] || 1; };
    const maps = [...own.map(h => box("HEAT", h.name, "", yearMap(y, h.name, d => doneShare(h, d), d => `${nice(d)}: ${h.goal ? `${fmt(h.days[d] || 0)} ${h.unit}` : h.days[d] ? "done" : "not done"}`))),
      ...V.maps.map(m => { const max = top(m), sum = Object.entries(m.days).filter(([d]) => d.startsWith(y)).reduce((n, [, v]) => n + v, 0); return box("HEAT", m.name, `${fmt(sum)} ${unitOf(sum, m.unit)}`, yearMap(y, m.name, d => (m.days[d] || 0) / max, d => `${nice(d)}: ${fmt(m.days[d] || 0)} ${unitOf(m.days[d], m.unit)}`)); })];
    return [grid("1fr", box("HEAT", "All habits", el("span", {class: "seg daynav"}, small("‹", () => turnYear(-1), {"aria-label": "Year before"}), small(y, () => { F.year = now; draw(); }), small("›", () => turnYear(1), {"aria-label": "Next year", disabled: y >= now})),
        allHabits(y, d => { F.heat = d; draw(); }))),
      grid("1fr", box("HEAT", "Habits", dayNav("heat"), ...V.habits.map(h => habitRow(h, F.heat, "Habits")), V.habits.length ? "" : nothing("Type a habit at the top: Sleep 8 h, or No sugar"))),
      ...(maps.length ? [grid("1fr 1fr", ...maps)] : [])];
  },
  options: lifeOptions("heat", () => F.heat), key: dayKeys("heat"),
};
