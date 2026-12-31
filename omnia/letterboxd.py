"""Films from Letterboxd.

New diary entries come from the public feed of a profile, which holds only
the latest ones. Everything older, and the watchlist, comes from the file Letterboxd
exports. Nothing is sent to Letterboxd but the request for that feed: writing
there needs a partner key, so films go back through their own import page.

A small file remembers how each entry was last brought in. That way a rating
changed there is changed here, but a line edited or deleted here stays that way.
"""
import csv
import hashlib
import io
import json
import os
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .journal import shown, written
from .life import SEEN, WATCH, a_rating
from .tasks import TaskError, valid_date

FILE = "Films.md"
SITE = "https://letterboxd.com"
NS = {"l": "https://letterboxd.com"}
POSTER = re.compile(r'<img src="(https://a\.ltrbxd\.com/[^"\s]+)"')
MOST = 40_000_000


def user_name(s):
    """'dave', '@dave' or the address of a profile -> 'dave'."""
    m = re.fullmatch(r"(?:(?:https?://)?(?:www\.)?letterboxd\.com/|@)?([A-Za-z0-9_]{2,30})/?", s.strip())
    if not m:
        raise TaskError("That is not a Letterboxd name. It is the last part of your profile's address.")
    return m[1].lower()


def get(url, most=5_000_000):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Omnia"}), timeout=15) as r:
        data = r.read(most + 1)
    if len(data) > most:
        raise ValueError("too large")
    return data


def film(title, year, day, rating, **more):
    title = re.sub(r"\s+", " ", title or "").strip()
    year = year if re.fullmatch(r"\d{4}", year or "") else ""
    try:
        rating = a_rating(rating) if rating else None
    except ValueError:
        rating = None
    return {"title": title, "year": year, "day": valid_date(day or "") or "", "rating": rating, **more}


def read_feed(data):
    out = []
    try:
        items = ET.fromstring(data).iter("item")
    except ET.ParseError:
        raise TaskError("Letterboxd sent something Omnia cannot read. Try again later.")
    for x in items:
        of = lambda tag: x.findtext(f"l:{tag}", "", NS)
        f = film(of("filmTitle"), of("filmYear"), of("watchedDate"), of("memberRating"), id=x.findtext("guid", ""))
        p = POSTER.search(x.findtext("description", ""))
        if f["title"] and f["day"]:  # lists, and reviews without a day, are left out
            out.append({**f, "poster": p[1] if p else ""})
    return out


def read_export(path):
    """The diary, the ratings and the watchlist in an export: (seen, to watch)."""
    try:
        with zipfile.ZipFile(path) as z:
            def rows(name):
                info = next((i for i in z.infolist() if i.filename == name), None)
                if not info:
                    return []
                if info.file_size > MOST:
                    raise TaskError("That file is too large to be a Letterboxd export.")
                return list(csv.DictReader(io.StringIO(z.read(info).decode("utf-8-sig"))))
            diary, ratings, watch = rows("diary.csv"), rows("ratings.csv"), rows("watchlist.csv")
    except (zipfile.BadZipFile, OSError, UnicodeDecodeError, csv.Error, RuntimeError):
        raise TaskError("That is not a Letterboxd export. It is a .zip file from Settings, Data, Export your data.")
    seen = [film(r.get("Name"), r.get("Year"), r.get("Watched Date") or r.get("Date"), r.get("Rating")) for r in diary]
    known = {(f["title"].lower(), f["year"]) for f in seen}
    for r in ratings:  # rated without a diary entry: the day it was rated is all there is
        f = film(r.get("Name"), r.get("Year"), r.get("Date"), r.get("Rating"))
        if (f["title"].lower(), f["year"]) not in known:
            seen.append(f)
    seen = [f for f in seen if f["title"] and f["day"]]
    watch = [f for f in (film(r.get("Name"), r.get("Year"), "", "") for r in watch) if f["title"]]
    if not seen and not watch:
        raise TaskError("No films were found in that file.")
    return seen, watch


def line_of(f):
    return (f"- {f['day']} " if f["day"] else "- ") + f["title"] + (f" ({f['year']})" if f["year"] else "") + (f", {f['rating']}" if f["rating"] else "")


def many(n, word="film"):
    return f"{n} {word}{'' if n == 1 else 's'}"


class Letterboxd:
    def __init__(self, store, memory, cache):
        self.store, self.memory, self.cache = store, Path(memory), Path(cache)
        self.kept = None

    def keep(self):
        """{'seen': entry -> line, 'posters': film -> file}"""
        if self.kept is None:
            try:
                k = json.loads(self.memory.read_text())
                self.kept = {"seen": dict(k["seen"]), "posters": dict(k["posters"])}
            except (OSError, ValueError, KeyError, TypeError):
                self.kept = {"seen": {}, "posters": {}}
        return self.kept

    def _save(self):
        try:
            self.memory.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.memory.with_suffix(".part")
            tmp.write_text(json.dumps(self.kept, ensure_ascii=False))
            os.replace(tmp, self.memory)
        except OSError:
            pass  # the next look just compares again

    # ----- slow parts, run in another thread
    def fetch(self, user):
        try:
            found = read_feed(get(f"{SITE}/{user}/rss/"))
        except urllib.error.HTTPError as e:
            raise TaskError(f"Letterboxd has no public profile called {user}." if e.code == 404 else f"Letterboxd did not answer ({e.code}). Try again later.")
        except (OSError, ValueError):
            raise TaskError("Letterboxd could not be reached.")
        with ThreadPoolExecutor(6) as pool:
            for f, file in zip(found, pool.map(self.poster, [f["poster"] for f in found])):
                f["file"] = file
        return found

    def poster(self, url):
        if not url:
            return ""
        file = self.cache / (hashlib.sha1(url.encode()).hexdigest() + ".jpg")
        if not file.exists():
            try:
                data = get(url)
                if not data.startswith((b"\xff\xd8", b"\x89PNG", b"RIFF")):
                    return ""
                self.cache.mkdir(parents=True, exist_ok=True)
                tmp = file.with_suffix(".part")
                tmp.write_bytes(data)
                os.replace(tmp, file)
            except (OSError, ValueError):
                return ""
        return file.name

    # ----- into the note
    def poster_of(self, title, year):
        name = self.keep()["posters"].get(f"{title.lower()}|{year}")
        return (self.cache / name).as_uri() if name and (self.cache / name).is_file() else ""

    def merge(self, seen, watch=(), label=None):
        """Bring films into Films.md in one step. -> how many were new, and how many changed"""
        kept = self.keep()
        path = self.store.path(FILE)
        try:
            raw = self.store.read(path) if path.exists() else None
        except (OSError, UnicodeDecodeError):
            raise TaskError(f"{FILE} cannot be read, so nothing was added.")
        lines = shown(raw).split("\n") if raw is not None else ["# Films", ""]
        at, listed = {}, {}
        for i, x in enumerate(lines):
            if m := SEEN.fullmatch(x):
                at.setdefault((m[2].lower(), m[3] or "", m[1]), i)
            elif m := WATCH.fullmatch(x):
                listed.setdefault((m[1].lower(), m[2] or ""), i)
        where = {x: i for i, x in enumerate(lines)}
        fresh, gone, changed, new = [], set(), 0, dict(kept["seen"])
        for f in sorted(seen, key=lambda f: f["day"]):
            line, name = line_of(f), (f["title"].lower(), f["year"])
            keys = [k for k in (f.get("id"), "|".join([*name, f["day"]])) if k]
            old = next((new[k] for k in keys if k in new), None)
            i = at.get((*name, f["day"]))
            if old is not None:
                if old != line and old in where:  # changed there, not here
                    lines[where[old]] = line
                    where[line] = where.pop(old)
                    changed += 1
            elif i is None:
                fresh.append(line)
                at[(*name, f["day"])] = -1
                if name in listed:
                    gone.add(listed[name])
            elif i >= 0 and f["rating"] and not SEEN.fullmatch(lines[i])[4]:
                lines[i] = line
                changed += 1
            new.update({k: line for k in keys})
            if f.get("file"):
                kept["posters"]["|".join(name)] = f["file"]
        had = {k[:2] for k in at}
        todo = [line_of(f) for f in watch if (n := (f["title"].lower(), f["year"])) not in listed and n not in had and "watch|" + "|".join(n) not in new]
        for f in watch:
            new["watch|" + "|".join((f["title"].lower(), f["year"]))] = line_of(f)
        if fresh or changed or todo:
            lines = [x for i, x in enumerate(lines) if i not in gone]
            while len(lines) > 2 and not lines[-1].strip():
                lines.pop()
            self.store.write(path, raw, written("\n".join([*lines, *fresh, *dict.fromkeys(todo)]), raw), label)
        kept["seen"] = new  # only once the note is written
        self._save()
        return {"new": len(fresh), "changed": changed, "watch": len(todo)}

    # ----- and back
    def unsent(self):
        """Films in the diary here that did not come from Letterboxd."""
        kept, out = self.keep()["seen"], []
        path = self.store.folder / FILE
        there = {k for k in kept if not k.startswith("watch|")}
        try:
            lines = shown(self.store.peek(path)).split("\n") if path.exists() else []
        except (OSError, UnicodeDecodeError):  # state() already says which note it is
            return []
        for x in lines:
            m = SEEN.fullmatch(x)
            if m and valid_date(m[1]) and "|".join([m[2].lower(), m[3] or "", m[1]]) not in there:
                out.append(film(m[2], m[3], m[1], m[4]))
        return out

    def export(self, folder):
        films = self.unsent()
        if not films:
            raise TaskError("Letterboxd already has every film in your diary.")
        file = Path(folder) / f"omnia-films-{self.store.today()}.csv"
        try:
            with open(file, "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["Title", "Year", "Rating", "WatchedDate"])
                w.writerows([x["title"], x["year"], x["rating"] or "", x["day"]] for x in films)
        except OSError as e:
            raise TaskError(f"Could not write {file.name}: {e.strerror}.")
        return file, len(films)
