"""A journal with one note per day: Journal/2026-12-28.md.

A note holds exactly what was written and nothing else. Saving never throws
words away: if the note was changed in Obsidian in the meantime, both changes
are kept.
"""
import datetime as dt
import re
from difflib import SequenceMatcher

from .tasks import DAYS, TaskError, _day, parse_date, valid_date

FOLDER = "Journal"
FRONT = re.compile(r"\A---\n.*?\n---(?:\n|\Z)", re.S)
MARKS = re.compile(r"^\s*(?:#+\s+|>\s*|(?:[-*+]|\d+[.)])\s+(?:\[.\]\s+)?)*")


def shown(raw):
    """A note as the page shows it: one kind of line end, without the last one."""
    text = (raw or "").replace("\r\n", "\n").replace("\r", "\n")
    return text[:-1] if text.endswith("\n") else text


def written(text, before):
    """The page's text as a note, with the line ends the note already had."""
    text = text + "\n" if text else ""
    return text.replace("\n", "\r\n") if "\r\n" in (before or "") else text


def within(lines, part):
    """Where part stands in lines as a whole, or None."""
    return next((i for i in range(len(lines) - len(part) + 1) if lines[i:i + len(part)] == part), None) if part else None


def merge(base, mine, theirs):
    """Both sets of changes to a text. Where they touch the same lines, both versions stay."""
    if mine in (base, theirs):
        return theirs
    if theirs == base:
        return mine
    if not base:  # both began on an empty page
        return theirs + "\n" + mine
    b, m, t = (x.split("\n") for x in (base, mine, theirs))
    # Lines neither side touched: the stretches of b that are in both m and t.
    same = []
    for bm, im, n in SequenceMatcher(None, b, m, False).get_matching_blocks():
        for bt, it, k in SequenceMatcher(None, b, t, False).get_matching_blocks():
            lo, hi = max(bm, bt), min(bm + n, bt + k)
            if lo < hi:
                same.append((lo, im + lo - bm, it + lo - bt, hi - lo))
    out, at = [], (0, 0, 0)
    for i, j, k, n in [*same, (len(b), len(m), len(t), 0)]:
        was, ours, other = b[at[0]:i], m[at[1]:j], t[at[2]:k]
        if ours in (was, other):
            out += other
        elif (p := within(other, was)) is not None:  # they only put lines around it
            out += other[:p] + ours + other[p + len(was):]
        elif (p := within(ours, was)) is not None:
            out += ours[:p] + other + ours[p + len(was):]
        else:
            out += other + ours
        out += b[i:i + n]
        at = i + n, j + n, k + n
    return "\n".join(out)


def title(text):
    """The first words of an entry, without Markdown marks."""
    for line in FRONT.sub("", text).split("\n"):
        line = MARKS.sub("", line).strip()
        if line:
            return line[:200]
    return ""


def parse_past(s, today):
    """'yesterday', 'fri', '24 dec', '3 days ago' -> that day, today or before it. Else None."""
    s = re.sub(r"\s+", " ", s.strip().lower()).removeprefix("last ")
    if s == "yesterday":
        return today - dt.timedelta(1)
    if m := re.fullmatch(r"(\d{1,4}) (day|week)s? ago", s):
        return today - dt.timedelta(int(m[1]) * (7 if m[2] == "week" else 1))
    if re.fullmatch(_day, s):
        return today - dt.timedelta((today.weekday() - DAYS.index(s[:3])) % 7)
    d = parse_date(s, today)
    if not d or d <= today:
        return d
    if re.search(r"\d{4}|^in |^next |^tom|^tmr", s):  # plainly a day to come
        return None
    for year in range(today.year, today.year - 9, -1):  # "24 dec" is the last one
        try:
            if (e := d.replace(year=year)) <= today:
                return e
        except ValueError:  # 29 feb
            pass
    return None


class Journal:
    def __init__(self, store):
        self.store = store

    def path(self, day):
        return self.store.path(f"{FOLDER}/{self.store.date(day)}.md")

    def raw(self, path):
        try:
            return self.store.read(path) if path.exists() else None
        except (OSError, UnicodeDecodeError):
            raise TaskError(f"{FOLDER}/{path.name} cannot be read.")

    def entry(self, day):
        raw = self.raw(self.path(day))
        return {"day": day, "text": shown(raw), "file": f"{FOLDER}/{day}.md", "exists": raw is not None}

    def notes(self):
        """(day, text) of every entry with something in it, newest first."""
        folder = self.store.folder / FOLDER
        try:
            names = sorted((p for p in folder.iterdir() if p.suffix == ".md" and valid_date(p.stem) == p.stem), reverse=True)
        except OSError:
            return
        for p in names:
            try:
                text = self.store.peek(p)
            except (OSError, UnicodeDecodeError):  # state() already says which note it is
                continue
            if text.strip():
                yield p.stem, shown(text)

    def entries(self):
        return [{"day": day, "title": title(text)} for day, text in self.notes()]

    def has(self, day):
        try:
            return bool((self.raw(self.path(day)) or "").strip())
        except TaskError:
            return False

    def save(self, day, base, text):
        """Write an entry. base is the text the writing started from."""
        path = self.path(day)
        raw = self.raw(path)
        now = shown(raw)
        final = text if raw is None or now == base else merge(base, text, now)
        if final != now and (raw is not None or final.strip()):
            self.write(path, raw, final, None)
        return {"text": final, "merged": final != text, "exists": path.exists()}

    def write(self, path, raw, text, label):
        if self.store.folder.is_dir():  # if not, write() says so
            try:
                path.parent.mkdir(exist_ok=True)
            except OSError as e:
                raise TaskError(f"Could not make the folder {FOLDER}: {e.strerror}.")
        self.store.write(path, raw, written(text, raw), label)

    def add(self, day, line):
        """Put a line at the end of a day's entry."""
        line = line.strip()
        if not line:
            raise TaskError("Write something first.")
        path = self.path(day)
        raw = self.raw(path)
        now = shown(raw)
        self.write(path, raw, now + ("\n" if now and not now.endswith("\n") else "") + line, "Added a line to the journal")
        return {"said": "Added a line to the journal", "day": day}

    def find(self, words, most=6):
        """Entries with all the words in them, newest first, with the place they are at."""
        words = words.lower().split()
        out = []
        for day, text in self.notes():
            low = text.lower()
            if all(w in low for w in words):
                line = next((x for x in text.split("\n") if words[0] in x.lower()), "")
                at = max(0, line.lower().find(words[0]) - 24)
                at = line.find(" ", at) + 1 if at else 0  # start at a whole word
                out.append({"day": day, "text": ("…" if at else "") + line[at:at + 120].strip()})
                if len(out) == most:
                    break
        return out
