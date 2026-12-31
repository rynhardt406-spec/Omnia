"""Letterboxd on the film page, in a hidden window, against a made-up profile. Never goes online.

    python3 tests/check_letterboxd.py [width height] [folder for screenshots]
"""
import io
import urllib.error
import zipfile

import gi

from ui import D, app, chk, day as d, drive

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402
from omnia import letterboxd as lb  # noqa: E402
from test_letterboxd import feed  # noqa: E402

pic = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 300, 450)
pic.fill(0x2f6178ff)
PNG = pic.save_to_bufferv("png", [], [])[1]
films = [(1, "Ikiru", 1952, d(-3), "5.0"), (2, "Ran", 1985, d(-1), "")]
offline = False


def get(url, most=0):
    if offline:
        raise OSError("offline")
    if "ltrbxd" in url:
        return PNG
    if url != "https://letterboxd.com/me/rss/":
        raise urllib.error.HTTPError(url, 404, "", {}, None)
    return feed(*films)


lb.get = get
ZIP, DOWN, browsed = D.parent.parent / "export.zip", D.parent.parent / "Down", []
DOWN.mkdir()
with zipfile.ZipFile(ZIP, "w") as z:
    z.writestr("diary.csv", "Date,Name,Year,Letterboxd URI,Rating,Rewatch,Tags,Watched Date\n2020-01-02,Stalker,1979,u,4.5,,,2020-01-01\n")
    z.writestr("watchlist.csv", "Date,Name,Year,Letterboxd URI\n2021-01-01,Columbus,2017,u\n")
app.Bridge.choose_export = lambda self: str(ZIP)
app.Bridge.browse = lambda self, uri: browsed.append(uri)
app.GLib = type("G", (), {"__getattr__": lambda s, n: getattr(REAL, n), "get_user_special_dir": staticmethod(lambda k: str(DOWN))})() if (REAL := app.GLib) else None

read = lambda: (D / "Films.md").read_text() if (D / "Films.md").exists() else ""
is_ = lambda name, want: (lambda r: chk(f"{name}: {r[:260]}", want(r)))
text = "return main.textContent"
btn = lambda t: (f"Q('main button',{t!r}).click()", None)
idle = ("UNTIL", "!LB.busy")
wait = (lambda: None, "WAIT")


def later():
    films.append((3, "Paterson", 2016, d(0), "4.0"))


def drop(on):
    global offline
    offline = on


def fill(name):
    return (f"const f=document.querySelector('.edit');f.querySelector('input').value={name!r};f.requestSubmit()", None)


drive([
    (text, is_("not connected at first", lambda r: "not connected" in r and "Connect your profile" in r)),
    btn("Connect"), fill("not a name!"), wait,
    ("return document.querySelector('.edit .bad').textContent", is_("a wrong name", lambda r: "not a Letterboxd name" in r)),
    fill("nobody"), wait,
    ("return document.querySelector('.edit .bad').textContent", is_("an unknown name", lambda r: "no public profile called nobody" in r)),
    fill("https://letterboxd.com/Me/"), wait, idle,
    (text, is_("connected, films are in", lambda r: "2 new films" in r and "Ikiru" in r and "Disconnect" in r and "Ikiru (1952), 5" in read())),
    ("return [...document.querySelectorAll('.poster img')].map(i=>i.complete&&i.naturalWidth).join()", is_("posters show", lambda r: r == "300,300")),
    (later, "WAIT"), btn("Look now"), wait, idle,
    (text, is_("a new entry comes in", lambda r: "1 new film" in r and "Paterson" in r)),
    btn("Import full history"), wait, idle,
    (text, is_("history and watchlist", lambda r: "1 for the watchlist" in r and "Columbus" in r and "Stalker (1979), 4.5" in read())),
    ("$('undo').click()", None), wait,
    ("return ''", is_("the import can be undone", lambda r: "Stalker" not in read() and "Paterson" in read())),
    ("(async()=>{cmd.focus();cmd.value='Aftersun 2022 4';await suggest();pick=0;await submit()})()", None), wait,
    btn("Send 1 film"), wait, idle,
    ("return ''", is_("send back", lambda r: browsed == ["https://letterboxd.com/import/"] and "Aftersun,2022,4" in next(DOWN.iterdir()).read_text())),
    (lambda: drop(True), "WAIT"), btn("Look now"), wait, idle,
    (text, is_("offline is said, films stay", lambda r: "could not be reached" in r and "Ikiru" in r)),
    (lambda: drop(False), "WAIT"), btn("Look now"), wait, idle,
    ("return [document.documentElement.scrollWidth>innerWidth,...[...document.querySelectorAll('.om-panel')].map(p=>p.scrollWidth>p.clientWidth+1)].join()", is_("fits", lambda r: "true" not in r)),
    ("SHOT", "letterboxd"),
    btn("Disconnect"), wait, idle,
    (text, is_("disconnected, films stay", lambda r: "not connected" in r and "Ikiru" in r)),
], limit=50, start="film")
