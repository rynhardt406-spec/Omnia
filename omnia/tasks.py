"""Tasks kept as checkbox lines in Markdown notes.

The notes are the only store. Lines use the format of the Obsidian "Tasks"
plugin, for example:

    - [ ] Call the dentist ⏫ 📅 2026-12-30
    - [x] Send rent 📅 2026-12-28 ✅ 2026-12-28

Every change rewrites one line and leaves the rest of the note byte for byte.
"""
import datetime as dt
import os
import re
import tempfile
from pathlib import Path

NEW_TASKS = "Tasks.md"

LINE = re.compile(r"^(?P<head>[\s>]*(?:[-*+]|\d+[.)]) +\[)(?P<mark>.)(?P<close>\] +)(?P<body>.*?)(?P<end>\s*)$")
FENCE = re.compile(r"^[\s>]*(`{3,}|~{3,})(.*)$")
BLOCK_ID = re.compile(r"\s+\^[A-Za-z0-9-]+$")
VS = "\ufe0f?"
DATE = r"\s*(\d{4}-\d{2}-\d{2})"
# Fields sit at the end of a line, in any order.
FIELDS = [
    ("due", re.compile(rf"\s*(?:📅|📆|🗓){VS}{DATE}$")),
    ("scheduled", re.compile(rf"\s*(?:⏳|⌛){VS}{DATE}$")),
    ("start", re.compile(rf"\s*🛫{VS}{DATE}$")),
    ("created", re.compile(rf"\s*➕{VS}{DATE}$")),
    ("done", re.compile(rf"\s*✅{VS}{DATE}$")),
    ("cancelled", re.compile(rf"\s*❌{VS}{DATE}$")),
    ("priority", re.compile(rf"\s*(🔺|⏫|🔼|🔽|⏬){VS}$")),
    ("repeat", re.compile(rf"\s*🔁{VS}\s*([a-zA-Z0-9, !]+)$")),
    ("on_done", re.compile(rf"\s*🏁{VS}\s*([a-zA-Z]+)$")),
    ("id", re.compile(rf"\s*🆔{VS}\s*([\w-]+)$")),
    ("depends", re.compile(rf"\s*⛔{VS}\s*([\w-]+(?:\s*,\s*[\w-]+)*)$")),
    ("tag", re.compile(r"(?:^|\s+)(#[^\s#]+)$")),
]
PRIORITY = {"🔺": 0, "⏫": 1, "🔼": 2, "🔽": 4, "⏬": 5}
HIGH = "⏫"


class TaskError(Exception):
    """Something the person should read. The note was not changed."""


# ---------- one line

class Line:
    """A task line split into description, fields and the bits around them."""

    def __init__(self, raw):
        m = LINE.match(raw)
        if not m:
            raise ValueError("not a task")
        self.head, self.mark, self.close, self.end = m["head"], m["mark"], m["close"], m["end"]
        body = m["body"]
        b = BLOCK_ID.search(body)
        self.block = b[0] if b else ""
        if b:
            body = body[: b.start()]
        self.fields, tags = [], []
        while True:
            for name, rx in FIELDS:
                f = rx.search(body)
                if f:
                    if name == "tag":
                        tags.insert(0, f[1])
                    else:
                        self.fields.insert(0, (name, f[1].strip(), f[0].strip()))
                    body = body[: f.start()]
                    break
            else:
                break
        self.text = " ".join([body.strip(), *tags]).strip()

    def get(self, name):
        return next((v for n, v, _ in self.fields if n == name), None)

    def set(self, name, value, written):
        """Replace a field where it stands, add it at the end, or drop it."""
        new = [(name, value, written)] if value else []
        at = next((i for i, f in enumerate(self.fields) if f[0] == name), len(self.fields))
        rest = [f for f in self.fields if f[0] != name]
        self.fields = rest[:at] + new + rest[at:]

    def render(self):
        return (self.head + self.mark + self.close
                + " ".join(filter(None, [self.text, *(f[2] for f in self.fields)])) + self.block + self.end)


def valid_date(s):
    try:
        return dt.date.fromisoformat(s).isoformat() if s else None
    except ValueError:
        return None


def live_lines(text):
    """The numbered lines of a note, without those inside ``` code blocks."""
    fence = None
    for i, raw in enumerate(text.split("\n")):
        f = FENCE.match(raw)
        if f and fence is None and not (f[1][0] == "`" and "`" in f[2]):
            fence = f[1]
            continue
        if fence:
            if f and f[1][0] == fence[0] and len(f[1]) >= len(fence) and not f[2].strip():
                fence = None
            continue
        yield i, raw


def parse_note(text, file):
    out = []
    for i, raw in live_lines(text):
        try:
            t = Line(raw)
        except ValueError:
            continue
        if t.mark == "-" or not t.text:  # cancelled, or an empty checkbox
            continue
        out.append({
            "file": file, "line": i, "raw": raw, "text": t.text,
            "done": t.mark in "xX",
            "due": valid_date(t.get("due")) or valid_date(t.get("scheduled")),
            "doneOn": valid_date(t.get("done")),
            "rank": PRIORITY.get(t.get("priority"), 3),
            "repeat": t.get("repeat"),
        })
    return out


# ---------- words to dates

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_day = r"(?:mon(?:day)?|tue(?:s|sday)?|wed(?:nesday)?|thu(?:r|rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)"
_month = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
          r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_num = r"\d{1,2}(?:st|nd|rd|th)?"
WHEN = (rf"(?:today|tomorrow|tmr|next week|(?:next )?{_day}|in \d{{1,3}} (?:days?|weeks?)|"
        rf"(?:{_day},? )?(?:{_num} {_month}|{_month} {_num})(?: \d{{4}})?|\d{{4}}-\d{{2}}-\d{{2}})")
TAIL = re.compile(rf"\s+(?:(?:on|by|due) )?({WHEN})$", re.I)


def parse_date(s, today):
    """'fri', 'tomorrow', '5 jan', 'in 3 days', '2027-01-05' -> date, or None."""
    s = re.sub(r"\s+", " ", s.strip().lower())
    if not re.fullmatch(WHEN, s):
        return None
    if s == "today":
        return today
    if s in ("tomorrow", "tmr"):
        return today + dt.timedelta(1)
    if s == "next week":  # the coming Monday
        return today + dt.timedelta(7 - today.weekday())
    if re.match(r"\d{4}-", s):
        return dt.date.fromisoformat(s) if valid_date(s) else None
    if s.startswith("in "):
        _, n, unit = s.split()
        return today + dt.timedelta(int(n) * (7 if unit.startswith("w") else 1))
    if re.search(r"\d", s):  # a weekday in front ("Tue 29 Dec") is only decoration
        s = re.sub(rf"^{_day},? ", "", s)
        m = re.search(_month, s)
        month = MONTHS.index(m[0][:3]) + 1
        nums = [int(n) for n in re.findall(r"\d+", s)]
        day, year = nums[0], nums[1] if len(nums) > 1 else None
        for y in [year] if year else range(today.year, today.year + 9):
            try:
                d = dt.date(y, month, day)
            except ValueError:  # 31 feb, or 29 feb outside a leap year
                continue
            if year or d >= today:
                return d
        return None
    ahead = (DAYS.index(s.removeprefix("next ")[:3]) - today.weekday()) % 7 or 7
    return today + dt.timedelta(ahead)


def parse_entry(s, today):
    """Split 'Call Sam fri !' into text, date and priority."""
    s, high, due = re.sub(r"\s+", " ", s).strip(), False, None
    for _ in range(2):  # "fri !" and "! fri" both work
        if not high and s.endswith(" !"):
            s, high = s[:-2].rstrip(), True
        m = TAIL.search(s) if due is None else None
        if m:
            d = parse_date(m[1], today)
            if d:
                s, due = s[: m.start()].rstrip(), d
    return {"text": s, "due": due.isoformat() if due else None, "high": high}


# ---------- the folder

class Store:
    def __init__(self, folder, today=dt.date.today):
        self.folder = Path(folder)
        self.today = today
        self.undo_stack = []
        self.known = {}  # notes already looked at: path -> (stamp, text, tasks)

    # reading
    def notes(self):
        for root, dirs, files in os.walk(self.folder):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            if Path(root) == self.folder / "Bible":  # the text of a Bible is 1189 notes without tasks
                dirs[:] = [d for d in dirs if not Path(root, d, f"{d} Bible.md").is_file()]
            for f in sorted(files):
                if f.lower().endswith(".md") and not f.startswith("."):
                    yield Path(root, f)

    def signature(self):
        """Changes whenever a note does, or when the day turns."""
        sig = [self.today().isoformat(), self.folder.is_dir()]
        for p in self.notes():
            try:
                s = p.stat()
                sig.append((str(p), s.st_mtime_ns, s.st_size))
            except OSError:
                pass
        return sig

    def read(self, path):
        return path.read_bytes().decode("utf-8")

    def look(self, path):
        """A note's text and tasks, read again only when it changed. For showing, not for editing."""
        s = path.stat()
        stamp = (s.st_mtime_ns, s.st_size, s.st_ino)
        old = self.known.get(path)
        if not old or old[0] != stamp:
            text = self.read(path)
            old = self.known[path] = stamp, text, parse_note(text, path.relative_to(self.folder).as_posix())
        return old

    def peek(self, path):
        return self.look(path)[1]

    def state(self):
        tasks, unread, there = [], [], set()
        for p in self.notes():
            there.add(p)
            try:
                tasks += self.look(p)[2]
            except (OSError, UnicodeDecodeError):
                unread.append(p.relative_to(self.folder).as_posix())
        self.known = {p: v for p, v in self.known.items() if p in there}
        return {"today": self.today().isoformat(), "tasks": tasks, "unread": unread,
                "missing": not self.folder.is_dir(), "canUndo": bool(self.undo_stack)}

    # writing
    def path(self, rel):
        p = (self.folder / rel).resolve()
        if not p.is_relative_to(self.folder.resolve()) or p.suffix.lower() != ".md":
            raise TaskError("That note is outside your Omnia folder.")
        return p

    def write(self, path, before, after, label):
        """Swap the file in one step, so a crash can never leave half a note."""
        if not self.folder.is_dir():
            raise TaskError(f"The folder {self.folder} is missing, so nothing was saved.")
        try:
            if (self.read(path) if path.exists() else None) != before:
                raise TaskError("That note was just changed in Obsidian. Try again.")
            if path.exists() and not os.access(path, os.W_OK):
                raise TaskError(f"{path.name} is read-only, so nothing was saved.")
            fd, tmp = tempfile.mkstemp(prefix=".omnia-", dir=path.parent)
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(after.encode("utf-8"))
                    f.flush()
                    os.fsync(f.fileno())
                os.chmod(tmp, path.stat().st_mode & 0o777 if path.exists() else 0o644)
                os.replace(tmp, path)
            except BaseException:
                Path(tmp).unlink(missing_ok=True)
                raise
        except OSError as e:
            raise TaskError(f"Could not save {path.name}: {e.strerror}.")
        if label:
            self.undo_stack = [*self.undo_stack[-49:], (path, before, after, label)]

    def locate(self, file, line, raw):
        """Find the exact line again, even if lines above it moved."""
        path = self.path(file)
        try:
            text = self.read(path)
        except (OSError, UnicodeDecodeError):
            raise TaskError(f"{file} can no longer be read.")
        lines = text.split("\n")
        if not (0 <= line < len(lines) and lines[line] == raw):
            same = [i for i, x in enumerate(lines) if x == raw]
            if len(same) != 1:
                raise TaskError("That was just changed in Obsidian. Try again.")
            line = same[0]
        return path, text, lines, line

    def add(self, text, due=None, high=False):
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            raise TaskError("Write what the task is first.")
        t = Line("- [ ] " + text)
        if high:
            t.set("priority", HIGH, HIGH)
        if due:
            t.set("due", due, f"📅 {self.date(due)}")
        path = self.path(NEW_TASKS)
        try:
            before = self.read(path) if path.exists() else None
        except (OSError, UnicodeDecodeError):
            raise TaskError(f"{NEW_TASKS} cannot be read, so nothing was added.")
        nl = "\r\n" if before and "\r\n" in before else "\n"
        base = "# Tasks\n\n" if before is None else before
        if base and not base.endswith("\n"):
            base += nl
        self.write(path, before, base + t.render() + nl, f"Added “{t.text}”")
        return f"Added “{t.text}”"

    def date(self, s):
        if not valid_date(s):
            raise TaskError("That date does not exist.")
        return s

    def toggle(self, file, line, raw):
        path, text, lines, i = self.locate(file, line, raw)
        t = Line(raw)
        if t.get("repeat"):
            raise TaskError("This task repeats. Tick it in Obsidian so the next one is made.")
        done = t.mark in "xX"
        # Change only the mark and the ✅ date; the rest stays as it was typed.
        rest = raw[len(t.head) + 1:]
        for name, _, written in t.fields:
            if name == "done":
                rest = re.sub(r"\s*" + re.escape(written), "", rest, count=1)
        if not done:
            tail = len(rest) - len(t.block + t.end)
            rest = f"{rest[:tail]} ✅ {self.today().isoformat()}{rest[tail:]}"
        lines[i] = t.head + (" " if done else "x") + rest
        label = f"{'Reopened' if done else 'Done'}: “{t.text}”"
        self.write(path, text, "\n".join(lines), label)
        return label

    def edit(self, file, line, raw, text, when, high):
        path, before, lines, i = self.locate(file, line, raw)
        t = Line(raw)
        text = re.sub(r"\s+", " ", text).strip()
        if not text:
            raise TaskError("A task needs some words. Use Delete to remove it.")
        t.text = text
        shown = valid_date(t.get("due")) or valid_date(t.get("scheduled"))
        when = when.strip()
        due = parse_date(when, self.today()) if when else None
        if when and not due:
            raise TaskError(f"“{when}” is not a date I know. Try fri, 5 jan or tomorrow.")
        due = due.isoformat() if due else None
        if due != shown:
            self.redate(t, due)
        if high != (PRIORITY.get(t.get("priority"), 3) < 2):
            t.set("priority", HIGH if high else None, HIGH)
        lines[i] = t.render()
        if lines[i] == raw:
            return "Nothing changed"
        self.write(path, before, "\n".join(lines), f"Changed “{t.text}”")
        return f"Changed “{t.text}”"

    def move(self, file, line, raw, day):
        """Give a task another day, keeping everything else on its line."""
        path, before, lines, i = self.locate(file, line, raw)
        t = Line(raw)
        self.redate(t, self.date(day))
        lines[i] = t.render()
        if lines[i] == raw:
            return "Nothing changed"
        label = f"Moved “{t.text}”"
        self.write(path, before, "\n".join(lines), label)
        return label

    @staticmethod
    def redate(t, day):
        """Change the date Omnia shows: 📅, or ⏳ when that is all there is."""
        if day and t.get("scheduled") and not t.get("due"):
            t.set("scheduled", day, f"⏳ {day}")
            return
        if not day:
            t.set("scheduled", None, "")
        t.set("due", day, f"📅 {day}")

    def delete(self, file, line, raw, name=None):
        """Remove a line and whatever is indented under it."""
        path, before, lines, i = self.locate(file, line, raw)
        depth = lambda s: len(s) - len(s.lstrip())
        end = i + 1
        while end < len(lines) and lines[end].strip() and depth(lines[end]) > depth(raw):
            end += 1
        under = end - i - 1
        del lines[i:end]
        label = f"Deleted “{name or Line(raw).text}”"
        if under:
            label += f" and {under} line{'s' if under > 1 else ''} under it"
        self.write(path, before, "\n".join(lines), label)
        return label

    def undo(self):
        if not self.undo_stack:
            raise TaskError("Nothing to undo.")
        path, before, after, label = self.undo_stack[-1]
        try:
            now = self.read(path) if path.exists() else None
        except (OSError, UnicodeDecodeError):
            now = None
        if now != after:
            self.undo_stack = [u for u in self.undo_stack if u[0] != path]
            raise TaskError(f"{path.name} has changed since, so that cannot be undone here.")
        # A note Omnia made itself is emptied, never deleted.
        self.write(path, after, f"# {path.stem}\n" if before is None else before, None)
        self.undo_stack.pop()
        return f"Undone: {label[0].lower() + label[1:]}"
