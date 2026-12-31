"""Photos by day. The photos themselves are never changed, moved or deleted.

Captions and albums are lines in Photos.md, with each photo's place in the photo folder:

    ## Captions
    - 2026/ridge.jpg: Ridge walk
    ## Album: Walks
    - 2026/ridge.jpg
"""
import datetime as dt
import hashlib
import os
import re
from pathlib import Path

from .journal import shown, written
from .tasks import TaskError

KINDS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tif", ".tiff"}
NOTE = "Photos.md"
NAMED = re.compile(r"(?<!\d)((?:19|20)\d\d)[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?:[-_. T]+(?:at )?([01]\d|2[0-3])[-_.:h]?([0-5]\d))?(?=\D|\d\d|$)")
SIZE = 360


def taken(path, stat):
    """When a photo was taken: from the camera, else its name, else the file's own date."""
    if path.suffix.lower() in (".jpg", ".jpeg", ".tif", ".tiff", ".webp"):
        try:
            from PIL import Image
            with Image.open(path) as im:
                x = im.getexif()
                s = str(x.get_ifd(0x8769).get(36867) or x.get(306) or "")
            return dt.datetime.strptime(s[:16], "%Y:%m:%d %H:%M").strftime("%Y-%m-%d %H:%M")
        except Exception:  # no such data, a damaged file, or no Pillow
            pass
    if m := NAMED.search(path.stem):
        try:
            dt.date(int(m[1]), int(m[2]), int(m[3]))
            return f"{m[1]}-{m[2]}-{m[3]}" + (f" {m[4]}:{m[5]}" if m[4] else "")
        except ValueError:
            pass
    return dt.datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M")


class Pics:
    def __init__(self, store, cache):
        self.store, self.cache = store, Path(cache)
        self.known = {}  # path -> (stamp, when)

    def look(self, folder):
        """Every photo under a folder, newest first. Slow the first time."""
        folder, out, there = Path(folder).expanduser(), [], {}
        for root, dirs, files in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for f in files:
                p = Path(root, f)
                if f.startswith(".") or p.suffix.lower() not in KINDS:
                    continue
                try:
                    s = p.stat()
                except OSError:
                    continue
                stamp = s.st_mtime_ns, s.st_size
                old = self.known.get(p)
                there[p] = old if old and old[0] == stamp else (stamp, taken(p, s))
                when = there[p][1]
                rel = p.relative_to(folder).as_posix()
                out.append({"p": rel, "day": when[:10], "time": when[11:], "shot": bool(re.search(r"screen ?shot|schermafdruk", rel, re.I))})
        self.known = there
        return sorted(out, key=lambda x: (x["day"], x["time"], x["p"]), reverse=True)

    def inside(self, folder, rel):
        folder = Path(folder).expanduser()
        p = folder / rel
        if not p.resolve().is_relative_to(folder.resolve()) or p.suffix.lower() not in KINDS or not p.is_file():
            raise TaskError("That photo is no longer there.")
        return p

    def thumbs(self, folder, rels):
        """Small copies, made once and kept in the cache."""
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf, GLib
        out = {}
        self.cache.mkdir(parents=True, exist_ok=True)
        for rel in rels[:60]:
            try:
                p = self.inside(folder, rel)
                s = p.stat()
                small = self.cache / (hashlib.sha1(f"{p}\n{s.st_mtime_ns}\n{s.st_size}".encode()).hexdigest() + ".jpg")
                if not small.exists():
                    _, w, h = GdkPixbuf.Pixbuf.get_file_info(str(p))
                    big = max(w, h) > SIZE * 2
                    pic = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(p), SIZE * 2, SIZE * 2, True) if big else GdkPixbuf.Pixbuf.new_from_file(str(p))
                    pic = pic.apply_embedded_orientation()
                    if pic.get_has_alpha():
                        pic = pic.composite_color_simple(pic.get_width(), pic.get_height(), GdkPixbuf.InterpType.NEAREST, 255, 16, 0x202020, 0x202020)
                    part = small.with_suffix(f".{os.getpid()}.part")
                    pic.savev(str(part), "jpeg", ["quality"], ["82"])
                    os.replace(part, small)
                out[rel] = small.as_uri()
            except (TaskError, OSError, GLib.Error, AttributeError):
                out[rel] = ""
        return out

    # ----- Photos.md
    def _read(self):
        path = self.store.path(NOTE)
        try:
            raw = self.store.read(path) if path.exists() else None
        except (OSError, UnicodeDecodeError):
            raise TaskError(f"{NOTE} cannot be read.")
        return path, raw, shown(raw).split("\n") if raw else ["# Photos"]

    def notes(self):
        captions, albums, at = {}, {}, None
        try:
            lines = self._read()[2]
        except TaskError:
            lines = []
        for x in lines:
            if x.startswith("## "):
                at = x[3:].strip()
                if at.startswith("Album: "):
                    albums.setdefault(at[7:], [])
            elif x.startswith("- ") and at == "Captions" and (m := re.fullmatch(r"- (.+?\.\w{3,4}): (.+)", x)):
                captions[m[1]] = m[2]
            elif x.startswith("- ") and at and at.startswith("Album: "):
                albums[at[7:]].append(x[2:].strip())
        return {"captions": captions, "albums": [{"name": k, "photos": v} for k, v in albums.items()]}

    def _change(self, heading, line, old, label):
        """Take the lines old() picks out of a section, and put line at its end."""
        path, raw, lines = self._read()
        if heading not in lines:
            if not line:
                return "Nothing changed"
            lines += ["", heading, ""]
        a = lines.index(heading) + 1
        z = next((i for i in range(a, len(lines)) if lines[i].startswith("## ")), len(lines))
        part = [x for x in lines[a:z] if x.strip() and not old(x)] + ([line] if line else [])
        self.store.write(path, raw, written("\n".join([*lines[:a], "", *part, *([""] if z < len(lines) else []), *lines[z:]]), raw), label)
        return label

    def caption(self, rel, text):
        text = re.sub(r"\s+", " ", text).strip()
        return self._change("## Captions", f"- {rel}: {text}" if text else None, lambda x: x.startswith(f"- {rel}: "), "Changed the caption")

    def album(self, name, rel, on):
        name = re.sub(r"\s+", " ", name).strip()
        if not name:
            raise TaskError("An album needs a name.")
        return self._change(f"## Album: {name}", f"- {rel}" if on else None, lambda x: x.strip() == f"- {rel}", f"{'Added to' if on else 'Taken out of'} {name}")
