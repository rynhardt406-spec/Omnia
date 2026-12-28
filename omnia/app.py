"""The Omnia window: a GTK shell around the pages in ui/."""
import json
import os
import sys
import traceback
from pathlib import Path
from urllib.parse import quote

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, Gio, GLib, Gtk, WebKit2  # noqa: E402

from .tasks import Store, TaskError, parse_date, parse_entry  # noqa: E402

APP_ID = "io.github.omnia.Omnia"
UI = Path(__file__).parent / "ui"
CONFIG = Path(os.environ.get("OMNIA_CONFIG") or Path(GLib.get_user_config_dir(), "omnia", "config.json"))
DEFAULTS = {"folder": "~/Documents/Obsidian Vault/Omnia", "theme": "night", "width": 1200, "height": 800}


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


class Bridge:
    """What a page may ask for. Each method's result goes back to the page."""

    def __init__(self, store, config):
        self.store, self.config = store, config

    def state(self):
        v = vault_of(self.store.folder)
        return {**self.store.state(), "folder": str(self.store.folder),
                "vault": v.name if v else None, "theme": self.config["theme"]}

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

    def undo(self):
        return self.store.undo()

    def theme(self, name):
        self.config["theme"] = "day" if name == "day" else "night"
        save_config(self.config)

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


ALLOWED = {n for n in vars(Bridge) if not n.startswith("_")} - {"vault", "obsidian"}


class Page(WebKit2.WebView):
    CHECK_EVERY = 1500  # ms between looks at the notes

    def __init__(self, bridge):
        super().__init__(user_content_manager=WebKit2.UserContentManager())
        self.bridge, self.seen = bridge, None
        m = self.get_user_content_manager()
        m.connect("script-message-received::omnia", self.on_message)
        m.register_script_message_handler("omnia")
        self.connect("decide-policy", self.on_policy)
        self.connect("context-menu", lambda *_: True)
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
        out = {"id": msg["id"]}
        try:
            if msg["do"] not in ALLOWED:
                raise TaskError("Unknown request.")
            out["ok"] = getattr(self.bridge, msg["do"])(*msg["args"])
        except TaskError as e:
            out["error"] = str(e)
        except Exception as e:  # show it rather than leave the page waiting
            traceback.print_exc()
            out["error"] = f"Something went wrong: {e}"
        self.send("reply", out)

    def send(self, name, data):
        self.evaluate_javascript(f"window.omnia&&omnia.{name}({json.dumps(data)})", -1, None, None, None, None)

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
        self.win = None

    def do_activate(self):
        if self.win:
            self.win.present()
            return
        c = self.config = load_config()
        self.win = Gtk.ApplicationWindow(application=self, title="Omnia", icon_name="omnia")
        self.win.set_default_size(int(c["width"]), int(c["height"]))
        self.win.set_size_request(480, 400)
        self.win.add(Page(Bridge(Store(Path(c["folder"]).expanduser()), c)))
        self.win.connect("delete-event", self.on_close)
        self.win.show_all()

    def on_close(self, win, _event):
        if not win.is_maximized():
            self.config["width"], self.config["height"] = win.get_size()
        save_config(self.config)
        return False


def main():
    GLib.set_prgname("omnia")
    GLib.set_application_name("Omnia")
    Gdk.set_program_class("omnia")  # ties the window to its menu icon
    return Omnia().run(sys.argv[:1])
