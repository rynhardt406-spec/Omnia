"use strict";
// Everything today, on one screen.
let verseToday = null;
async function loadVerse() {
  try { const v = await call("verse"); v.on = S?.today; if (JSON.stringify(v) !== JSON.stringify(verseToday)) { verseToday = v; if (page === "day" && S) draw(); } } catch (e) { say(e.message, true); }
}
function dayPlan() {
  const now = new Date(), clockNow = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}`, wd = (at(S.today).getDay() + 6) % 7, dinner = V.food.day === S.today && V.food.week.find(d => d.day === S.today)?.dinner;
  const items = [...[...E.today, ...(G?.today || [])].map(e => ({time: starts(e, S.today) || "", stop: e.end === S.today ? e.stop || "" : "", text: e.text, page: "cal"})),
    ...V.gym.plan.filter(p => p.wd === wd).map(p => ({time: p.time, text: p.text, code: "GYM", page: "gym"})), ...(dinner ? [{time: "", text: dinner.text + (dinner.min ? `, ${dinner.min} min` : ""), code: "Dinner", page: "food"}] : [])]
    .sort((a, b) => a.time < b.time ? -1 : a.time > b.time ? 1 : 0);
  return [items.length, items.map((x, i) => el("div", {class: "om-row om-task cells" + (x.time && (x.stop || x.time) < clockNow ? " past" : ""), tabindex: 0, "data-key": `Agenda\n${i}`, onclick: () => go(x.page), onkeydown: enterRow(() => go(x.page))},
    el("span", {class: "when om-amber"}, x.time || (x.code ? "" : "all day")), t(x.text), x.code ? el("span", {class: "om-r om-muted"}, x.code) : x.stop ? el("span", {class: "om-r om-muted"}, `until ${x.stop}`) : ""))];
}
PAGES.day = {
  hint: "Write a task, then a day: Call Sam fri", label: "Add a task",
  keys: [["/", "add a task"], ["Space", "tick"], ["Enter", "open"]],
  value: () => { const n = S.tasks.filter(x => !x.done && x.due && x.due <= S.today).length; return n ? `${n} to do` : "home"; },
  draw() {
    const g = sort(S.tasks), [n, list] = dayPlan(), v = verseToday, f = V.food, b = V.books.find(x => x.status === "reading"), soon = g.week.slice(0, 5);
    return [grid("1.1fr 1fr 1fr",
      box("TASK", "Tasks", `${g.today.filter(x => !x.done).length} left`, ...g.today.map(x => row(x, "Today")), g.today.length ? "" : nothing("Nothing for today."), soon.length ? el("div", {class: "om-row sub"}, "Coming up") : "", ...soon.map(x => row(x, "Next 7 days"))),
      box("CAL", "Today", n || "", ...list, n ? "" : nothing("Nothing planned today.")),
      el("div", {class: "stack"},
        box("WORD", v?.ref || "Verse for today", "today", v?.text ? el("button", {class: "verseday", title: "Open it", onclick: async () => { await go("word"); goTo(v); }}, v.text) : nothing("Add a Bible on the WORD page.")),
        box("FOOD", "Eaten", f.day === S.today ? `${fmt(Math.max(0, f.goal.kcal - f.kcal))} left` : "", ...(f.day === S.today ? foodMeters(f) : [nothing("Open FOOD to see today.")])),
        b ? box("BOOK", b.title, b.today ? `${b.today} pages today` : "", b.pages ? gauge("Read", b.at, b.pages, `${b.at} / ${b.pages}`) : nothing(`At page ${b.at}`)) : "")),
      grid("1.6fr 1fr", box("HEAT", "Habits this year", `${didOn(S.today)} of ${V.habits.length} today`, allHabits(+S.today.slice(0, 4))),
        box("HEAT", "Today", "", ...V.habits.map(h => habitRow(h, S.today, "Habits today", false)), V.habits.length ? "" : nothing("Add habits on the HEAT page.")))];
  },
  load() { if (S && verseToday?.on !== S.today) loadVerse(); },
  enter() { if (F.food !== S.today) showIn("food", S.today); loadVerse(); pull(); },
  options: typed => PAGES.task.options(typed),
};
