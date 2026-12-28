"""Events kept as lines in Calendar.md, in the same folder as the tasks.

    - 2026-12-29 09:00-10:00 Dentist
    - 2027-01-04 to 2027-01-08 Cape Town
    - 2026-12-28 10:30-11:20 Lecture 🔁 every week on Monday, Wednesday until 2027-06-04

A repeating event is one line; "except 2027-01-04" at its end skips a day.
"""
import calendar
import datetime as dt
import re
from dataclasses import dataclass, replace

from .tasks import BLOCK_ID, DAYS, WHEN, TaskError, _day, live_lines, parse_date, valid_date

NOTE = "Calendar.md"
ONE_DAY = dt.timedelta(1)
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def squash(s):
    return re.sub(r"\s+", " ", s or "").strip()


# ---------- repeats

_days = rf"{_day}s?(?:(?:, and |, ?| and | & ){_day}s?)*"
RULE = re.compile(rf"every (?:(?:(\d{{1,2}}|other) )?(day|week|month|year)s?(?: on ({_days}))?|(weekday)s?|(other )?({_days}))")
SHORT = {"daily": "every day", "weekly": "every week", "monthly": "every month", "yearly": "every year",
         "annually": "every year", "weekdays": "every weekday"}


@dataclass(frozen=True)
class Repeat:
    unit: str                # day, week, month or year
    n: int = 1               # every n of them
    days: tuple = ()         # weekdays, Monday is 0
    until: dt.date = None    # last day it may fall on
    skip: tuple = ()         # days left out

    @classmethod
    def parse(cls, s, base):
        """'every mon and wed until 4 jun' -> Repeat, or None."""
        s = squash(s).lower()
        s, _, skip = s.partition(" except ")
        skip = [valid_date(x.strip()) for x in skip.split(",")] if skip else []
        s, _, until = s.partition(" until ")
        last = parse_date(until, base) if until else None
        m = RULE.fullmatch(SHORT.get(s, s))
        if not m or None in skip or until and not last:
            return None
        n, unit, on, weekday, other, names = m.groups()
        names = on or names
        if names and unit not in (None, "week"):
            return None
        days = range(5) if weekday else {DAYS.index(d[:3]) for d in re.findall(_day, names or "")}
        n = 2 if n == "other" or other else int(n or 1)
        if not n:
            return None
        return cls(unit or "week", n, tuple(sorted(days)), last, tuple(sorted(map(dt.date.fromisoformat, skip))))

    def rule(self):
        if self.unit == "week" and self.n == 1 and self.days == (0, 1, 2, 3, 4):
            s = "every weekday"
        else:
            s = f"every {self.n} {self.unit}s" if self.n > 1 else f"every {self.unit}"
            if self.days:
                s += " on " + ", ".join(DAY_NAMES[d] for d in self.days)
        return s + (f" until {self.until}" if self.until else "")

    def __str__(self):
        return self.rule() + (" except " + ", ".join(map(str, self.skip)) if self.skip else "")

    def dates(self, first, lo, hi):
        """The days it falls on between lo and hi, both included."""
        hi = min(hi, self.until) if self.until else hi
        lo = max(lo, first)
        for d in self._all(first, lo, hi):
            if d > hi:
                return
            if d >= lo and d not in self.skip:
                yield d

    def _all(self, first, lo, hi):
        gone = (lo - first).days
        if self.unit == "day":
            k = max(0, gone // self.n) * self.n
            while (d := first + dt.timedelta(k)) <= hi:
                yield d
                k += self.n
        elif self.unit == "week":
            monday = first - dt.timedelta(first.weekday())
            k = max(0, (lo - monday).days // 7 // self.n) * self.n
            while (week := monday + dt.timedelta(7 * k)) <= hi:
                yield from (week + dt.timedelta(d) for d in self.days or (first.weekday(),))
                k += self.n
        else:  # months without that day (31st, 29 Feb) are left out, as Google does
            step = self.n * (12 if self.unit == "year" else 1)
            k = max(0, ((lo.year - first.year) * 12 + lo.month - first.month) // step) * step
            while True:
                y, m = divmod(first.year * 12 + first.month - 1 + k, 12)
                if (y, m + 1) > (hi.year, hi.month) or y > 9999:
                    return
                if first.day <= calendar.monthrange(y, m + 1)[1]:
                    yield dt.date(y, m + 1, first.day)
                k += step

    def first(self, day):
        """The first day on or after this one that it falls on."""
        return next(self.dates(day, day, day + dt.timedelta(366 * 8 * self.n)), day)


# ---------- words to times

def parse_clock(s):
    """'9', '9:00', '14h30', '5pm' -> '09:00', or None."""
    m = re.fullmatch(r"(\d{1,2})(?:[:h.](\d{2}))? ?([ap]m)?", squash(s).lower())
    if not m:
        return None
    h, mins, half = int(m[1]), int(m[2] or 0), m[3]
    if half:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if half == "pm" else 0)
    return f"{h:02}:{mins:02}" if h < 24 and mins < 60 else None


def parse_hours(a, b):
    """Two ends of a time. '11' to '1pm' starts in the morning, '5' to '6pm' does not.
    '9:00' to '5' ends in the afternoon."""
    a, stop = squash(a).lower(), parse_clock(b) if b else None
    start = parse_clock(a)
    if b and not stop or not start:
        return None
    half = squash(b).lower()[-2:] if b else ""
    if half in ("am", "pm") and a[-2:] not in ("am", "pm"):
        same = parse_clock(a + half)
        if same and same < stop:
            start = same
    elif stop and stop < start and int(stop[:2]) < 12 and (squash(b).isdigit() or a[-2:] in ("am", "pm")):
        later = f"{int(stop[:2]) + 12}{stop[2:]}"
        if later > start:  # 22:00 to 1 is still a late night
            stop = later
    return start, stop


_t = r"\d{1,2}(?:[:h]\d{2})?(?: ?[ap]m)?"
_sure = r"\d{1,2}(?:[:h]\d{2}(?: ?[ap]m)?| ?[ap]m)"  # plainly a time, not just a number
_to = r" ?(?:-|–|to|till|until) ?"
_hours = rf"(?:({_t}){_to}({_sure})|({_sure})(?:{_to}({_t}))?)"
HOURS_END = re.compile(rf"\s+(?:(?:at|from) )?{_hours}$", re.I)
HOURS_AT = re.compile(rf"\s+(?:at|from) ({_t})(?:{_to}({_t}))?$", re.I)
HOURS_START = re.compile(rf"^{_hours}\s+(?=\S)", re.I)
SPAN = rf"({WHEN})(?: ?(?:to|till|until|-|–) ?({WHEN}))?"
SPAN_END = re.compile(rf"\s+(?:(?:on|from) )?{SPAN}$", re.I)
REPEAT_END = re.compile(rf"\s+({RULE.pattern}(?: until {WHEN})?)$", re.I)


def parse_span(s, today):
    """'5 jan' or '5 jan to 8 jan' -> first and last day, or None."""
    m = re.fullmatch(SPAN, squash(s), re.I)
    first = parse_date(m[1], today) if m else None
    if first and not 1900 <= first.year < 3000:  # a slip of the finger
        return None
    last = parse_date(m[2], first) if first and m[2] else None
    if not first or m[2] and not last:
        return None
    return first, last


def parse_event(s, today, base):
    """Split 'Lecture 10:30-11:20 every mon' up. Without a day it lands on base."""
    s, span, hours, repeat = squash(s), None, None, None
    for _ in range(3):  # the day, the time and the repeat come in any order
        if not repeat and (m := REPEAT_END.search(s)) and (repeat := Repeat.parse(m[1], today)):
            pass
        elif not hours and (m := HOURS_END.search(s)) and (hours := parse_hours(m[1] or m[3], m[2] or m[4])):
            pass
        elif not hours and (m := HOURS_AT.search(s)) and (hours := parse_hours(m[1], m[2])):
            pass
        elif not span and (m := SPAN_END.search(s)) and (span := parse_span(m[0].strip().removeprefix("on ").removeprefix("from "), today)):
            pass
        else:
            break
        s = s[: m.start()].rstrip()
    if not hours and (m := HOURS_START.search(s)) and (hours := parse_hours(m[1] or m[3], m[2] or m[4])):
        s = s[m.end():]
    first, last = span or (base, None)
    if repeat:
        first = repeat.first(first)
    start, stop = hours or (None, None)
    return {"text": s, "when": f"{first} to {last}" if last and last > first else str(first),
            "day": str(first), "start": start or "", "stop": stop or "", "repeat": repeat.rule() if repeat else ""}


# ---------- one event

@dataclass(frozen=True)
class Event:
    text: str
    day: dt.date
    last: dt.date = None     # only when it lasts several days
    start: str = None        # "09:00"; none means all day
    stop: str = None
    repeat: Repeat = None
    odd: str = ""            # a 🔁 rule Omnia does not know, kept as written

    @classmethod
    def read(cls, text, when, start, stop, repeat, today, was=None):
        """Check what someone typed into the form. was: the hours it had before, if any."""
        text = squash(text)
        if not text:
            raise TaskError("Write what it is first.")
        if not squash(when):
            raise TaskError("Which day? Try fri or 5 jan.")
        span = parse_span(when, today)
        if not span:
            raise TaskError(f"“{squash(when)}” is not a day I know. Try fri, 5 jan or 5 jan to 8 jan.")
        day, last = span
        if last and last < day:
            raise TaskError("The last day is before the first.")
        hours = (None, None)
        if squash(stop) and not squash(start):
            raise TaskError("Add the time it starts too.")
        if squash(start):
            for s in filter(squash, (start, stop)):
                if not parse_clock(s):
                    raise TaskError(f"“{squash(s)}” is not a time I know. Try 9:00, 14h30 or 5pm.")
            hours = parse_hours(start, squash(stop))
        rule = None
        if squash(repeat):
            rule = Repeat.parse(repeat, day)
            if not rule:
                raise TaskError(f"“{squash(repeat)}” is not a repeat I know. Try every week, every mon and wed, or every month.")
            if rule.until and rule.until < day:
                raise TaskError("It stops repeating before it starts.")
            moved = rule.first(day)
            last, day = last and last + (moved - day), moved
        last = last if last and last > day else None
        start, stop = hours
        if stop == start and not last:
            stop = None
        if stop and not last and stop < start and (start, stop) != was:
            minutes = lambda t: int(t[:2]) * 60 + int(t[3:])
            if minutes(stop) + 1440 - minutes(start) > 720:  # 22:00-01:00 is a late night, 10:00-9:00 is a slip
                raise TaskError(f"It ends at {stop}, before it starts at {start}.")
        return cls(text, day, last, start, stop, rule)

    def words(self):
        """The part of the line after the bullet."""
        s = str(self.day)
        if self.last:
            s += f" to {self.last}"
        if self.start:
            s += f" {self.start}" + (f"-{self.stop}" if self.stop else "")
        rule = str(self.repeat) if self.repeat else self.odd
        return f"{s} {self.text}" + (f" 🔁 {rule}" if rule else "")

    def shift(self, days):
        d = dt.timedelta(days)
        return replace(self, day=self.day + d, last=self.last and self.last + d)

    def ends(self, d):
        """The last day of the time that starts on d."""
        long = (self.last - self.day).days if self.last else 0
        return dt.date.fromordinal(min(d.toordinal() + long, dt.date.max.toordinal()))

    def days(self, lo, hi):
        """First days of each time it happens that touch lo to hi."""
        long = (self.last - self.day) if self.last else dt.timedelta(0)
        if not self.repeat:
            return [self.day] if self.day <= hi and self.day + long >= lo else []
        lo = lo - long if long < lo - dt.date.min else dt.date.min
        return list(self.repeat.dates(self.day, lo, hi))


_hhmm = r"(?:[01]?\d|2[0-3]):[0-5]\d"
LINE = re.compile(
    r"^(?P<head>\s*[-*+] +)(?P<day>\d{4}-\d{2}-\d{2})(?: +to +(?P<last>\d{4}-\d{2}-\d{2}))?"
    rf"(?: +(?P<start>{_hhmm})(?: ?[-–] ?(?P<stop>{_hhmm}))?(?=\s))? +(?P<body>.*?)(?P<end>\s*)$")
ONLY_HOURS = re.compile(rf"{_hhmm}(?: ?[-–] ?{_hhmm})?")
LIKE_EVENT = re.compile(r"^\s*[-*+] +\d{4}-\d{1,2}-\d{1,2}\s+(\S.*?)\s*$")


def parse_line(raw):
    """A line -> (what is in front, the event, what is behind), or None."""
    m = LINE.match(raw)
    if not m or not valid_date(m["day"]) or m["last"] and not valid_date(m["last"]):
        return None
    body = m["body"]
    b = BLOCK_ID.search(body)
    if b:
        body = body[: b.start()]
    text, _, rule = body.rpartition("🔁")
    if not text.strip():
        text, rule = body, ""
    rule = rule.strip("\ufe0f ")
    day = dt.date.fromisoformat(m["day"])
    last = dt.date.fromisoformat(m["last"]) if m["last"] else None
    if last and last < day or not text.strip() or not m["start"] and ONLY_HOURS.fullmatch(text.strip()):
        return None
    known = Repeat.parse(rule, day) if rule else None
    pad = lambda t: t and t.zfill(5)
    return m["head"], Event(text.strip(), day, last if last != day else None, pad(m["start"]), pad(m["stop"]),
                            known, "" if known else rule), (b[0] if b else "") + m["end"]


class Calendar:
    def __init__(self, store):
        self.store = store

    def lines(self):
        """Every event in the note, and the lines that look like one but are not."""
        path = self.store.path(NOTE)
        if not path.exists():
            return [], []
        good, bad = [], []
        for i, raw in live_lines(self.store.read(path)):
            p = parse_line(raw)
            if p:
                good.append((i, raw, p[1]))
            elif (like := LIKE_EVENT.match(raw)) and not ONLY_HOURS.fullmatch(like[1]):  # not just half typed
                bad.append(f"{NOTE} line {i + 1}")
        return good, bad

    def between(self, lo, hi):
        out = []
        good, bad = self.lines()
        for i, raw, e in good:
            for d in e.days(lo, hi):
                out.append({
                    "src": "note", "file": NOTE, "line": i, "raw": raw, "text": e.text,
                    "day": str(d), "end": str(e.ends(d)),
                    "start": e.start or "", "stop": e.stop or "",
                    "first": str(e.day), "last": str(e.last or ""),
                    "repeat": e.repeat.rule() if e.repeat else e.odd, "odd": bool(e.odd)})
        return out, bad

    def add(self, e):
        path = self.store.path(NOTE)
        try:
            before = self.store.read(path) if path.exists() else None
        except (OSError, UnicodeDecodeError):
            raise TaskError(f"{NOTE} cannot be read, so nothing was added.")
        text = "# Calendar\n\n" if before is None else before
        nl = "\r\n" if "\r\n" in text else "\n"
        new = self.line("- ", e, "")
        lines = text.split("\n")
        # Keep the note in date order: put it after the last event that comes before it.
        when = lambda x: (x.day, x.start or "")
        seen = [(i, p[1]) for i, raw in live_lines(text) if (p := parse_line(raw))]
        earlier = [(when(x), i) for i, x in seen if when(x) <= when(e)]
        if earlier:
            at = max(earlier)[1] + 1
            while at < len(lines) and lines[at].strip() and lines[at][0] in " \t":
                at += 1
        else:
            at = seen[0][0] if seen else len(lines)
        if at >= len(lines) or not seen:
            after = text + (nl if text and not text.endswith("\n") else "") + new + nl
        else:
            lines.insert(at, new + nl[:-1])
            after = "\n".join(lines)
        label = f"Added “{e.text}”"
        self.store.write(path, before, after, label)
        return label

    def line(self, head, e, end):
        """Write an event, making sure it reads back as the same event."""
        raw = head + e.words() + end
        back = parse_line(raw)
        if not back or back[1] != e:
            raise TaskError("That name would be mistaken for a day, a time or a repeat. Word it differently.")
        return raw

    def change(self, line, raw, e, label):
        path, before, lines, i = self.store.locate(NOTE, line, raw)
        head, _, end = parse_line(raw)
        lines[i] = self.line(head, e, end)
        if parse_line(raw)[1] == e:
            return "Nothing changed"
        self.store.write(path, before, "\n".join(lines), label)
        return label

    def edit(self, line, raw, e):
        old = self.event(raw)
        if e.repeat and old.repeat:
            e = replace(e, repeat=replace(e.repeat, skip=old.repeat.skip))
        return self.change(line, raw, e, f"Changed “{e.text}”")

    def event(self, raw):
        p = parse_line(raw)
        if not p:
            raise TaskError("That is not an event any more.")
        return p[1]

    def move(self, line, raw, days):
        e = self.event(raw)
        if e.repeat or e.odd:
            raise TaskError("This event repeats. Open it to change its first day.")
        return self.change(line, raw, e.shift(days), f"Moved “{e.text}”")

    def skip(self, line, raw, day):
        e = self.event(raw)
        if not e.repeat:
            raise TaskError("This event does not repeat.")
        rule = replace(e.repeat, skip=tuple(sorted({*e.repeat.skip, dt.date.fromisoformat(self.store.date(day))})))
        return self.change(line, raw, replace(e, repeat=rule), f"Skipped “{e.text}” that day")

    def delete(self, line, raw):
        return self.store.delete(NOTE, line, raw, self.event(raw).text)
