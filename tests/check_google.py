"""Runs the Google part against a private calendar service with a pretend account.

    python3 tests/check_google.py

Then it does the same through the calendar page, in a hidden window.
It starts its own message bus and settings folder, so real accounts and
calendars are never touched. Nothing here reaches Google.
"""
import datetime as dt
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
from pathlib import Path

ROOT = Path(__file__).parents[1]
CAL = "[Data Source]\nDisplayName={0}\nEnabled=true\nParent={1}\n\n[Calendar]\nBackendName=local\nSelected=true\n"


def outside():
    if not shutil.which("dbus-run-session"):
        sys.exit("needs dbus-run-session")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src = Path(tmp, "config/evolution/sources")
        src.mkdir(parents=True)
        (src / "pretend.source").write_text(
            "[Data Source]\nDisplayName=someone@example.com\nEnabled=true\nParent=\n\n"
            "[Collection]\nBackendName=google\nCalendarEnabled=true\nIdentity=someone@example.com\n")
        (src / "personal.source").write_text(CAL.format("Personal", "pretend"))
        (src / "family.source").write_text(CAL.format("Family", "pretend"))
        (src / "other.source").write_text(CAL.format("Not Google", "local-stub"))
        env = {**os.environ, "INSIDE": "1", "TZ": "", **{f"XDG_{k}_HOME": f"{tmp}/{k.lower()}" for k in ("CONFIG", "CACHE", "DATA", "STATE")}}
        env.pop("TZ")
        p = subprocess.run(["dbus-run-session", "--", sys.executable, "-B", __file__], env=env, timeout=55,
                           stderr=subprocess.PIPE, text=True)
        if p.returncode:
            print(p.stderr[-3000:], file=sys.stderr)
        sys.exit(p.returncode)


def inside():
    sys.path.insert(0, str(ROOT))
    from omnia.events import Event
    from omnia.google import ECal, Google, ICalGLib
    from omnia.tasks import TaskError
    today = dt.date(2026, 12, 28)
    D = dt.date.fromisoformat
    accounts = [{"name": "someone@example.com", "off": False, "expired": False}]
    g = Google(lambda: accounts)
    new = lambda text, when, a="", b="", r="": Event.read(text, when, a, b, r, today)
    fails = []

    def chk(name, got, want):
        print("ok  " if got == want else "FAIL", name, "" if got == want else f"\n     got  {got}\n     want {want}")
        got == want or fails.append(name)

    def refused(name, words, f, *a):
        try:
            f(*a)
            chk(name, "allowed", "refused")
        except TaskError as e:
            chk(name, words in str(e), True)
    look = lambda lo="2026-12-28", hi="2027-01-12", **k: g.look(D(lo), D(hi), **k)
    seen = lambda *a, **k: sorted((e["day"], e["start"], e["stop"], e["text"], e["end"]) for e in look(*a, **k)["events"])
    one = lambda text, day=None: next(e for e in look()["events"] if e["text"] == text and day in (None, e["day"]))
    was = lambda e: Event(e["text"], D(e["day"]), D(e["end"]) if e["end"] != e["day"] else None, e["start"] or None, e["stop"] or None)

    r = look()
    chk("finds only Google calendars", [(c["name"], c["account"], c["write"]) for c in r["calendars"]],
        [("Family", "someone@example.com", True), ("Personal", "someone@example.com", True)])
    chk("ready, no trouble", (r["step"], r["trouble"]), ("ready", []))

    chk("add", g.add("personal", new("Dentist, tooth; 2", "29 dec", "9:00", "10:00"))[0], "Added “Dentist, tooth; 2” to Google")
    g.add("personal", new("No end", "29 dec", "11:00"))
    g.add("family", new("Trip", "4 jan to 8 jan"))
    g.add("personal", new("Party", "31 dec", "22:00", "01:00"))
    g.add("personal", new("Camp", "9 jan to 11 jan", "18:00", "12:00"))
    chk("reads back the same", seen(), [
        ("2026-12-29", "09:00", "10:00", "Dentist, tooth; 2", "2026-12-29"), ("2026-12-29", "11:00", "12:00", "No end", "2026-12-29"),
        ("2026-12-31", "22:00", "01:00", "Party", "2026-12-31"), ("2027-01-04", "", "", "Trip", "2027-01-08"),
        ("2027-01-09", "18:00", "12:00", "Camp", "2027-01-11")])
    chk("one day only", [x[3] for x in seen("2027-01-06", "2027-01-06")], ["Trip"])
    chk("day after is empty", seen("2027-01-01", "2027-01-03"), [])
    chk("hidden calendar", [x[3] for x in seen("2027-01-06", "2027-01-06", hidden=["family"])], [])

    e = one("Dentist, tooth; 2")
    label, undo = g.edit(e, was(e), new("Dentist", "30 dec", "14h30", "15:00"))
    chk("edit", (label, [x for x in seen() if "Dentist" in x[3]]), ("Changed “Dentist”", [("2026-12-30", "14:30", "15:00", "Dentist", "2026-12-30")]))
    undo()
    chk("undo edit", [x for x in seen() if "Dentist" in x[3]], [("2026-12-29", "09:00", "10:00", "Dentist, tooth; 2", "2026-12-29")])
    e = one("Trip")
    _, undo = g.move(e, was(e), 2)
    chk("move", [x for x in seen() if x[3] == "Trip"], [("2027-01-06", "", "", "Trip", "2027-01-10")])
    undo()
    e = one("Party")
    chk("nothing changed", g.edit(e, was(e), was(e)), ("Nothing changed", None))
    _, undo = g.delete(e)
    chk("delete", [x for x in seen() if x[3] == "Party"], [])
    undo()
    chk("undo delete", [x[:3] for x in seen() if x[3] == "Party"], [("2026-12-31", "22:00", "01:00")])
    _, undo = g.add("personal", new("Oops", "29 dec"))
    undo()
    chk("undo add", [x for x in seen() if x[3] == "Oops"], [])

    g.add("personal", new("Lecture", "28 dec", "10:30", "11:20", "every mon and wed until 8 jan"))
    days = lambda t: [x[0] for x in seen() if x[3] == t]
    chk("repeats", days("Lecture"), ["2026-12-28", "2026-12-30", "2027-01-04", "2027-01-06"])
    e = one("Lecture", "2026-12-30")
    _, undo = g.skip(e)
    chk("skip a day", days("Lecture"), ["2026-12-28", "2027-01-04", "2027-01-06"])
    undo()
    chk("undo skip", days("Lecture"), ["2026-12-28", "2026-12-30", "2027-01-04", "2027-01-06"])
    # One day of the series moved by hand, as Google Calendar allows.
    client = g.client("personal")
    zone = g.zone().get_tzid()
    comp = ICalGLib.Component.new_from_string(
        f"BEGIN:VEVENT\r\nUID:{e['uid']}\r\nSUMMARY:Lecture (moved)\r\nRECURRENCE-ID;TZID={zone}:20270104T103000\r\n"
        f"DTSTART;TZID={zone}:20270105T080000\r\nDTEND;TZID={zone}:20270105T085000\r\nEND:VEVENT\r\n")
    g.modify(client, comp)
    chk("a changed day stands alone", (days("Lecture"), days("Lecture (moved)"), one("Lecture (moved)")["repeat"]),
        (["2026-12-28", "2026-12-30", "2027-01-06"], ["2027-01-05"], ""))
    e = one("Lecture")
    refused("series keeps its time", "repeating", g.edit, e, was(e), new("Lecture", "28 dec", "8:00"))
    refused("series is not dragged", "repeats", g.move, e, was(e), 1)
    _, undo = g.edit(e, was(e), new("COS 212", "28 dec", "10:30", "11:20"))
    chk("rename a series, changed day untouched", (days("COS 212"), days("Lecture (moved)")), (["2026-12-28", "2026-12-30", "2027-01-06"], ["2027-01-05"]))
    undo()
    e = one("Lecture (moved)")
    g.edit(e, was(e), new("Lecture (moved)", "7 jan", "8:00", "8:50"))
    chk("move the changed day", (days("Lecture"), days("Lecture (moved)")), (["2026-12-28", "2026-12-30", "2027-01-06"], ["2027-01-07"]))
    _, undo = g.delete(one("Lecture"))
    chk("delete a series", (days("Lecture"), days("Lecture (moved)")), ([], []))
    undo()
    chk("undo delete a series", (days("Lecture"), days("Lecture (moved)")), (["2026-12-28", "2026-12-30", "2027-01-06"], ["2027-01-07"]))
    g.delete(one("Lecture (moved)"))
    chk("delete the changed day", (days("Lecture"), days("Lecture (moved)")), (["2026-12-28", "2026-12-30", "2027-01-06"], []))

    guests = ICalGLib.Component.new_from_string(
        "BEGIN:VEVENT\r\nSUMMARY:Meeting\r\nDTSTART:20261229T060000Z\r\nDTEND:20261229T070000Z\r\nORGANIZER:mailto:a@example.com\r\n"
        "ATTENDEE:mailto:b@example.com\r\nDESCRIPTION:keep me\r\nEND:VEVENT\r\n")
    g.create(client, guests)
    e = one("Meeting")
    chk("UTC shown in local time", e["start"], f"{dt.datetime(2026, 12, 29, 6, tzinfo=dt.timezone.utc).astimezone():%H:%M}")
    chk("guests lock it", "guests" in e["locked"], True)
    for f, a in ((g.edit, (was(e), new("x", "29 dec"))), (g.move, (was(e), 1)), (g.delete, ())):
        refused(f"no {f.__name__} with guests", "guests", f, e, *a)
    refused("gone calendar", "no longer", g.add, "nope", new("x", "29 dec"))
    e = one("No end")
    g.delete(e)
    refused("gone event", "just changed", g.delete, e)

    def offline(_client):
        raise TaskError("offline")
    was_there, real = len(look()["events"]), g.refresh
    g.refresh = lambda client: real(type("Off", (), {"check_refresh_supported": lambda s: True, "refresh_sync": lambda s, c: offline(s)})())
    r = look(ask=True)
    chk("offline still shows what is there", (len(r["events"]), r["trouble"]), (was_there, []))
    g.refresh = real
    for e in g.look(D("2026-12-01"), D("2027-03-01"))["events"]:  # the fixed days above can be the real today, which the page shows
        try:
            g.remove(g.client(e["cal"]), e["uid"], None, ECal.ObjModType.ALL)
        except (GLib.Error, TaskError):  # another day of the same series
            pass
    accounts[0]["expired"] = True
    chk("expired sign-in", look()["step"], "expired")
    h = Google(lambda: [])
    h.sources = lambda: iter(())
    chk("not signed in", h.look(today, today)["step"], "none")
    h.accounts = lambda: [{"name": "x", "off": True, "expired": False}]
    chk("calendar switched off", h.look(today, today)["step"], "off")
    h.accounts = lambda: [{"name": "x", "off": False, "expired": False}]
    chk("waiting for calendars", h.look(today, today)["step"], "waiting")
    print("FAILED " + ", ".join(fails) if fails else "ALL OK")
    return bool(fails)


def through_the_page():
    from ui import chk, day, drive
    from omnia.google import Google
    accounts = [{"name": "someone@example.com", "off": False, "expired": False}]
    msg = "return $('msg').textContent"
    names = "return [...document.querySelectorAll('[data-day] .om-task')].map(r=>r.querySelector('.when').textContent+' '+r.querySelector('.t').textContent+' '+r.querySelector('.om-r').textContent).filter(x=>!x.includes('Lecture')).join('|')"  # left by inside()
    is_ = lambda name, want: (lambda r: chk(f"page: {name}", r == want) or r != want and print("     got ", r))
    fill = lambda *v: "const f=document.querySelector('.edit'),i=f.querySelectorAll('input');" + "".join(f"i[{n}].value={x!r};" for n, x in enumerate(v)) + "f.requestSubmit()"
    typed = lambda s: f"cmd.value={s!r};submit()"
    drive([
        ("go('cal');link()", None),
        ("omnia.woke()", None),
        ("return [...document.querySelectorAll('.pickcal')].map(x=>x.children[1].textContent).join()", is_("calendars appear", "Family,Personal")),
        ("const b=[...document.querySelectorAll('.google button')].find(b=>b.textContent==='Personal');b.click()", None),
        (typed("Swim today 7:00-8:00 every day"), None),
        (msg, is_("add", "Added “Swim” to Google")),
        (typed("Lunch 12:30"), None),
        (names, is_("shown", "07:00–08:00 Swim repeats, Personal|12:30–13:30 Lunch Personal")),
        ("R('Lunch').click()", None),
        (fill("Late lunch", "today", "13:00", "14:00"), None),
        (names, is_("edit", "07:00–08:00 Swim repeats, Personal|13:00–14:00 Late lunch Personal")),
        ("R('Swim').focus();K(document.activeElement,'Delete')", None),
        (names, is_("skip a day", "13:00–14:00 Late lunch Personal")),
        ("$('undo').click()", None),
        ("$('undo').hidden=false;$('undo').click()", None),
        (names, is_("undo twice", "07:00–08:00 Swim repeats, Personal|12:30–13:30 Lunch Personal")),
        (f"pull1(R('Lunch'),document.querySelector('.cell[data-day=\"{day(1)}\"]')||document.querySelector('.month').lastChild)", None),
        (names, is_("drag", "07:00–08:00 Swim repeats, Personal")),
        ("unlink()", None),
        (names, is_("unlink", "")),
    ], Google(lambda: accounts), limit=25)


if __name__ == "__main__":
    if "INSIDE" not in os.environ:
        outside()
    # As in the app: the work happens in a thread while the main loop turns.
    from gi.repository import GLib
    loop, result = GLib.MainLoop(), [1]

    def work():
        try:
            result[0] = inside()
        except Exception:
            traceback.print_exc(file=sys.stdout)
        finally:
            GLib.idle_add(loop.quit)
    threading.Thread(target=work).start()
    loop.run()
    try:
        result[0] or through_the_page()
    except SystemExit as e:
        result[0] = int(e.code)
    sys.stdout.flush()
    os._exit(result[0])
