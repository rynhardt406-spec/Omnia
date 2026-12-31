"""Food, training, films, books and habits: one line per thing, in plain notes.

    Food.md       - 2026-12-29 Oats and milk, 430 kcal, 18 g protein
                  - 2026-12-29 Water, 3 cups
                  Goals: 2300 kcal, 140 g protein, 8 cups
    Dinners.md    - 2026-12-29 Lentil soup, 40 min
    Shopping.md   - [ ] Oats                          (a task list like any other)
    Gym.md        - 2026-12-29 Squat 100 kg x 5 x 3   (weight, reps, sets)
                  - 2026-12-29 Run, 5 km, 28 min
                  - Mon 17:30 Legs                    (the plan for every week)
    Films.md      - 2026-12-26 Perfect Days (2023), 4.5
                  - Tokyo Story (1953), 136 min       (no day: still to watch)
    Books/x.md    one note per book
    Habits.md     - Sleep, 8 h                        (a habit, here with a goal)
                  - 2026-12-29 Sleep 7.5              (done, or how much)

Lines Omnia does not know are left alone. Every change is one line, and can be undone.
"""
import datetime as dt
import re

from .journal import parse_past, shown, written
from .tasks import DAYS, TaskError, valid_date

DATE = r"(\d{4}-\d\d-\d\d)"
NUM = r"\d+(?:[.,]\d+)?"
FOOD = re.compile(rf"- {DATE} (.+?)(?:, (\d+) kcal)?(?:, ({NUM}) g(?: protein)?)?\s*")
WATER = re.compile(rf"- {DATE} Water, (\d+) cups?\s*", re.I)
GOALS = re.compile(rf"Goals: (\d+) kcal, (\d+) g protein, (\d+) cups\s*", re.I)
DINNER = re.compile(rf"- {DATE} (.+?)(?:, (\d+) min)?\s*")
LIFT = re.compile(rf"- {DATE} (.+?) (?:({NUM}) kg )?x (\d+)(?: x (\d+))?\s*")
SPORT = re.compile(rf"- {DATE} (.+?)\s*")
PLAN = re.compile(r"- (Mon|Tue|Wed|Thu|Fri|Sat|Sun)(?: (\d\d:\d\d))? (.+?)\s*")
SEEN = re.compile(rf"- {DATE} (.+?)(?: \((\d{{4}})\))?(?:, ({NUM}))?\s*")
WATCH = re.compile(r"- (?!\[)(?!\d{4}-\d\d-\d\d )(.+?)(?: \((\d{4})\))?(?:, (\d+) min)?\s*")
DONE = re.compile(rf"- {DATE} (.+?)\s*")
HABIT = re.compile(rf"- (?!\[)(?!\d{{4}}-)(.+?)(?:, from (WORD|LOG|GYM|BOOK|TASK))?(?:, ({NUM})(?: ([^\d,]+?))?)?\s*")
PAGES = re.compile(rf"- {DATE} to page (\d+)\s*")
QUOTE = re.compile(r"- p\. (\d+) (.+?)\s*")
DATED = re.compile(rf"- {DATE} ")
FIELD = re.compile(r"(Author|Pages|Status|Rating|Finished): *(.*?)\s*")
STATUS = ["reading", "want to read", "read"]
FRESH = {"Habits.md": ["- Read the Bible, from WORD", "- Train, from GYM", "- Write, from LOG"]}
GOAL = {"kcal": 2300, "protein": 140, "cups": 8}
TIME = r"(?:[01]?\d|2[0-3])[:h][0-5]\d"
WEEKDAY = r"(mon|tue|wed|thu|fri|sat|sun)[a-z]*"


def num(s):
    """'7,5' -> 7.5, and 100.0 -> 100."""
    v = float(str(s).replace(",", "."))
    return int(v) if v == int(v) else v


def clean(s):
    return re.sub(r"\s+", " ", s).strip()


def typed_day(s, today):
    """Split 'Squat 100x5 yesterday' -> (words, day or None). A bare weekday needs 'on' or 'last'."""
    m = re.search(r"\s+(?:on )?(today|yesterday|\d{1,3} (?:days?|weeks?) ago|(?<=on )[a-z]+|last [a-z]+|\d{1,2} [a-z]{3,9}(?: \d{4})?|\d{4}-\d\d-\d\d)$", s, re.I)
    d = parse_past(m[1], today) if m else None
    return (s[:m.start()].strip(), d.isoformat()) if d and d <= today and s[:m.start()].strip() else (s, None)


def a_rating(s):
    v = num(s)
    return v if 0.5 <= v <= 5 and v * 2 == int(v * 2) else None


# ---------- typed words -> a line, without the "- date " in front

def food_line(s):
    s = clean(s)
    m = re.fullmatch(rf"(.+?),? (\d+) ?(?:kcal|cal)(?:,? ({NUM}) ?g?(?: protein)?)?", s, re.I) or re.fullmatch(rf"(.+?),? (\d{{2,5}})(?:,? ({NUM}) ?g?(?: protein)?)?", s, re.I)
    if not m:
        only = re.fullmatch(rf"(.+?),? ({NUM}) ?g(?: protein)?", s, re.I)
        return f"{only[1]}, {num(only[2])} g protein" if only else s.rstrip(",")
    return f"{m[1].rstrip(',')}, {int(m[2])} kcal" + (f", {num(m[3])} g protein" if m[3] else "")


def gym_line(s, names=()):
    """'squat 100x5x3', 'squat 100 5', 'pull-ups x 10' or 'Run, 5 km, 28 min'."""
    s = clean(s)
    m = (re.fullmatch(r"(.*[^\W\d]\)?(?<!\dkg)(?<!\d kg))()? ?[x×*] ?(\d+)(?: ?[x×*] ?(\d+))?", s, re.I)
         or re.fullmatch(rf"(.+?),? ({NUM}) ?(?:kg)? ?[x×*] ?(\d+)(?: ?[x×*] ?(\d+))?", s, re.I)
         or re.fullmatch(rf"(.+?),? ({NUM}) ?(?:kg)? (\d+)(?: (\d+))?", s, re.I))
    if not m or not re.search(r"[^\W\d]", m[1]):
        return s[:1].upper() + s[1:]
    name = clean(m[1]).rstrip(",")
    name = next((n for n in names if n.lower() == name.lower()), name[0].upper() + name[1:])
    sets = int(m[4] or 1)
    return f"{name}{f' {num(m[2])} kg' if m[2] else ''} x {int(m[3])}" + (f" x {sets}" if sets > 1 else "")


def film_line(s, seen):
    """'Perfect Days 2023 4.5' as seen, 'Tokyo Story 1953 136 min' as one to watch."""
    s, rate, mins = clean(s), None, None
    if seen and (m := re.search(r",? (\d(?:[.,]5|[.,]0)?)(?:/5)?$", s)) and a_rating(m[1]):
        s, rate = s[:m.start()], a_rating(m[1])
    if m := re.search(r",? (\d{1,3}) ?min(?:utes)?$", s, re.I):
        s, mins = s[:m.start()], int(m[1])
    if (m := re.search(r",? \(?((?:18|19|20)\d\d)\)?$", s)) and int(m[1]) <= dt.date.today().year + 5:
        s = f"{s[:m.start()]} ({m[1]})"
    return s + (f", {rate}" if rate else f", {mins} min" if mins and not seen else "")


class Life:
    def __init__(self, store, word, journal):
        self.store, self.word, self.journal = store, word, journal

    # ----- notes
    def lines(self, file):
        path = self.store.folder / file
        try:
            return shown(self.store.peek(path)).split("\n") if path.exists() else FRESH.get(file, [])
        except (OSError, UnicodeDecodeError):  # state() already says which note it is
            return []

    def read(self, path):
        try:
            return self.store.read(path)
        except (OSError, UnicodeDecodeError):
            raise TaskError(f"{path.name} cannot be read, so nothing was changed.")

    def rows(self, file, rx):
        for i, raw in enumerate(self.lines(file)):
            if (m := rx.fullmatch(raw)) and (not DATED.match(raw) or valid_date(m[1])):
                yield {"file": file, "line": i, "raw": raw}, m

    def put(self, file, line, label):
        """Add a line at the end of a note, making the note if need be."""
        path = self.store.path(file)
        try:
            raw = self.store.read(path) if path.exists() else None
        except (OSError, UnicodeDecodeError):
            raise TaskError(f"{file} cannot be read, so nothing was added.")
        text = shown(raw) if raw is not None else "\n".join([f"# {path.stem}", "", *FRESH.get(file, [])])
        if self.store.folder.is_dir():
            path.parent.mkdir(exist_ok=True)
        self.store.write(path, raw, written((text.rstrip("\n") + "\n" if text.strip() else "") + ("\n" if len(text.strip().split("\n")) == 1 and text.startswith("# ") else "") + line, raw), label)
        return label

    def swap(self, ref, line, label):
        """Put a line in place of another, or take it out."""
        if not self.store.path(ref["file"]).exists() and ref["raw"] in FRESH.get(ref["file"], []):
            self._found(ref["file"])
        path, text, lines, i = self.store.locate(ref["file"], ref["line"], ref["raw"])
        if line == lines[i]:
            return "Nothing changed"
        lines[i:i + 1] = [] if line is None else [line]
        self.store.write(path, text, "\n".join(lines), label)
        return label

    def _found(self, file):
        self.store.write(self.store.path(file), None, "\n".join([f"# {file[:-3]}", "", *FRESH[file]]) + "\n", None)

    def today(self):
        return self.store.today()

    def day(self, s):
        if not valid_date(s) or s > self.today().isoformat():
            raise TaskError("That day is still to come.")
        return s

    def remove(self, ref):
        what = re.sub(rf"^- (?:{DATE} )?", "", ref["raw"])
        return self.swap(ref, None, f"Deleted “{what}”")

    def change(self, kind, ref, text, day):
        """Save what was typed over a line. day is None for lines without one."""
        text = clean(text)
        if not text:
            raise TaskError("Write something first, or use Delete.")
        if day is not None:
            d = parse_past(day, self.today()) if clean(day) else None
            if not d or d > self.today() and kind != "dinner":
                raise TaskError(f"“{day}” is not a day I know. Try yesterday or 24 dec.")
            day = d.isoformat()
        new = {"food": food_line, "dinner": self.dinner_line, "gym": lambda s: gym_line(s, self.lifts()), "film": lambda s: film_line(s, True),
               "watch": lambda s: film_line(s, False), "habit": self.habit_line, "plan": self.plan_line}.get(kind, clean)(text)
        rx = {"watch": WATCH, "habit": HABIT, "plan": PLAN}.get(kind)
        line = f"- {day} {new}" if day else f"- {new}"
        if rx and not rx.fullmatch(line):
            raise TaskError("Omnia would not understand that line.")
        old = HABIT.fullmatch(ref["raw"]) if kind == "habit" else None
        label = self.swap(ref, line, f"Changed “{new}”")
        if old and (name := HABIT.fullmatch(line)[1]) != old[1] and label != "Nothing changed":
            self._rename(old[1], name, ref["raw"], line, label)
        return label

    def _rename(self, old, new, raw, line, label):
        """A habit's days go along with its new name, in the same step back."""
        path, before, _, _ = self.store.undo_stack[-1]
        text = self.store.read(path)
        after = re.sub(rf"(?m)^(- {DATE} ){re.escape(old)}(?=\s*$| {NUM}\s*$)", lambda m: m[1] + new, text)
        if after != text:
            self.store.write(path, text, after, None)
            self.store.undo_stack[-1] = path, before, after, label

    # ----- food
    def food(self, day):
        rows, cups, meals = [], None, {}
        for ref, m in self.rows("Food.md", FOOD):
            if w := WATER.fullmatch(ref["raw"]):
                if w[1] == day:
                    cups = {**ref, "cups": int(w[2])}
            elif m[1] == day:
                rows.append({**ref, "day": day, "text": m[2], "kcal": int(m[3] or 0), "protein": num(m[4] or 0), "typed": ref["raw"][13:].strip()})
        goal = next(({"kcal": int(m[1]), "protein": int(m[2]), "cups": int(m[3])} for _, m in self.rows("Food.md", GOALS)), GOAL)
        monday = dt.date.fromisoformat(day) - dt.timedelta(dt.date.fromisoformat(day).weekday())
        week = {(monday + dt.timedelta(i)).isoformat(): None for i in range(7)}
        for ref, m in self.rows("Dinners.md", DINNER):
            if m[1] in week:
                week[m[1]] = {**ref, "day": m[1], "text": m[2], "min": int(m[3] or 0), "typed": ref["raw"][13:].strip()}
        return {"day": day, "rows": rows, "cups": cups["cups"] if cups else 0, "goal": goal,
                "kcal": sum(r["kcal"] for r in rows), "protein": num(round(sum(r["protein"] for r in rows), 1)), "week": [{"day": d, "dinner": x} for d, x in week.items()]}

    def meals(self):
        """What was eaten before, by its words, the latest way it was written."""
        return {m[2].lower(): ref["raw"][13:].strip() for ref, m in self.rows("Food.md", FOOD) if m[3] and not WATER.fullmatch(ref["raw"])}

    def water(self, day, n):
        day = self.day(day)
        ref = next((ref for ref, m in self.rows("Food.md", WATER) if m[1] == day), None)
        n = max(0, min(99, int(n)))
        line, label = f"- {day} Water, {n} cup{'' if n == 1 else 's'}", f"{n} cup{'' if n == 1 else 's'} of water"
        return self.swap(ref, line if n else None, label) if ref else self.put("Food.md", line, label) if n else label

    def goals(self, kcal, protein, cups):
        try:
            v = [int(x) for x in (kcal, protein, cups)]
        except ValueError:
            v = [0]
        if min(v) < 1 or max(v) > 20000:
            raise TaskError("Use whole numbers above zero.")
        line = f"Goals: {v[0]} kcal, {v[1]} g protein, {v[2]} cups"
        ref = next((ref for ref, _ in self.rows("Food.md", GOALS)), None)
        return self.swap(ref, line, "Changed your goals") if ref else self.put("Food.md", line, "Changed your goals")

    @staticmethod
    def dinner_line(s):
        m = re.fullmatch(r"(.+?),? (\d{1,3}) ?min(?:utes)?", clean(s), re.I)
        return f"{m[1].rstrip(',')}, {int(m[2])} min" if m else clean(s)

    def dinner(self, day, text):
        if not valid_date(day):
            raise TaskError("That date does not exist.")
        text = self.dinner_line(text)
        ref = next((ref for ref, m in self.rows("Dinners.md", DINNER) if m[1] == day), None)
        if not text:
            return self.remove(ref) if ref else "Nothing changed"
        line, label = f"- {day} {text}", f"Dinner: {text}"
        return self.swap(ref, line, label) if ref else self.put("Dinners.md", line, label)

    def buy(self, text):
        return self.put("Shopping.md", f"- [ ] {clean(text)}", f"On the shopping list: {clean(text)}")

    def tidy(self):
        """Take the ticked things off the shopping list."""
        path = self.store.path("Shopping.md")
        raw = self.read(path) if path.exists() else ""
        lines = raw.split("\n")
        left = [x for x in lines if not re.match(r"\s*[-*+] \[[xX]\] ", x)]
        if len(left) == len(lines):
            return "Nothing is ticked"
        self.store.write(path, raw, "\n".join(left), "Took the ticked things off the list")
        return "Took the ticked things off the list"

    # ----- training
    def lifts(self):
        return list(dict.fromkeys(m[2] for _, m in self.rows("Gym.md", LIFT)))

    def gym(self, day, lift):
        rows, best, past, days = [], {}, {}, {}
        for ref, m in self.rows("Gym.md", SPORT):
            days.setdefault(m[1], []).append(ref["raw"])
            s = LIFT.fullmatch(ref["raw"])
            if s:
                kg, reps, sets = num(s[3] or 0), int(s[4]), int(s[5] or 1)
                past.setdefault(s[2], []).append((m[1], kg, reps, sets))
            if m[1] == day:
                rows.append({**ref, "day": day, "typed": m[2], "lift": s[2] if s else None, "text": s[2] if s else m[2],
                             **({"kg": kg, "reps": reps, "sets": sets} if s else {})})
        for name, sets in past.items():
            top = max(sets, key=lambda x: (x[1], x[2]))
            best[name] = {"lift": name, "kg": top[1], "reps": top[2], "day": min(x[0] for x in sets if x[1:3] == top[1:3]), "last": max(x[0] for x in sets)}
        for r in rows:
            if r["lift"]:
                before = [x for x in past[r["lift"]] if x[0] < day]
                last = max((x for x in before if x[0] == max(b[0] for b in before)), key=lambda x: (x[1], x[2])) if before else None
                r["was"] = "first time" if not last else "new best" if (r["kg"], r["reps"]) > max(x[1:3] for x in before) else f"last {last[1]} x {last[2]}" if last[1] else f"last x {last[2]}"
        if lift not in past:
            lift = max(best.values(), key=lambda b: b["last"])["lift"] if best else ""
        curve = {}
        for d, kg, reps, _ in past.get(lift, []):
            curve[d] = max(curve.get(d, (0, 0)), (kg, reps))
        plan = sorted(({**ref, "wd": DAYS.index(m[1].lower()), "time": m[2] or "", "text": m[3], "typed": ref["raw"][2:].strip()} for ref, m in self.rows("Gym.md", PLAN)), key=lambda p: (p["wd"], p["time"]))
        t = self.today()
        monday = (t - dt.timedelta(t.weekday())).isoformat()
        return {"day": day, "rows": rows, "volume": num(round(sum(r["kg"] * r["reps"] * r["sets"] for r in rows if r["lift"]), 1)), "best": sorted(best.values(), key=lambda b: b["last"], reverse=True),
                "lift": lift, "curve": [[d, *v] for d, v in sorted(curve.items())], "plan": plan, "week": sorted(d for d in days if monday <= d <= t.isoformat()),
                "recent": [{"day": d, "text": ", ".join(dict.fromkeys(LIFT.fullmatch(x)[2] if LIFT.fullmatch(x) else SPORT.fullmatch(x)[2] for x in days[d]))} for d in sorted(days, reverse=True)[:30]]}

    @staticmethod
    def plan_line(s):
        m = re.fullmatch(rf"{WEEKDAY} (?:({TIME}) )?(.+?)(?: ({TIME}))?", clean(s), re.I)
        if not m or m[2] and m[4]:
            raise TaskError("Write a weekday, a time if you like, and what: mon 17:30 Legs.")
        time = (m[2] or m[4] or "").replace("h", ":")
        return f"{m[1].capitalize()} {time.zfill(5) + ' ' if time else ''}{m[3]}"

    # ----- films
    def films(self):
        seen, watch = [], []
        for ref, m in self.rows("Films.md", SEEN):
            seen.append({**ref, "day": m[1], "title": m[2], "year": m[3] or "", "rating": a_rating(m[4]) if m[4] else None, "typed": ref["raw"][13:].strip()})
        for ref, m in self.rows("Films.md", WATCH):
            watch.append({**ref, "title": m[1], "year": m[2] or "", "min": int(m[3] or 0), "typed": ref["raw"][2:].strip()})
        return {"seen": sorted(seen, key=lambda f: (f["day"], f["line"]), reverse=True), "watch": watch}

    def saw(self, ref, rating):
        """A film from the list was watched today."""
        m = WATCH.fullmatch(ref["raw"])
        if not m:
            raise TaskError("That film is not on your list.")
        line = f"- {self.today()} {m[1]}" + (f" ({m[2]})" if m[2] else "") + (f", {num(rating)}" if rating and a_rating(rating) else "")
        return self.swap(ref, line, f"Watched {m[1]}")

    # ----- books
    def book_note(self, title):
        name = clean(re.sub(r'[\\/:*?"<>|#^\[\]]', " ", title)).strip(". ")[:120]
        if not name:
            raise TaskError("A book needs a title.")
        return f"Books/{name}.md"

    def books(self):
        out = []
        try:
            files = sorted((self.store.folder / "Books").glob("*.md"))
        except OSError:
            files = []
        for p in files:
            f = {"Status": "want to read", "Author": "", "Pages": "", "Rating": "", "Finished": ""}
            log, quotes, file = [], [], f"Books/{p.name}"
            for i, raw in enumerate(self.lines(file)):
                if m := FIELD.fullmatch(raw):
                    f[m[1]] = m[2]
                elif (m := PAGES.fullmatch(raw)) and valid_date(m[1]):
                    log.append((m[1], int(m[2])))
                elif m := QUOTE.fullmatch(raw):
                    quotes.append({"file": file, "line": i, "raw": raw, "page": int(m[1]), "text": m[2], "typed": f"p. {m[1]} {m[2]}"})
            log.sort()
            days, at = {}, 0
            for d, page in log:
                days[d] = days.get(d, 0) + max(0, page - at)
                at = page
            pages = int(f["Pages"]) if f["Pages"].isdecimal() else 0
            t = self.today()
            lately = [n for d, n in days.items() if d > (t - dt.timedelta(14)).isoformat()]
            first = min((d for d in days if d > (t - dt.timedelta(14)).isoformat()), default=None)
            pace = sum(lately) / ((t - dt.date.fromisoformat(first)).days + 1) if first else 0
            rate = re.fullmatch(NUM, f["Rating"])
            out.append({"file": file, "title": p.stem, "author": f["Author"], "pages": pages, "status": f["Status"] if f["Status"] in STATUS else "want to read", "rating": a_rating(f["Rating"]) if rate else None,
                        "finished": valid_date(f["Finished"]) or "", "at": at, "days": days, "quotes": sorted(quotes, key=lambda q: q["page"]), "last": log[-1][0] if log else "",
                        "today": days.get(t.isoformat(), 0), "pace": round(pace), "left": -(-(pages - at) // max(1, round(pace))) if pace and pages > at else 0})
        order = {s: i for i, s in enumerate(STATUS)}
        out.sort(key=lambda b: (b["last"] or b["finished"], b["title"]), reverse=True)
        return sorted(out, key=lambda b: order[b["status"]])

    def add_book(self, title, author, pages, status):
        file = self.book_note(title)
        path = self.store.path(file)
        if path.exists() or any(p.name.lower() == path.name.lower() for p in path.parent.glob("*.md")):
            raise TaskError(f"{path.stem} is already on your shelf.")
        path.parent.mkdir(exist_ok=True) if self.store.folder.is_dir() else None
        label = f"Added {path.stem}"
        self.store.write(path, None, f"# {path.stem}\n\nAuthor: {clean(author)}\nPages: {pages or ''}\nStatus: {status if status in STATUS else STATUS[0]}\nRating:\n\n## Pages read\n\n## Highlights\n", label)
        return label

    def _book(self, file, change, label):
        path = self.store.path(file)
        if not file.startswith("Books/") or not path.exists():
            raise TaskError("That book is no longer on your shelf.")
        raw = self.read(path)
        lines = change(shown(raw).split("\n"))
        text = written("\n".join(lines), raw)
        if text == raw:
            return "Nothing changed"
        self.store.write(path, raw, text, label)
        return label

    @staticmethod
    def _under(lines, heading, line):
        """Add a line at the end of a section."""
        if heading not in lines:
            return [*lines, "", heading, "", line]
        at = end = lines.index(heading) + 1
        while end < len(lines) and not re.match(r"#{1,2} ", lines[end]):
            end += 1
        last = max((i for i in range(at, end) if lines[i].strip()), default=None)
        return [*lines[:at], "", line, "", *lines[end:]] if last is None else [*lines[:last + 1], line, *lines[last + 1:]]

    @staticmethod
    def _fields(lines, new):
        for k, v in new.items():
            at = next((i for i, x in enumerate(lines) if (m := FIELD.fullmatch(x)) and m[1] == k), None)
            if at is not None:
                lines[at] = f"{k}: {v}".rstrip()
            elif v:
                here = max((i for i, x in enumerate(lines) if FIELD.fullmatch(x)), default=0)
                lines = [*lines[:here + 1], *([""] if here == 0 else []), f"{k}: {v}", *lines[here + 1:]]
        return lines

    def set_book(self, file, author, pages, status, rating):
        pages, rating = clean(str(pages)), clean(str(rating or ""))
        if pages and not pages.isdecimal():
            raise TaskError("Pages has to be a whole number.")
        if rating and not (re.fullmatch(NUM, rating) and a_rating(rating)):
            raise TaskError("A rating goes from 0.5 to 5, in halves.")
        if status not in STATUS:
            raise TaskError("Choose reading, want to read or read.")
        new = {"Author": clean(author), "Pages": pages, "Status": status, "Rating": num(rating) if rating else ""}

        def change(lines):
            was = {m[1]: m[2] for x in lines if (m := FIELD.fullmatch(x))}
            if status == "read" and was.get("Status") != "read":
                new["Finished"] = self.today().isoformat()
            elif status != "read" and was.get("Finished"):
                new["Finished"] = ""
            return self._fields(lines, new)
        return self._book(file, change, f"Changed {file[6:-3]}")

    def read_to(self, file, page, day):
        """Reached a page. The last page finishes the book."""
        day, page = self.day(day), int(page)
        book = next((b for b in self.books() if b["file"] == file), None)
        if not book or page < 1 or book["pages"] and page > book["pages"]:
            raise TaskError(f"{book['title']} has {book['pages']} pages." if book else "That book is no longer on your shelf.")
        done = book["pages"] == page

        def change(lines):
            lines = [x for x in lines if not ((m := PAGES.fullmatch(x)) and m[1] == day)]
            lines = self._under(lines, "## Pages read", f"- {day} to page {page}")
            return self._fields(lines, {"Status": "read", "Finished": day} if done else {"Status": "reading"})
        return self._book(file, change, f"Finished {book['title']}" if done else f"{book['title']}, page {page}")

    def quote(self, file, page, text):
        return self._book(file, lambda ls: self._under(ls, "## Highlights", f"- p. {int(page)} {clean(text)}"), f"Kept a highlight from page {int(page)}")

    # ----- habits
    @staticmethod
    def habit_line(s):
        m = re.fullmatch(rf"(.+?)(,? from (?:WORD|LOG|GYM|BOOK|TASK))?(?:,? ({NUM}) ?([^\d,\s][^\d,]*)?)?", clean(s), re.I)
        src = f", from {m[2].split()[-1].upper()}" if m[2] else ""
        return f"{m[1].rstrip(',')}{src}" + (f", {num(m[3])}{' ' + m[4] if m[4] else ''}" if m[3] else "")

    def sources(self):
        """What the other pages know, by day."""
        word, gym, log, book, task, protein = {}, {}, {}, {}, {}, {}
        for d, _, _ in self.word.log()[0]:
            word[d] = word.get(d, 0) + 1
        for _, m in self.rows("Gym.md", SPORT):
            gym[m[1]] = gym.get(m[1], 0) + 1
        for d, text in self.journal.notes():
            log[d] = len(text.split())
        for b in self.books():
            for d, n in b["days"].items():
                book[d] = book.get(d, 0) + n
        for p, (_, _, tasks) in self.store.known.items():
            for t in tasks:
                if t["done"] and t["doneOn"] and t["file"] != "Shopping.md":
                    task[t["doneOn"]] = task.get(t["doneOn"], 0) + 1
        for ref, m in self.rows("Food.md", FOOD):
            if m[4]:
                protein[m[1]] = protein.get(m[1], 0) + num(m[4])
        return {"WORD": word, "GYM": gym, "LOG": log, "BOOK": book, "TASK": task, "FOOD": {d: num(round(n, 1)) for d, n in protein.items()}}

    def habits(self):
        src, marks, out = self.sources(), {}, []
        names = []
        for ref, m in self.rows("Habits.md", HABIT):
            if m[1].lower() not in (n["name"].lower() for n in names):
                names.append({**ref, "name": m[1], "from": m[2] or "", "goal": num(m[3]) if m[3] else 0, "unit": m[4] or "", "typed": ref["raw"][2:].strip()})
        for ref, m in self.rows("Habits.md", DONE):
            name, _, n = m[2].rpartition(" ")
            h = next((h for h in names if h["name"].lower() == m[2].lower()), None)
            v = 1
            if not h and re.fullmatch(NUM, n):
                h, v = next((h for h in names if h["name"].lower() == name.lower()), None), num(n)
            if h:
                marks.setdefault(h["name"], {})[m[1]] = v
        for h in names:
            h["days"] = {d: n for d, n in (src[h["from"]] if h["from"] else marks.get(h["name"], {})).items() if n}
            out.append(h)
        return {"habits": out, "maps": [{"name": n, "unit": u, "days": src[k]} for k, n, u in (("WORD", "Bible", "chapters"), ("BOOK", "Pages read", "pages"), ("GYM", "Training", "exercises"),
                                                                                       ("LOG", "Journal", "words"), ("FOOD", "Protein", "g"), ("TASK", "Tasks done", "tasks")) if src[k]]}

    def tick(self, name, day, amount):
        """Mark a habit, or with None take the mark off."""
        day = self.day(day)
        h = next((h for h in self.habits()["habits"] if h["name"].lower() == name.lower()), None)
        if not h:
            raise TaskError("That habit is not on your list.")
        if h["from"]:
            raise TaskError(f"{h['name']} fills itself in from {h['from']}.")
        rx = re.compile(rf"- {day} {re.escape(h['name'])}(?: {NUM})?\s*", re.I)
        ref = next((ref for ref, m in self.rows("Habits.md", DONE) if rx.fullmatch(ref["raw"])), None)
        if amount is None:
            return self.swap(ref, None, f"{h['name']}: not done") if ref else "Nothing changed"
        line = f"- {day} {h['name']}" + (f" {num(amount)}" if h["goal"] or num(amount) != 1 else "")
        label = f"{h['name']}: {num(amount)} {h['unit']}".strip() if h["goal"] else f"{h['name']}: done"
        return self.swap(ref, line, label) if ref else self.put("Habits.md", line, label)

    # ----- what typed words could mean
    def options(self, kind, text, day, file):
        """[label, note, method, args], best first."""
        s, today = clean(text), self.today()
        if not s:
            return []
        out, day = [], day or today.isoformat()
        add = lambda label, note, what, *args: out.append({"label": label, "note": note, "do": [what, *args]})
        body, on = typed_day(s, today)
        when = on or day
        said = "today" if when == today.isoformat() else when
        if kind == "food":
            if m := re.fullmatch(r"water(?: (\d{1,2}))?(?: cups?)?", body, re.I):
                n = int(m[1] or 1)
                add(f"Water, {n} more cup{'s' if n > 1 else ''}", said, "water", when, self.food(when)["cups"] + n)
            if m := re.fullmatch(rf"(?:dinner )?(?:on )?({WEEKDAY}|today|tomorrow)(?: dinner)?:? (.+)", s, re.I):
                w = m[1].lower()
                t = today + dt.timedelta(0 if w == "today" else 1 if w == "tomorrow" else (DAYS.index(w[:3]) - today.weekday()) % 7)
                if re.search(r"\bdinner\b", s, re.I) or w[:3] in DAYS:
                    add(f"Dinner: {self.dinner_line(m[3])}", f"{t:%a} {t.day} {t:%b}", "dinner", t.isoformat(), m[3])
            if m := re.fullmatch(r"buy (.+)", s, re.I):
                add(f"Shopping list: {m[1]}", "to buy", "buy", m[1])
            line = food_line(body)
            old = self.meals()
            known = [v for k, v in old.items() if all(w in k for w in body.lower().split())][-4:][::-1] if " kcal" not in line else []
            for k in known:
                add(f"Ate {k}", said, "life_add", "food", when, k)
            add(f"Ate {line}", said, "life_add", "food", when, line)
            if not out[0]["label"].startswith("Shopping"):
                add(f"Shopping list: {s}", "to buy", "buy", s)
        elif kind == "gym":
            plan = None
            try:
                plan = self.plan_line(re.sub(r"^plan ", "", s, flags=re.I))
            except TaskError:
                pass
            if plan:
                add(f"Every week: {plan}", "plan", "life_add", "plan", None, plan)
            names = self.lifts()
            line = gym_line(body, names)
            if not LIFT.fullmatch(f"- {when} {line}") and not re.search(r"\d", body):
                last = self.gym(when, "")["best"]
                for b in [b for b in last if body.lower() in b["lift"].lower()][:4]:
                    kg = f" {b['kg']} kg" if b["kg"] else ""
                    out.append({"label": f"{b['lift']}{kg} x {b['reps']}", "note": "your best, change it", "fill": f"{b['lift']}{kg} x {b['reps']}"})
            add(f"Add {line}", said, "life_add", "gym", when, line)
        elif kind == "film":
            seen = film_line(body, True)
            rated = re.search(r", [\d.]+$", seen)
            two = [("Watched " + seen, said, "life_add", "film", when, seen), ("Watchlist: " + film_line(s, False), "to watch", "life_add", "watch", None, film_line(s, False))]
            for x in two if rated or on else two[::-1]:
                add(*x)
        elif kind == "book":
            books = self.books()
            here = next((b for b in books if b["file"] == file), None)
            for b in books:
                if body.lower().startswith(b["title"].lower() + " "):
                    here, body = b, body[len(b["title"]) + 1:]
                    break
            if here and (m := re.fullmatch(r"(?:to )?(?:p(?:age|\.)? ?)?(\d{1,5})", body, re.I)):
                add(f"{here['title']}: read to page {m[1]}", said, "read_to", here["file"], int(m[1]), when)
            elif here and (m := re.fullmatch(r"p(?:age|\.)? ?(\d{1,5}):? (.+)", body, re.I)):
                add(f"Highlight, page {m[1]}: {m[2]}", here["title"], "quote", here["file"], int(m[1]), m[2])
            else:
                m = re.fullmatch(r"(.+?)(?: by (.+?))?(?:,? (\d{2,5}) ?p(?:ages|p)?\.?)?", s, re.I)
                if m[2] and not m[3] and (n := re.fullmatch(r"(.+?),? (\d{2,5})", m[2])):
                    m = [s, m[1], n[1], n[2]]
                note = ", ".join(x for x in (m[2], m[3] and f"{m[3]} pages") if x)
                add(f"Start reading {m[1]}", note, "add_book", m[1], m[2] or "", m[3] or "", "reading")
                add(f"Want to read {m[1]}", note, "add_book", m[1], m[2] or "", m[3] or "", "want to read")
                for b in [b for b in books if s.lower() in b["title"].lower()][:4]:
                    out.insert(0, {"label": f"Open {b['title']}", "note": b["status"], "book": b["file"]})
        elif kind == "heat":
            habits = [h for h in self.habits()["habits"] if not h["from"]]
            name, _, n = body.rpartition(" ")
            for h in habits:
                if h["name"].lower() == body.lower():
                    add(f"{h['name']}: done", said, "tick", h["name"], when, h["goal"] or 1)
                elif h["name"].lower() == name.lower() and re.fullmatch(NUM, n):
                    add(f"{h['name']}: {num(n)} {h['unit']}".strip(), said, "tick", h["name"], when, num(n))
            if not out:
                line = self.habit_line(s)
                add(f"New habit: {line}", "every day", "life_add", "habit", None, line)
        return out

    def add(self, kind, day, line):
        """Add a line that options() proposed."""
        file = {"food": "Food.md", "gym": "Gym.md", "plan": "Gym.md", "film": "Films.md", "watch": "Films.md", "habit": "Habits.md"}.get(kind)
        line = clean(line)
        if not file or not line:
            raise TaskError("Write something first.")
        habit = HABIT.fullmatch("- " + line) if kind == "habit" else None
        if kind == "habit" and not habit:
            raise TaskError("Start a habit with its name, not a date.")
        if habit and any(h["name"].lower() == habit[1].lower() for h in self.habits()["habits"]):
            raise TaskError("That habit is already on your list.")
        return self.put(file, f"- {self.day(day)} {line}" if day else f"- {line}", f"Added “{line}”")
