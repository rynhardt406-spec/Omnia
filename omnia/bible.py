"""Bibles, highlights, notes and reading, all kept as notes in the vault.

    Bible/KJV/KJV Bible.md                                      contents of one version
    Bible/KJV/New Testament/6 Gospels and Acts/43 John/John 3 KJV.md   its text, a block per verse
    Bible/Notes/43 John/John 3 notes.md                         highlights and notes, for every version
    Bible/Reading.md                                            chapters read, and the plan
    Bible/Memorise.md                                           verses to learn by heart

The text comes from an EPUB the person adds. Omnia never changes it afterwards.
"""
import datetime as dt
import gzip
import html
import math
import os
import re
import shutil
import tempfile
from functools import lru_cache
from pathlib import Path

from .canon import PROTESTANT as BOOKS, SECTIONS, match_book_chapter, parse_ref
from .journal import merge, shown, written
from .tasks import TaskError, parse_date, valid_date

FOLDER = "Bible"
COLOURS = {"yellow": "🟡", "green": "🟢", "blue": "🔵", "purple": "🟣", "red": "🔴"}
MARKS = {v: k for k, v in COLOURS.items()}
TOTAL = sum(len(b.counts) for b in BOOKS)
PLANS = {"Whole Bible": (0, 66), "Old Testament": (0, 39), "New Testament": (39, 66), "Gospels": (39, 43), "Psalms": (18, 19), "Proverbs": (19, 20)}
STEPS = [1, 3, 7, 14, 30, 60, 120]  # days until a verse comes back, longer each time it is known
NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9 -]{0,14}[A-Za-z0-9])?")
KNOWN = [("NKJV", r"new king james|nkjv"), ("KJV", r"king james|\bkjv|authori[sz]ed version"), ("NIV", r"new international version|\bniv"),
         ("NLT", r"new living|\bnlt"), ("ESV", r"english standard|\besv"), ("NASB", r"new american standard|\bnasb"), ("CSB", r"christian standard|\bcsb"),
         ("AMP", r"amplified"), ("NRSV", r"new revised standard|\bnrsv"), ("MSG", r"the message"), ("WEB", r"world english|\bweb\b"),
         ("ASV", r"american standard|\basv"), ("AFR53", r"1933|1953"), ("AFR83", r"1983"), ("AFR20", r"2020")]

VERSE = re.compile(r"\*\*(\d+)\*\* (.*?)(?: \^v\d+)?\s*", re.S)
HEADING = re.compile(r"##? .*")  # someone's own: ends the part above it, and is kept
PART = re.compile(r"## (?:(Highlights)|(Whole chapter)|Verses? (\d+)(?:-(\d+))?)\s*")
MARK = re.compile(rf"- ({'|'.join(MARKS)}) (?:\[\[([^\]|]*)\|)?(\d+)(?:-(\d+))?(?:\]\])?(?: “(.*)”(?: \((\d+)\))?)?\s*")
READ = re.compile(r"- (\d{4}-\d\d-\d\d) (.+?)\s*")
PLAN = re.compile(r"Plan: (.+?) from (\d{4}-\d\d-\d\d) to (\d{4}-\d\d-\d\d)\s*")
LEARN = re.compile(r"- (.+?) (\d+):(\d+)(?:-(\d+))? \((.+?)\), next (\d{4}-\d\d-\d\d), step (\d+)\s*")


def section(b):
    """(testament, '6 Gospels and Acts') of a book."""
    i = next(i for i, (_, lo, hi) in enumerate(SECTIONS) if lo <= b < hi)
    return "Old Testament" if b < 39 else "New Testament", f"{i + 1} {SECTIONS[i][0]}"


def title(b, c):
    return f"{BOOKS[b].singular} {c}"


def span(a, z):
    return str(a) if a == z else f"{a}-{z}"


def ref(b, c, a, z=None):
    return f"{title(b, c)}:{span(a, z or a)}"


def folder_of(b):
    return f"{b + 1:02} {BOOKS[b].name}"


def text_file(version, b, c):
    return "/".join([FOLDER, version, *section(b), folder_of(b), f"{title(b, c)} {version}.md"])


def notes_file(b, c):
    return f"{FOLDER}/Notes/{folder_of(b)}/{title(b, c)} notes.md"


def is_version(folder, name):
    """Is this folder in Bible/ the text of a version? Its contents page says so."""
    return (Path(folder) / name / f"{name} Bible.md").is_file()


def guess(name):
    """A short name for a Bible: 'The Holy Bible, New International Version' -> NIV."""
    return next((short for short, rx in KNOWN if re.search(rx, name, re.I)), "")


# ---------- the text of a chapter as a note

def plain(h):
    """The verse as words, with the line ends of poetry."""
    s = html.unescape(re.sub(r"<(?!br>)[^>]+>", "", h)).replace("<br>", "\n")
    return re.sub(r" *\n\s*", "\n", re.sub(r"[^\S\n]+", " ", s)).strip()


def chapter_note(version, b, c, verses):
    """verses is {number: (html, heading, new paragraph)}, as epub.parse() has them."""
    near = [f"[[{title(b, n)} {version}|{n}]]" for n in (c - 1, c + 1) if 0 < n <= len(BOOKS[b].counts)]
    out = [f"# {title(b, c)}", " · ".join([f"[[{version} Bible|{version}]]", *near])]
    for n, (text, head, _) in sorted(verses.items()):
        if head:
            out.append("### " + plain(head).replace("\n", " "))
        out.append(f"**{n}** {plain(text)} ^v{n}")
    return "\n\n".join(out) + "\n"


def read_chapter(text):
    out, head = [], ""
    for block in text.replace("\r\n", "\n").split("\n\n"):
        block = block.strip("\n")
        if m := VERSE.fullmatch(block):
            out.append({"n": int(m[1]), "text": m[2], "head": head})
            head = ""
        elif block.startswith("### "):
            head = block[4:]
    return out


def contents_note(version, name, books):
    out, last = [f"# {name}"], None
    for b in sorted(books):
        sec = section(b)
        if sec != last:
            if not last or last[0] != sec[0]:
                out.append(f"## {sec[0]}")
            out.append(f"### {sec[1][2:]}")
            last = sec
        out.append(f"**{BOOKS[b].name}** " + " ".join(f"[[{title(b, c)} {version}|{c}]]" for c in sorted(books[b])))
    return "\n\n".join(out) + "\n"


# ---------- highlights and notes of a chapter

class Study:
    """The parts of a '... notes.md'. Lines Omnia does not know stay where they are."""

    def __init__(self, text):
        self.top, self.parts = [], []  # each part: [key, heading, lines]
        at = self.top
        for line in text.split("\n") if text else []:
            m = PART.fullmatch(line)
            if m:
                key = "marks" if m[1] else (0, 0) if m[2] else (int(m[3]), max(int(m[3]), int(m[4] or 0)))
                same = next((p for p in self.parts if p[0] == key), None)
                if same:  # written twice by hand: one note
                    at = same[2]
                    continue
                self.parts.append([key, line, at := []])
            elif self.parts and HEADING.fullmatch(line):
                self.parts.append([line, line, at := []])
            else:
                at.append(line)

    def part(self, key, heading=None):
        p = next((p for p in self.parts if p[0] == key), None)
        if not p and heading:
            p = [key, heading, []]
            order = lambda k: (-1, 0) if k == "marks" else k if isinstance(k, tuple) else (1e9, 0)
            at = next((i for i, q in enumerate(self.parts) if order(q[0]) > order(key)), len(self.parts))
            self.parts.insert(at, p)
        return p

    def marks(self):
        out, p = [], self.part("marks")
        for line in p[2] if p else []:
            if m := MARK.fullmatch(line):
                a = int(m[3])
                out.append({"color": MARKS[m[1]], "a": a, "z": max(a, int(m[4] or 0)), "phrase": m[5] or "", "nth": int(m[6] or 1),
                            "version": (m[2] or "").split("#")[0].rsplit(" ", 1)[-1] if m[2] else ""})
        return out

    def set_marks(self, marks, b, c):
        p = self.part("marks", "## Highlights")
        odd = [x for x in p[2] if x.strip() and not MARK.fullmatch(x)]
        lines = []
        for m in sorted(marks, key=lambda m: (m["a"], bool(m["phrase"]))):
            line = f"- {COLOURS[m['color']]} "
            line += f"[[{title(b, c)} {m['version']}#^v{m['a']}|{span(m['a'], m['z'])}]]" if m["version"] else span(m["a"], m["z"])
            if m["phrase"]:
                line += f" “{m['phrase']}”" + (f" ({m['nth']})" if m["nth"] > 1 else "")
            lines.append(line)
        p[2] = lines + odd
        if not p[2]:
            self.parts.remove(p)

    def notes(self):
        return [{"a": k[0], "z": k[1], "text": t} for k, _, lines in self.parts if isinstance(k, tuple) and (t := "\n".join(lines).strip("\n"))]

    def note(self, a, z):
        p = self.part((a, z))
        return "\n".join(p[2]).strip("\n") if p else ""

    def set_note(self, a, z, text):
        heading = "## Whole chapter" if not a else f"## Verse {a}" if a == z else f"## Verses {a}-{z}"
        p = self.part((a, z), heading)
        # A heading this big would end the note there, so it becomes a smaller one.
        p[2] = [x[x.index(" "):].join(["###", ""]) if HEADING.fullmatch(x) else x for x in text.split("\n")] if text.strip() else []
        if not p[2]:
            self.parts.remove(p)

    def render(self):
        chunks = ["\n".join(self.top)] + [h + "\n\n" + "\n".join(lines).strip("\n") for _, h, lines in self.parts]
        return "\n\n".join(x for x in (c.strip("\n") for c in chunks) if x)


# ---------- cross references

@lru_cache(1)
def verse_ids():
    return [(b.idx, c, v) for b in BOOKS for c, n in enumerate(b.counts, 1) for v in range(1, n + 1)]


@lru_cache(1)
def crossrefs():
    """Related verses from openbible.info (CC BY): {verse: [(first, last)]}, the most useful first."""
    ids = verse_ids()
    lines = gzip.decompress((Path(__file__).parent / "crossrefs.gz").read_bytes()).decode().split("\n")
    return {ids[i]: line for i, line in enumerate(lines) if line}


def related(b, c, v):
    ids = verse_ids()
    for r in crossrefs().get((b, c, v), "").split():
        a, _, z = r.partition("-")
        yield ids[int(a)], ids[int(z or a)]


# ---------- everything together

class Bible:
    def __init__(self, store):
        self.store = store
        self.texts = {}   # version -> [(b, c, v, text, text in small letters)], for searching
        self.others = {}  # notes elsewhere in the vault: path -> (stamp, text)

    @property
    def home(self):
        return self.store.folder / FOLDER

    # ----- versions
    def versions(self):
        try:
            names = sorted(p.name for p in self.home.iterdir() if not p.name.startswith(".") and is_version(self.home, p.name))
        except OSError:
            return []
        # The two that are studied most come first.
        return sorted(names, key=lambda n: ["NIV", "NKJV"].index(n) if n in ("NIV", "NKJV") else 2)

    def add(self, path, version):
        """Read an EPUB and write its text into the vault, all of it or nothing."""
        from . import epub
        version = re.sub(r"\s+", " ", version).strip()
        if not NAME.fullmatch(version) or version.lower() == "notes":
            raise TaskError("Give it a short name of letters and numbers, such as NIV.")
        if not self.store.folder.is_dir():
            raise TaskError(f"The folder {self.store.folder} is missing, so nothing was added.")
        if self.home.is_dir() and version.lower() in (p.name.lower() for p in self.home.iterdir()):
            raise TaskError(f"There already is a {version}. Use another name, or delete the folder Bible/{version} in Obsidian first.")
        try:
            got = epub.parse(path)
        except epub.EpubError as e:
            raise TaskError(str(e))
        books = {b: chs for b, chs in got["books"].items() if b < len(BOOKS) and chs}
        books = {b: {c: vs for c, vs in chs.items() if 0 < c <= len(BOOKS[b].counts)} for b, chs in books.items()}
        found = sum(len(vs) for chs in books.values() for vs in chs.values())
        if not found:
            raise TaskError("No Bible verses were found in this EPUB.")
        tmp = None
        try:
            self.home.mkdir(exist_ok=True)
            tmp = Path(tempfile.mkdtemp(prefix=".omnia-", dir=self.home))
            for b, chs in books.items():
                for c, verses in chs.items():
                    p = tmp / Path(text_file(version, b, c)).relative_to(f"{FOLDER}/{version}")
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.write_text(chapter_note(version, b, c, verses), encoding="utf-8")
            (tmp / f"{version} Bible.md").write_text(contents_note(version, got["title"], books), encoding="utf-8")
            tmp.chmod(0o755)
            os.rename(tmp, self.home / version)
        except OSError as e:
            raise TaskError(f"Could not write the Bible into your vault: {e.strerror}.")
        finally:
            if tmp and tmp.exists():
                shutil.rmtree(tmp, ignore_errors=True)
        self.texts.pop(version, None)
        lost = [BOOKS[b].name for b in sorted(books) if sum(len(vs) for vs in books[b].values()) < sum(BOOKS[b].counts) * .97]
        missing = [b.name for b in BOOKS if b.idx not in books]
        return {"version": version, "title": got["title"], "verses": found, "books": len(books), "thin": lost, "missing": missing}

    def verses(self, version, b, c):
        if not version:
            return []
        try:
            return read_chapter(self.store.read(self.store.path(text_file(version, b, c))))
        except FileNotFoundError:
            return []
        except (OSError, UnicodeDecodeError):
            raise TaskError(f"{title(b, c)} {version} cannot be read.")

    def quote(self, version, b, c, a, z):
        return " ".join(v["text"].replace("\n", " ") for v in self.verses(version, b, c) if a <= v["n"] <= z)

    # ----- a chapter
    def note_of(self, b, c):
        """(path, raw text or None, Study) of the notes on a chapter."""
        if not (0 <= b < len(BOOKS) and 0 < c <= len(BOOKS[b].counts)):
            raise TaskError("That chapter does not exist.")
        path = self.store.path(notes_file(b, c))
        try:
            raw = self.store.read(path) if path.exists() else None
        except (OSError, UnicodeDecodeError):
            raise TaskError(f"{path.name} cannot be read.")
        return path, raw, Study(shown(raw))

    def chapter(self, b, c, versions):
        _, raw, s = self.note_of(b, c)
        when = [d for d, bb, cc in self.log()[0] if (bb, cc) == (b, c)]
        return {"columns": [{"version": v, "verses": self.verses(v, b, c)} for v in versions], "marks": s.marks(), "notes": s.notes(),
                "read": max(when, default=None), "file": notes_file(b, c), "exists": raw is not None}

    def _save(self, path, raw, text, label):
        if self.store.folder.is_dir():
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
            except OSError as e:
                raise TaskError(f"Could not make a folder in {FOLDER}: {e.strerror}.")
        self.store.write(path, raw, written(text, raw), label)

    def highlight(self, b, c, a, z, color, phrase, nth, version):
        """Colour verses a to z, or only a phrase in one of them. No colour takes all of it off."""
        path, raw, s = self.note_of(b, c)
        if color and color not in COLOURS or not 0 < a <= z:
            raise TaskError("Choose a verse and a colour.")
        phrase = re.sub(r"\s+", " ", phrase).strip()
        whole, kept = {}, []
        for m in s.marks():
            if m["phrase"]:
                same = (m["a"], m["phrase"], m["nth"], m["version"]) == (a, phrase, nth, version)
                if not (same or not color and a <= m["a"] <= z):
                    kept.append(m)
            else:
                whole.update({v: (m["color"], m["version"]) for v in range(m["a"], min(m["z"], 200) + 1)})
        if phrase and color:
            kept.append({"color": color, "a": a, "z": a, "phrase": phrase, "nth": nth, "version": version})
        else:
            for v in range(a, z + 1):
                whole.pop(v, None)
                if color:
                    whole[v] = color, version
        runs = []
        for v, (col, ver) in sorted(whole.items()):
            if runs and runs[-1]["z"] == v - 1 and (runs[-1]["color"], runs[-1]["version"]) == (col, ver):
                runs[-1]["z"] = v
            else:
                runs.append({"color": col, "a": v, "z": v, "phrase": "", "nth": 1, "version": ver})
        before = s.marks()
        s.set_marks(runs + kept, b, c)
        if s.marks() == before:
            return "Nothing changed"
        label = f"{'Highlighted' if color else 'Took the colour off'} {ref(b, c, a, z)}"
        self._save(path, raw, self._titled(s, b, c), label)
        return label

    @staticmethod
    def _titled(s, b, c):
        if not any(x.strip() for x in s.top):
            s.top = [f"# {title(b, c)} notes"]
        return s.render()

    def save_note(self, b, c, a, z, base, text):
        """Like the journal: base is the text the writing started from, and changes made elsewhere are kept."""
        path, raw, s = self.note_of(b, c)
        now = s.note(a, z)
        final = text if now == base else merge(base, text, now)
        if final.strip("\n") != now and (final.strip() or now):
            s.set_note(a, z, final)
            self._save(path, raw, self._titled(s, b, c), None)
            if s.note(a, z) != final.strip("\n"):
                final = s.note(a, z)
        return {"text": final, "merged": final != text}

    def mine(self, version):
        """Every highlight and note, in Bible order."""
        out = []
        for b in range(len(BOOKS)):
            folder = self.home / "Notes" / folder_of(b)
            if not folder.is_dir():
                continue
            for c in range(1, len(BOOKS[b].counts) + 1):
                try:
                    s = Study(shown(self.store.peek(self.store.folder / notes_file(b, c))))
                except (OSError, UnicodeDecodeError):
                    continue
                verses = {}
                for m in s.marks():
                    if not m["phrase"] and not verses:
                        verses = {v["n"]: v["text"] for v in self.verses(version, b, c)}
                    text = m["phrase"] or " ".join(verses.get(v, "") for v in range(m["a"], min(m["z"], 200) + 1))
                    out.append({"b": b, "c": c, "a": m["a"], "z": m["z"], "ref": ref(b, c, m["a"], m["z"]), "kind": m["color"], "text": text[:300]})
                for n in s.notes():
                    out.append({"b": b, "c": c, "a": n["a"], "z": n["z"], "ref": ref(b, c, n["a"], n["z"]) if n["a"] else title(b, c), "kind": "note", "text": n["text"][:300]})
        return sorted(out, key=lambda m: (m["b"], m["c"], m["a"]))

    # ----- finding
    def load(self, version):
        if version not in self.texts:
            rows = []
            for b in BOOKS:
                for c in range(1, len(b.counts) + 1):
                    for v in self.verses(version, b.idx, c):
                        t = v["text"].replace("\n", " ")
                        rows.append((b.idx, c, v["n"], t, t.lower().replace("’", "'")))
            self.texts[version] = rows
        return self.texts[version]

    def place(self, typed):
        """'jn 3:16-18' -> where that is, or None."""
        r = parse_ref(typed)
        if not r or r[0].idx >= len(BOOKS):
            return None
        book, c, a, z = r
        if not 0 < c <= len(book.counts) or a is not None and not 0 < a <= book.counts[c - 1] + 2:
            return None
        z = max(a, min(z or a, book.counts[c - 1] + 2)) if a else None
        return {"b": book.idx, "c": c, "a": a, "z": z, "ref": ref(book.idx, c, a, z) if a else title(book.idx, c)}

    def find(self, typed, version, most=300):
        """Verses with all the words; "words in quotes" have to stand together."""
        low = typed.lower().replace("’", "'").replace("“", '"').replace("”", '"')
        words = [" ".join(q.split()) or w for q, w in re.findall(r'"([^"]+)"?|([^\s"]+)', low)]
        words = [w for w in words if w]
        if not version or not words or len("".join(words)) < 2:
            return {"count": 0, "found": []}
        rx = [re.compile(r"\b" + re.escape(w)) for w in words]  # "love" finds loved, not glove
        hits = [r for r in self.load(version) if all(w in r[4] for w in words) and all(x.search(r[4]) for x in rx)]
        return {"count": len(hits), "words": words, "found": [{"b": b, "c": c, "a": v, "z": v, "ref": ref(b, c, v), "text": t} for b, c, v, t, _ in hits[:most]]}

    def crossrefs(self, b, c, v, version):
        out = []
        for (b1, c1, v1), (b2, c2, v2) in related(b, c, v):
            z = v2 if (b1, c1) == (b2, c2) else v1
            out.append({"b": b1, "c": c1, "a": v1, "z": z, "ref": ref(b1, c1, v1, z), "text": self.quote(version, b1, c1, v1, min(z, v1 + 3))})
        return out

    def mentions(self, vault, b, c):
        """Notes anywhere in the vault that name this chapter, other than Omnia's own Bible folder."""
        book = BOOKS[b]
        words = {w for w in book.words if len(w) > 2} | ({"jhon"} if "john" in book.words else set())
        names = "|".join(sorted((re.escape(w[0].upper()) + re.escape(w[1:]) for w in words), key=len, reverse=True))
        number = rf"(?<!\d){book.num} ?" if book.num else r"(?<![1-3])(?<![1-3] )"
        rx = re.compile(rf"{number}\b(?:{names})\.? {c}(?!\d)")
        out, there, own = [], set(), self.home.resolve()
        for root, dirs, files in os.walk(vault):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and Path(root, d).resolve() != own)
            for f in sorted(files):
                p = Path(root, f)
                if p.suffix.lower() != ".md":
                    continue
                try:
                    st = p.stat()
                    stamp = st.st_mtime_ns, st.st_size
                    if st.st_size > 2_000_000:
                        continue
                    if self.others.get(p, (None,))[0] != stamp:
                        self.others[p] = stamp, self.store.read(p)
                except (OSError, UnicodeDecodeError):
                    continue
                there.add(p)
                line = next((x for x in self.others[p][1].split("\n") if rx.search(x)), None)
                if line is None and not rx.search(p.stem):
                    continue
                at = rx.search(line or "")
                start = max(0, at.start() - 40) if at else 0
                out.append({"file": p.relative_to(vault).as_posix(), "name": p.stem, "text": ("…" if start else "") + (line or "")[start:start + 160].strip()})
        self.others = {p: v for p, v in self.others.items() if p in there}
        return out

    # ----- reading
    def _own(self, name):
        path = self.store.path(f"{FOLDER}/{name}.md")
        try:
            raw = self.store.read(path) if path.exists() else None
        except (OSError, UnicodeDecodeError):
            raise TaskError(f"{FOLDER}/{name}.md cannot be read.")
        return path, raw, shown(raw).split("\n") if raw else []

    def log(self):
        """([(day, b, c)], (plan name, from, to) or None)"""
        reads, plan = [], None
        try:
            lines = self._own("Reading")[2]
        except TaskError:  # state() already says which note it is
            return reads, plan
        for line in lines:
            if (m := READ.fullmatch(line)) and valid_date(m[1]) and (r := match_book_chapter(m[2])) and r[0].idx < 66:
                reads.append((m[1], r[0].idx, r[1]))
            elif (m := PLAN.fullmatch(line)) and m[1] in PLANS and valid_date(m[2]) and valid_date(m[3]):
                plan = m[1], m[2], m[3]
        return reads, plan

    def _write_log(self, change, label):
        path, raw, lines = self._own("Reading")
        lines = change(lines or ["# Bible reading", ""])
        self._save(path, raw, "\n".join(lines), label)
        return label

    def mark_read(self, b, c, on):
        today, name = self.store.today().isoformat(), title(b, c)
        line = f"- {today} {name}"
        if on:
            return self._write_log(lambda ls: [*ls, line], f"Read {name}")
        return self._write_log(lambda ls: [x for x in ls if x.rstrip() != line], f"{name} is not read today")

    def start_plan(self, name, until):
        if name not in PLANS:
            raise TaskError("Choose what to read.")
        today = self.store.today()
        end = parse_date(until, today)
        if not end or end < today:
            raise TaskError(f"“{until}” is not a day to come. Try 31 dec or in 90 days.")

        def change(lines):
            rest = [x for x in lines if not PLAN.fullmatch(x)]
            at = next((i + 1 for i, x in enumerate(rest) if x.startswith("# ")), 0)
            tail = rest[at:]
            while tail and not tail[0].strip():
                tail.pop(0)
            return [*rest[:at], *([""] if at else []), f"Plan: {name} from {today} to {end}", "", *tail]
        return self._write_log(change, f"Started a plan: {name}")

    def stop_plan(self):
        return self._write_log(lambda ls: [x for x in ls if not PLAN.fullmatch(x)], "Stopped the plan")

    def progress(self):
        """What to read today, and how far along everything is."""
        reads, plan = self.log()
        today = self.store.today()
        days = {d for d, _, _ in reads}
        day = today if today.isoformat() in days else today - dt.timedelta(1)
        streak = 0
        while day.isoformat() in days:
            streak, day = streak + 1, day - dt.timedelta(1)
        out = {"streak": streak, "read": sorted({(b, c) for _, b, c in reads}), "total": TOTAL, "plan": None, "plans": list(PLANS)}
        if plan:
            name, start, end = plan
            lo, hi = PLANS[name]
            every = [(b, c) for b in range(lo, hi) for c in range(1, len(BOOKS[b].counts) + 1)]
            before = {(b, c) for d, b, c in reads if start <= d < today.isoformat()}
            now = {(b, c) for d, b, c in reads if d == today.isoformat()}
            left = [x for x in every if x not in before]
            n = (dt.date.fromisoformat(end) - today).days + 1
            over = n < 1
            due = left[:3 if over else math.ceil(len(left) / n)]
            out["plan"] = {"name": name, "start": start, "end": end, "over": over, "all": len(every), "done": len(every) - len([x for x in left if x not in now]),
                           "today": [{"b": b, "c": c, "ref": title(b, c), "done": (b, c) in now} for b, c in due]}
        return out

    # ----- learning by heart
    def memory(self):
        out = []
        for line in self._own("Memorise")[2]:
            m = LEARN.fullmatch(line)
            r = m and match_book_chapter(f"{m[1]} {m[2]}")
            if r and r[0].idx < 66 and valid_date(m[6]):
                a = int(m[3])
                z = max(a, int(m[4] or 0))
                out.append({"raw": line, "b": r[0].idx, "c": r[1], "a": a, "z": z, "ref": ref(r[0].idx, r[1], a, z), "version": m[5], "next": m[6],
                            "step": min(int(m[7]), len(STEPS)), "text": self.quote(m[5], r[0].idx, r[1], a, z)})
        return sorted(out, key=lambda x: x["next"])

    def _memory(self, change, label):
        path, raw, lines = self._own("Memorise")
        self._save(path, raw, "\n".join(change(lines or ["# Verses to know by heart", ""])), label)
        return label

    def memorise(self, b, c, a, z, version):
        name = ref(b, c, a, z)
        if any(m["ref"] == name and m["version"] == version for m in self.memory()):
            raise TaskError(f"{name} is already on your list.")
        if not self.quote(version, b, c, a, z):
            raise TaskError("Choose a verse first.")
        return self._memory(lambda ls: [*ls, f"- {name} ({version}), next {self.store.today()}, step 0"], f"Learning {name}")

    def review(self, raw, knew):
        m = LEARN.fullmatch(raw)
        lines = self._own("Memorise")[2]
        if not m or raw not in lines:
            raise TaskError("That was just changed in Obsidian. Try again.")
        step = min(int(m[7]) + 1, len(STEPS)) if knew else 0
        days = STEPS[step - 1] if step else 1
        day = self.store.today() + dt.timedelta(days)
        new = raw[:m.start(6)] + f"{day}, step {step}"
        name = raw[2:].split(" (")[0]
        return self._memory(lambda ls: [new if x == raw else x for x in ls], f"{name} comes back in {days} day{'s' if days > 1 else ''}")

    def forget(self, raw):
        return self._memory(lambda ls: [x for x in ls if x != raw], f"Took {raw[2:].split(' (')[0]} off the list")
