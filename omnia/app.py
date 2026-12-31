"""The Omnia window: a GTK shell around the pages in ui/."""
import datetime as dt
import json
import os
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from urllib.parse import quote

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, Gio, GLib, Gtk, WebKit2  # noqa: E402

from .bible import Bible, guess  # noqa: E402
from .canon import PROTESTANT, SECTIONS  # noqa: E402
from .events import Calendar, Event, parse_event, squash  # noqa: E402
from .journal import Journal, parse_past  # noqa: E402
from .letterboxd import SITE, Letterboxd, many, read_export, user_name  # noqa: E402
from .life import Life  # noqa: E402
from .pics import Pics  # noqa: E402
from .tasks import Store, TaskError, parse_date, parse_entry  # noqa: E402

APP_ID = "io.github.omnia.Omnia"
UI = Path(__file__).parent / "ui"
CONFIG = Path(os.environ.get("OMNIA_CONFIG") or Path(GLib.get_user_config_dir(), "omnia", "config.json"))
DEFAULTS = {"folder": "~/Documents/Obsidian Vault/Omnia", "theme": "night", "width": 1200, "height": 800,
            "view": "month", "google": False, "hidden": [], "add_to": "note",
            "bible_at": "John 1", "bible": "", "beside": "", "photos": "~/Pictures", "shots": False, "start": "day",
            "letterboxd": ""}
# One for each day, from the best known.
VERSES = """Psalm 90:12|Proverbs 3:5-6|Philippians 4:6-7|Romans 8:28|Isaiah 41:10|Joshua 1:9|Matthew 11:28-29|Psalm 23:1-3|Jeremiah 29:11|John 14:27|
2 Corinthians 5:17|Lamentations 3:22-23|Psalm 46:1|Galatians 5:22-23|Romans 12:2|Hebrews 11:1|Micah 6:8|Psalm 119:105|1 Corinthians 10:13|James 1:5|
Ephesians 2:8-9|Matthew 6:33|Psalm 27:1|Isaiah 40:31|1 Peter 5:7|Colossians 3:23|Psalm 37:4-5|John 15:5|2 Timothy 1:7|Romans 5:8|Proverbs 16:3|
1 John 1:9|Psalm 118:24|Matthew 5:16|Philippians 4:13|Hebrews 4:16|Psalm 34:18|Isaiah 26:3|John 8:12|Romans 15:13|Ecclesiastes 3:1|
1 Thessalonians 5:16-18|Psalm 121:1-2|Proverbs 4:23|John 3:16|Ephesians 4:32|Deuteronomy 31:6|Psalm 139:14|James 4:7|Matthew 7:7|Zephaniah 3:17|
1 Corinthians 13:4-5|Psalm 51:10|Isaiah 43:2|Romans 8:38-39|Hebrews 12:1|Psalm 16:11|John 16:33|Galatians 6:9|Psalm 103:2-4|Revelation 21:4""".replace("\n", "").split("|")


def load_config():
    """Settings from the file, with a default for anything missing or odd."""
    try:
        saved = json.loads(CONFIG.read_text())
    except (OSError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    c = {k: saved[k] if type(saved.get(k)) is type(v) else v for k, v in DEFAULTS.items()}
    c["theme"] = "day" if c["theme"] == "day" else "night"
    c["view"] = "days" if c["view"] == "days" else "month"
    c["hidden"] = [x for x in c["hidden"] if isinstance(x, str)]
    return c


def save_config(c):
    try:
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(c, indent=2) + "\n")
    except OSError as e:
        print("Settings not saved:", e, file=sys.stderr)


def vault_of(folder):
    """The Obsidian vault a folder sits in: the nearest parent with .obsidian."""
    return next((p for p in [folder, *folder.parents] if (p / ".obsidian").is_dir()), None)


class Job:
    """Slow work: run() in the other thread, then done(result) or failed(error) back here."""

    def __init__(self, run, done=lambda r: r, failed=lambda e: None, lane="google"):
        self.run, self.done, self.failed, self.lane = run, done, failed, lane


class Bridge:
    """What a page may ask for. Each method's result goes back to the page."""

    def __init__(self, store, config, google=None):
        self.store, self.config, self._google = store, config, google
        self.cal = Calendar(store)
        self.log = Journal(store)
        self.word = Bible(store)
        self.lives = Life(store, self.word, self.log)
        self.boxd = Letterboxd(store, CONFIG.with_name("letterboxd.json"), Path(GLib.get_user_cache_dir(), "omnia", "posters"))
        self.pictures = Pics(store, Path(GLib.get_user_cache_dir(), "omnia", "photos"))

    def state(self):
        v = vault_of(self.store.folder)
        return {**self.store.state(), "folder": str(self.store.folder), "vault": v.name if v else None,
                "wrote": self.log.has(self.store.today().isoformat()), "word": self._word(),
                **{k: self.config[k] for k in ("theme", "view", "google", "hidden", "add_to", "start", "letterboxd")}}

    def preview(self, text):
        return parse_entry(text, self.store.today())

    def date(self, text):
        d = parse_date(text, self.store.today())
        return d.isoformat() if d else None

    def add(self, text, due, high):
        return self.store.add(text, due, high)

    def toggle(self, file, line, raw):
        return self.store.toggle(file, line, raw)

    def edit(self, file, line, raw, text, when, high):
        return self.store.edit(file, line, raw, text, when, high)

    def delete(self, file, line, raw):
        return self.store.delete(file, line, raw)

    def move(self, file, line, raw, day):
        return self.store.move(file, line, raw, day)

    def undo(self):
        stack = self.store.undo_stack
        if not stack or not callable(stack[-1][0]):
            return self.store.undo()
        last = stack[-1]
        label = last[-1]

        def drop(_=None):
            self.store.undo_stack = [u for u in self.store.undo_stack if u is not last]
            return f"Undone: {label[0].lower() + label[1:]}"
        return Job(last[0], drop, lambda e: None if getattr(e, "again", False) else drop())

    def theme(self, name):
        self._set("theme", "day" if name == "day" else "night")

    # ---------- journal
    def entry(self, day):
        """One day's entry. If it cannot be read the page has to know, so it never writes over it."""
        try:
            return self.log.entry(day)
        except TaskError as e:
            return {"day": day, "text": "", "file": "", "exists": False, "error": str(e)}

    def entries(self):
        return self.log.entries()

    def save_entry(self, day, base, text):
        return self.log.save(day, base, text)

    def add_line(self, day, line):
        return self.log.add(day, line)

    def look_back(self, text):
        """The day some typed words name, if any, and the entries that have them."""
        d = parse_past(text, self.store.today())
        return {"day": d.isoformat() if d else None, "found": self.log.find(text) if len(text) > 1 else []}

    # ---------- Bible
    def _word(self):
        """What the sidebar says: what is left of today's reading, or the open chapter."""
        plan = self.word.progress()["plan"]
        if not plan or plan["over"] or not plan["today"]:
            return self.config["bible_at"]
        left = sum(not x["done"] for x in plan["today"])
        return f"{left} to read" if left else "read today"

    def bible(self):
        """What the page needs once: the books, the versions there are, and where reading stopped."""
        have, place = self.word.versions(), self.word.place(self.config["bible_at"]) or self.word.place("John 1")
        version = self.config["bible"] if self.config["bible"] in have else have[0] if have else ""
        return {"books": [{"name": b.name, "short": b.singular, "counts": b.counts} for b in PROTESTANT], "sections": SECTIONS,
                "versions": have, "version": version, "beside": self.config["beside"] if self.config["beside"] in have else "", "at": place}

    def chapter(self, b, c, version, beside):
        out = self.word.chapter(b, c, [v for v in (version, beside) if v])
        now = {"bible_at": self.word.place(f"{PROTESTANT[b].singular} {c}")["ref"], "bible": version, "beside": beside}
        if any(self.config[k] != v for k, v in now.items()):
            self.config.update(now)
            save_config(self.config)
        return out

    def highlight(self, b, c, a, z, color, phrase, nth, version):
        return self.word.highlight(b, c, a, z, color, phrase, nth, version)

    def save_verse_note(self, b, c, a, z, base, text):
        return self.word.save_note(b, c, a, z, base, text)

    def my_verses(self, version):
        return self.word.mine(version)

    def look_up(self, text, version):
        """The place some typed words name, if any, and the verses that have them."""
        return Job(lambda: {"place": self.word.place(text), **self.word.find(text, version)}, lane="bible")

    def crossrefs(self, b, c, v, version):
        return self.word.crossrefs(b, c, v, version)

    def mentions(self, b, c):
        v = vault_of(self.store.folder.resolve())
        return Job(lambda: self.word.mentions(v, b, c) if v else [], lane="bible")

    def progress(self):
        return self.word.progress()

    def mark_read(self, b, c, on):
        return self.word.mark_read(b, c, on)

    def start_plan(self, name, until):
        return self.word.start_plan(name, until)

    def stop_plan(self):
        return self.word.stop_plan()

    def memory(self):
        return self.word.memory()

    def memorise(self, b, c, a, z, version):
        return self.word.memorise(b, c, a, z, version)

    def review(self, raw, knew):
        return self.word.review(raw, knew)

    def forget(self, raw):
        return self.word.forget(raw)

    def pick_bible(self):
        """Ask for an EPUB. Its name is guessed from the title inside."""
        path = self.choose_epub()
        if not path:
            return None

        def look():
            from .epub import EpubError, open_epub
            try:
                name = open_epub(path)[0]
            except EpubError as e:
                raise TaskError(str(e))
            return {"path": path, "file": Path(path).name, "title": name, "name": guess(name) or guess(Path(path).stem)}
        return Job(look, lane="bible")

    def add_bible(self, path, name):
        return Job(lambda: self.word.add(path, name), lane="bible")

    def copy(self, text):
        board = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        board.set_text(text, -1)
        board.store()

    def choose_epub(self):
        return self.choose_file("Choose a Bible (EPUB)", "EPUB books", ("epub", "EPUB", "Epub"), "application/epub+zip")

    def choose_file(self, title, kind, ends, mime=None):
        app = Gio.Application.get_default()
        d = Gtk.FileChooserNative.new(title, app and app.get_active_window(), Gtk.FileChooserAction.OPEN, "Choose", "Cancel")
        f = Gtk.FileFilter()
        f.set_name(kind)
        if mime:
            f.add_mime_type(mime)
        for end in ends:
            f.add_pattern("*." + end)
        d.add_filter(f)
        path = d.get_filename() if d.run() == Gtk.ResponseType.ACCEPT else None
        d.destroy()
        return path

    # ---------- food, training, films, books, habits
    def life(self, food, gym, lift):
        """Everything those pages show; food and gym are the days they are open at."""
        x, films = self.lives, self.lives.films()
        for f in films["seen"] + films["watch"]:
            f["poster"] = self.boxd.poster_of(f["title"], f["year"])
        films["unsent"] = len(self.boxd.unsent()) if self.config["letterboxd"] else 0
        return {"food": x.food(food), "gym": x.gym(gym, lift), "films": films, "books": x.books(), **x.habits()}

    def verse(self):
        """A verse for today, in the version that is read."""
        have = self.word.versions()
        version = self.config["bible"] if self.config["bible"] in have else have[0] if have else ""
        at = self.word.place(VERSES[self.store.today().toordinal() % len(VERSES)])
        return {**at, "version": version, "text": self.word.quote(version, at["b"], at["c"], at["a"], at["z"]) if version else ""}

    def life_options(self, kind, text, day, file):
        return self.lives.options(kind, text, day, file)

    def life_add(self, kind, day, line):
        return self.lives.add(kind, day, line)

    def life_change(self, kind, ref, text, day):
        return self.lives.change(kind, ref, text, day)

    def life_remove(self, ref):
        return self.lives.remove(ref)

    def water(self, day, n):
        return self.lives.water(day, n)

    def goals(self, kcal, protein, cups):
        return self.lives.goals(kcal, protein, cups)

    def dinner(self, day, text):
        return self.lives.dinner(day, text)

    def buy(self, text):
        return self.lives.buy(text)

    def tidy(self):
        return self.lives.tidy()

    def saw(self, ref, rating):
        return self.lives.saw(ref, rating)

    def add_book(self, title, author, pages, status):
        return self.lives.add_book(title, author, pages, status)

    def set_book(self, file, author, pages, status, rating):
        return self.lives.set_book(file, author, pages, status, rating)

    def read_to(self, file, page, day):
        return self.lives.read_to(file, page, day)

    def quote(self, file, page, text):
        return self.lives.quote(file, page, text)

    def tick(self, name, day, amount):
        return self.lives.tick(name, day, amount)

    # ---------- Letterboxd
    def boxd_link(self, name):
        """Connect a profile, if it is there; with no name, let go of it. The films stay."""
        if not name.strip():
            self._set("letterboxd", "")
            return "Letterboxd is no longer connected"
        user = user_name(name)

        def done(found):
            self._set("letterboxd", user)
            return f"Connected to {user}. " + self._brought(self.boxd.merge(found))
        return Job(lambda: self.boxd.fetch(user), done, lane="boxd")

    def boxd_sync(self):
        user = self.config["letterboxd"]
        if not user:
            raise TaskError("Letterboxd is not connected.")
        return Job(lambda: self.boxd.fetch(user), lambda found: self._brought(self.boxd.merge(found)), lane="boxd")

    def boxd_import(self):
        path = self.choose_export()
        if not path:
            return None
        return Job(lambda: read_export(path), lambda got: self._brought(self.boxd.merge(*got, label="Imported films from Letterboxd")), lane="boxd")

    @staticmethod
    def _brought(n):
        parts = [n["new"] and f"{many(n['new'], 'new film')}", n["changed"] and f"{many(n['changed'], 'rating')} changed", n["watch"] and f"{n['watch']} for the watchlist"]
        return ", ".join(p for p in parts if p) or "No new films"

    def boxd_export(self):
        """Write the films Letterboxd lacks to a file, and open the page that takes it."""
        file, n = self.boxd.export(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD) or Path.home())
        self.browse(SITE + "/import/")
        return f"{many(n)} in Downloads/{file.name}. Choose that file on the page that opened."

    def browse(self, uri):
        try:
            Gio.AppInfo.launch_default_for_uri(uri, None)
        except GLib.Error:
            raise TaskError(f"Your browser could not be opened. Go to {uri}")

    def choose_export(self):
        return self.choose_file("Choose your Letterboxd export (.zip)", "Letterboxd export", ("zip", "ZIP"))

    # ---------- photos
    def photos(self):
        folder = self.config["photos"]
        return Job(lambda: {"folder": folder, "there": Path(folder).expanduser().is_dir(), "shots": self.config["shots"], "photos": self.pictures.look(folder)}, lane="photos")

    def photo_notes(self):
        return self.pictures.notes()

    def thumbs(self, rels):
        folder = self.config["photos"]
        return Job(lambda: self.pictures.thumbs(folder, rels), lane="photos")

    def photo(self, rel):
        return self.pictures.inside(self.config["photos"], rel).resolve().as_uri()

    def open_photo(self, rel):
        try:
            Gio.AppInfo.launch_default_for_uri(self.photo(rel), None)
        except GLib.Error:
            raise TaskError("That photo could not be opened.")

    def caption(self, rel, text):
        return self.pictures.caption(rel, text)

    def album(self, name, rel, on):
        return self.pictures.album(name, rel, on)

    def shots(self, on):
        self._set("shots", bool(on))

    def photo_folder(self):
        path = self.choose_folder()
        if path:
            self._set("photos", path)
        return bool(path)

    def choose_folder(self):
        app = Gio.Application.get_default()
        d = Gtk.FileChooserNative.new("Choose your photo folder", app and app.get_active_window(), Gtk.FileChooserAction.SELECT_FOLDER, "Choose", "Cancel")
        path = d.get_filename() if d.run() == Gtk.ResponseType.ACCEPT else None
        d.destroy()
        return path

    # ---------- calendar
    def events(self, lo, hi):
        today = self.store.today()
        try:
            found, bad = self.cal.between(dt.date.fromisoformat(lo), dt.date.fromisoformat(hi))
            now = self.cal.between(today, today)[0]
        except (OSError, UnicodeDecodeError):  # state() already says which note it is
            found, bad, now = [], [], []
        return {"events": found, "bad": bad, "today": now}

    def preview_event(self, text, day):
        """What typed words mean as an event, and as a task."""
        today = self.store.today()
        t = parse_entry(text, today)
        e = parse_event(squash(text).removesuffix(" !"), today, dt.date.fromisoformat(day))
        if not t["due"]:
            t = {"text": " ".join(filter(None, [e["text"], e["start"]])), "due": e["day"], "high": t["high"]}
        return {"event": e, "task": t}

    def add_event(self, to, text, when, start, stop, repeat):
        e = Event.read(text, when, start, stop, repeat, self.store.today())
        if to == "note":
            return self._landed(e, self.cal.add(e))
        return self._ask(lambda g: g.add(to, e), e)

    def edit_event(self, ref, text, when, start, stop, repeat):
        today = self.store.today()
        if ref["src"] == "google":
            was = self._shown(ref)
            e = Event.read(text, when, start, stop, "", today, (was.start, was.stop))
            return self._ask(lambda g: g.edit(ref, was, e), e)
        old = self.cal.event(ref["raw"])
        odd = old.odd
        keep = odd and squash(repeat) == odd  # a rule Omnia does not know is left as it is
        e = replace(Event.read(text, when, start, stop, "" if keep else repeat, today, (old.start, old.stop)), odd=odd if keep else "")
        return self._landed(e, self.cal.edit(ref["line"], ref["raw"], e))

    def move_event(self, ref, days):
        if ref["src"] == "google":
            was = self._shown(ref)
            return self._ask(lambda g: g.move(ref, was, days))
        return self.cal.move(ref["line"], ref["raw"], days)

    def skip_event(self, ref):
        if ref["src"] == "google":
            return self._ask(lambda g: g.skip(ref))
        return self.cal.skip(ref["line"], ref["raw"], ref["day"])

    def delete_event(self, ref):
        if ref["src"] == "google":
            return self._ask(lambda g: g.delete(ref))
        return self.cal.delete(ref["line"], ref["raw"])

    def view(self, name):
        self._set("view", "days" if name == "days" else "month")

    # ---------- Google
    def google(self, lo, hi, ask):
        """Google's calendars and their events; ask also has it look for news."""
        lo, hi, today = dt.date.fromisoformat(lo), dt.date.fromisoformat(hi), self.store.today()
        hidden = list(self.config["hidden"])

        def run():
            g = self._service()
            r = g.look(lo, hi, hidden, ask)
            near = r["events"] if lo <= today <= hi else g.look(today, today, hidden)["events"]
            r["today"] = [e for e in near if e["day"] <= str(today) <= e["end"]]
            return r
        return Job(run)

    def google_link(self, on):
        self._set("google", bool(on))

    def google_show(self, cal, on):
        self._set("hidden", [c for c in self.config["hidden"] if c != cal] + ([] if on else [cal]))

    def add_to(self, cal):
        self._set("add_to", str(cal))

    def open_accounts(self):
        from .google import open_accounts
        open_accounts()

    def _set(self, name, value):
        self.config[name] = value
        save_config(self.config)

    def _service(self):
        """Loaded only once someone links Google. Always called in the other thread."""
        if not self._google:
            from .google import Google
            self._google = Google()
        return self._google

    def _ask(self, change, e=None):
        """Change something in Google and remember how to undo it."""
        def done(result):
            label, undo = result
            if undo:
                self.store.undo_stack = [*self.store.undo_stack[-49:], (undo, None, None, label)]
            return self._landed(e, label) if e else label
        return Job(lambda: change(self._service()), done)

    @staticmethod
    def _landed(e, said):
        return {"said": said, "day": str(e.day), "end": str(e.last or e.day)}

    @staticmethod
    def _shown(ref):
        """A Google event as the page showed it."""
        day, end = dt.date.fromisoformat(ref["day"]), dt.date.fromisoformat(ref["end"])
        return Event(squash(ref["text"]), day, end if end > day else None, ref["start"] or None, ref["stop"] or None)

    def open_note(self, file):
        self.obsidian(self.store.path(file).relative_to(self.vault()).as_posix())

    def open_link(self, name):
        self.obsidian(name)

    def vault(self):
        v = vault_of(self.store.folder.resolve())
        if not v:
            raise TaskError("This folder is not inside an Obsidian vault.")
        return v

    def obsidian(self, file):
        uri = f"obsidian://open?vault={quote(self.vault().name, safe='')}&file={quote(file, safe='')}"
        try:
            Gio.AppInfo.launch_default_for_uri(uri, None)
        except GLib.Error:
            raise TaskError("Obsidian could not be opened.")


ALLOWED = {n for n in vars(Bridge) if not n.startswith("_")} - {"vault", "obsidian", "choose_epub", "choose_folder", "choose_file", "choose_export", "browse"}


class Page(WebKit2.WebView):
    CHECK_EVERY = 1500  # ms between looks at the notes

    def __init__(self, bridge):
        super().__init__(user_content_manager=WebKit2.UserContentManager())
        self.bridge, self.seen = bridge, None
        self.lanes = {n: ThreadPoolExecutor(1, n) for n in ("google", "bible", "photos", "boxd")}  # so neither waits for the other
        self.unsaved = False  # the last save of a journal entry or a verse note failed
        m = self.get_user_content_manager()
        m.connect("script-message-received::omnia", self.on_message)
        m.register_script_message_handler("omnia")
        self.connect("decide-policy", self.on_policy)
        self.connect("context-menu", lambda _v, _m, _e, hit: not hit.context_is_editable())  # paste, where one can type
        self.connect("web-process-terminated", lambda *_: self.reload())
        self.set_background_color(Gdk.RGBA(0, 0, 0, 1))
        self.load_uri((UI / "index.html").as_uri())
        GLib.timeout_add(self.CHECK_EVERY, self.watch)

    def on_policy(self, _view, decision, kind):
        """Only Omnia's own page ever loads here."""
        if kind == WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            uri = decision.get_navigation_action().get_request().get_uri()
            if uri.split("#")[0] != (UI / "index.html").as_uri():
                decision.ignore()
                return True
        elif kind == WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION:
            decision.ignore()
            return True
        return False

    def on_message(self, _manager, result):
        msg = json.loads(result.get_js_value().to_string())

        def work():
            if msg["do"] not in ALLOWED:
                raise TaskError("Unknown request.")
            return getattr(self.bridge, msg["do"])(*msg["args"])
        self.answer(msg["id"], work, msg["do"] in ("save_entry", "save_verse_note"))

    def answer(self, id, work, saving=False):
        out = {"id": id}
        if saving:
            self.unsaved = True
        try:
            r = work()
            if isinstance(r, Job):
                self.lanes[r.lane].submit(r.run).add_done_callback(lambda f: GLib.idle_add(self.finish, id, r, f))
                return
            out["ok"] = r
            if saving:
                self.unsaved = False
        except TaskError as e:
            out["error"] = str(e)
        except Exception as e:  # show it rather than leave the page waiting
            traceback.print_exc()
            out["error"] = f"Something went wrong: {e}"
        self.send("reply", out)

    def finish(self, id, job, future):
        def work():
            if future.exception():
                job.failed(future.exception())
            return job.done(future.result())
        self.answer(id, work)
        return False

    def send(self, name, data):
        self.evaluate_javascript(f"window.omnia&&omnia.{name}({json.dumps(data)})", -1, None, None, None, None)

    def closing(self, then):
        """Let the page hand over what is still being typed, then go on. A stuck page gets a second."""
        left = [then]
        go = lambda *_: left and left.pop()(self.unsaved) and False
        GLib.timeout_add(1000, go)
        self.evaluate_javascript("window.omnia&&omnia.closing()", -1, None, None, None, go)

    def watch(self):
        """Notice edits made in Obsidian, and midnight."""
        sig = self.bridge.store.signature()
        if sig != self.seen:
            if self.seen is not None:
                self.send("changed", None)
            self.seen = sig
        return True


class Omnia(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID)
        self.win, self.warned = None, False

    def do_activate(self):
        if self.win:
            self.win.present()
            return
        c = self.config = load_config()
        self.win = Gtk.ApplicationWindow(application=self, title="Omnia", icon_name="omnia")
        self.win.set_default_size(int(c["width"]), int(c["height"]))
        self.win.set_size_request(480, 400)
        page = self.page = Page(Bridge(Store(Path(c["folder"]).expanduser()), c))
        self.win.add(page)
        self.win.connect("notify::is-active", lambda w, _: w.is_active() and page.send("woke", None))
        self.win.connect("delete-event", self.on_close)
        self.win.show_all()

    def on_close(self, win, _event):
        if not win.is_maximized():
            self.config["width"], self.config["height"] = win.get_size()
        save_config(self.config)

        def leave(unsaved):
            # Words that could not be saved are shown once more. Closing again lets them go.
            if unsaved and not self.warned:
                self.warned = True
                self.page.send("stuck", None)
                GLib.timeout_add_seconds(30, lambda: setattr(self, "warned", False) or False)
            else:
                win.destroy()
        self.page.closing(leave)
        return True


def main():
    GLib.set_prgname("omnia")
    GLib.set_application_name("Omnia")
    Gdk.set_program_class("omnia")  # ties the window to its menu icon
    return Omnia().run(sys.argv[:1])
