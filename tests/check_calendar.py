"""The calendar page, driven in a hidden window on a throwaway folder.

    python3 tests/check_calendar.py [width height] [folder for screenshots]

Google is a stand-in kept in memory; tests/check_google.py covers the real part.
"""
import datetime as dt
import time

from ui import D, H, W, chk, day as d, drive

from omnia.tasks import TaskError

today = dt.date.today()
in_month = lambda n: (today + dt.timedelta(n)).month == today.month
near = next(n for n in (1, -1) if in_month(n))   # a neighbour in the same month
nice = lambda n: f"{today + dt.timedelta(n):%a} {(today + dt.timedelta(n)).day} {today + dt.timedelta(n):%b}"
(D / "Calendar.md").write_text(f"""# Calendar

- {d(0)} 09:00-10:00 Dentist
- {d(0)} to {d(2)} Cape Town
- {d(-14)} 10:30-11:20 COS 212 lecture 🔁 every week
- {d(0)} 14:00 Coffee with [[Anna]]
- {d(0)} 20:00-21:00 <img src=x onerror=alert(1)> film
- 2026-02-31 Impossible
""")
(D / "Tasks.md").write_text(f"""# Tasks

- [ ] Hand in prac 📅 {d(0)}
- [x] Send rent 📅 {d(0)} ✅ {d(0)}
- [ ] Buy a lamp
- [ ] Very late 📅 {d(-1)}
""")
cal = lambda: (D / "Calendar.md").read_text()
tasks = lambda: (D / "Tasks.md").read_text()


class Pretend:
    """Behaves like omnia.google.Google, from memory."""
    step, fail, slow = "none", None, 0

    def __init__(self):
        self.list = [self.item("Team call", 0, "11:00", "11:30"), self.item("Guests", 0, "12:00", "", locked="This event has guests, so change it in Google Calendar."),
                     self.item("Weekly", 0, "13:00", "13:30", repeat="repeats")]

    @staticmethod
    def item(text, n, start="", stop="", repeat="", locked="", day=None):
        return {"src": "google", "cal": "g1", "where": "Personal", "uid": text, "rid": "", "text": text, "start": start, "stop": stop,
                "repeat": repeat, "locked": locked, "day": day or d(n), "end": day or d(n)}

    def look(self, lo, hi, hidden=(), ask=False):
        time.sleep(self.slow)
        ready = self.step in ("ready", "expired")
        return {"step": self.step, "trouble": [], "calendars": [{"id": "g1", "name": "Personal", "account": "a@example.com", "write": True},
                {"id": "g2", "name": "Holidays", "account": "a@example.com", "write": False}] if ready else [],
                "events": [e for e in self.list if str(lo) <= e["day"] <= str(hi)] if ready and "g1" not in hidden else []}

    def add(self, cal, e):
        time.sleep(self.slow)
        if self.fail:
            raise TaskError(self.fail)
        x = self.item(e.text, 0, e.start or "", e.stop or "", day=str(e.day))
        self.list.append(x)
        return f"Added “{e.text}” to Google", lambda: self.list.remove(x)

    def move(self, ref, was, days):
        x = next(x for x in self.list if x["uid"] == ref["uid"])
        x["day"] = x["end"] = str(was.day + dt.timedelta(days))
        return f"Moved “{was.text}”", None

    def edit(self, ref, was, e):
        x = next(x for x in self.list if x["uid"] == ref["uid"])
        x.update(text=e.text, start=e.start or "", stop=e.stop or "", day=str(e.day), end=str(e.last or e.day))
        return f"Changed “{e.text}”", None

    def skip(self, ref):
        return "Skipped", None

    def delete(self, ref):
        self.list = [x for x in self.list if x["uid"] != ref["uid"]]
        return f"Deleted “{ref['text']}”", None


g = Pretend()
narrow = W < 572
cell = lambda n: f"document.querySelector('.cell[data-day=\"{d(n)}\"]')"
row = lambda n: f"document.querySelector('.day[data-day=\"{d(n)}\"]')"
fill = lambda *v: "const f=document.querySelector('.edit'),i=f.querySelectorAll('input');" + "".join(f"i[{n}].value={x!r};" for n, x in enumerate(v) if x is not None)
msg = "return $('msg').textContent+($('msg').className?'!':'')"
is_ = lambda name, want: (lambda r: chk(f"{name}: {r[:150]}", want(r)))

steps = [
    # --- month
    ("return Q('.side button','CAL').textContent", is_("sidebar names today", lambda r: r.startswith("CAL") and ("next" in r or "today" in r))),
    ("Q('.side button','CAL').click()", None),
    ("return $('title').textContent+'|'+$('code').textContent+'|'+$('msg').textContent", is_("opens on this month", lambda r: r.startswith(f"{today:%B %Y}|CAL"))),
    ("return [document.querySelectorAll('.cell').length%7,document.querySelector('.cell.today').dataset.day,document.querySelector('.cell').getAttribute('data-day'),document.documentElement.scrollWidth>innerWidth,document.querySelector('main').scrollWidth>document.querySelector('main').clientWidth,document.querySelectorAll('img').length].join()",
     is_("whole weeks from Monday, no sideways scroll, text stays text", lambda r: r.startswith("0," + d(0)) and dt.date.fromisoformat(r.split(",")[2]).weekday() == 0 and r.endswith("false,false,0"))),
    ("return [...document.querySelectorAll('[data-day] .om-task')].map(r=>r.querySelector('.t').textContent+'@'+(r.querySelector('.when')?.textContent||'task')).join('|')",
     is_("the day in order, tasks last", lambda r: r.split("|")[0] == "Cape Town@all day" and [x.split("@")[0] for x in r.split("|")][1:] ==
         ["Dentist", "COS 212 lecture", "Coffee with [[Anna]]", "<img src=x onerror=alert(1)> film", "Hand in prac", "Send rent"])),
    ("SHOT", "month"),
    ("return Q('.om-panel','No day yet').textContent", is_("tasks with no day", lambda r: "Buy a lamp" in r and "prac" not in r)),
    ("return document.querySelector('.cell.today').textContent", is_("cell", lambda r: ("more" in r and "Cape Town" in r) if not narrow else "+7" in r)),
    # --- tasks from the calendar
    ("R('Hand in prac').querySelector('input').click()", None),
    (msg, is_("tick a task here", lambda r: f"- [x] Hand in prac 📅 {d(0)} ✅ {d(0)}" in tasks())),
    ("$('undo').click()", None),
    (f"pull1(R('Buy a lamp'),{cell(near)})", None),
    (msg, is_("drag a task onto a day", lambda r: r.startswith("Moved") and f"- [ ] Buy a lamp 📅 {d(near)}" in tasks())),
    ("return document.querySelectorAll('.ghost,.drop,.edit').length+C.sel", is_("drag leaves nothing behind", lambda r: r == "0" + d(0))),
    ("$('undo').click()", None),
    ("return !!Q('.om-panel','No day yet').textContent.includes('lamp')+''", is_("undo puts it back", lambda r: r == "true" and "- [ ] Buy a lamp\n" in tasks())),
    # --- adding
    ("cmd.focus();cmd.value='Gym tomorrow 17h00 to 18h00';suggest()", None),
    ("return menu.textContent", is_("offers", lambda r: "CALAdd “Gym”" in r and "17:00–18:00" in r and "TASKAdd “Gym 17:00” as a task" in r and "exactly as typed" in r)),
    ("SHOT", "offers"),
    ("K(cmd,'Enter')", None),
    (msg + "+C.sel+cmd.value", is_("add by typing, and go there", lambda r: r == f"Added “Gym”{d(1)}" and f"- {d(1)} 17:00-18:00 Gym\n" in cal())),
    ("cmd.value='Read chapter 4';suggest()", None),
    ("K(cmd,'ArrowDown');K(cmd,'Enter')", None),
    (msg, is_("add a task on the chosen day", lambda r: f"- [ ] Read chapter 4 📅 {d(1)}\n" in tasks())),
    ("show(S.today)", None),
    (f"cmd.blur();{cell(near)}.click();{cell(near)}.click()", None),
    ("return document.querySelectorAll('.edit').length+C.sel+document.activeElement.tagName", is_("double click opens a form", lambda r: r == f"1{d(near)}INPUT")),
    ("SHOT", "form"),
    (fill("Braai", None, "25:00") + "f.requestSubmit()", None),
    ("return document.querySelector('.edit .bad').textContent", is_("bad time is explained", lambda r: "25:00" in r)),
    (f"{cell(0)}.click()", None),
    (msg + "+document.querySelector('.edit input').value", is_("typed words are not lost by a click", lambda r: r == "Save or cancel what you are editing first.Braai")),
    (lambda: (D / "Other.md").write_text("- [ ] From Obsidian\n"), "WAIT"),
    ("return document.querySelector('.edit input').value+!!R('From Obsidian')", is_("form survives outside changes", lambda r: r == "Braaitrue")),
    (fill("Braai", None, "18", "9pm") + "f.requestSubmit()", None),
    (msg + "+document.querySelectorAll('.edit').length", is_("form saves", lambda r: r == "Added “Braai”0" and f"- {d(near)} 18:00-21:00 Braai\n" in cal())),
    (f"addOn('{d(near)}')", None),
    ("Q('.edit button','Task').click();" + fill("Pack bags", "tomorrow") + "f.requestSubmit()", None),
    (msg, is_("form makes a task", lambda r: f"- [ ] Pack bags 📅 {d(1)}\n" in tasks())),
    (f"show('{d(near)}')", None),
    ("addOn(C.sel)", None),
    ("K(document.querySelector('.edit'),'Escape')", None),
    ("return document.querySelectorAll('.edit').length+''", is_("Escape closes", lambda r: r == "0")),
    # --- changing
    ("show(S.today)", None),
    ("R('Dentist').click()", None),
    ("return [...document.querySelectorAll('.edit input')].map(i=>i.value).join('|')", is_("editor is filled in", lambda r: r == f"Dentist|{nice(0)}|09:00|10:00|")),
    ("SHOT", "edit"),
    ("document.querySelector('.edit').requestSubmit()", None),
    (msg, is_("saving it untouched changes nothing", lambda r: r == "Nothing changed")),
    ("R('Dentist').click()", None),
    (fill("Dentist again", nice(near), "8:15", "") + "f.requestSubmit()", None),
    (msg + "+C.sel", is_("edit, and follow it", lambda r: r == f"Changed “Dentist again”{d(near)}" and f"- {d(near)} 08:15 Dentist again\n" in cal())),
    (f"pull1(R('Dentist again'),{cell(0)})", None),
    (msg, is_("drag an event", lambda r: f"- {d(0)} 08:15 Dentist again\n" in cal())),
    ("show(S.today)", None),
    (f"pull1(R('COS 212'),{cell(near)})", None),
    (msg, is_("a repeating event is not dragged", lambda r: "repeats" in r and "every week\n" in cal())),
    ("R('COS 212').focus();K(document.activeElement,'Delete')", None),
    (msg + "+!!R('COS 212')", is_("Delete skips one day", lambda r: r.endswith("false") and f"every week except {d(0)}\n" in cal())),
    ("$('undo').click()", None),
    ("R('COS 212').click()", None),
    ("return [...document.querySelectorAll('.edit button')].map(i=>i.textContent).join()", is_("series buttons", lambda r: "Skip this day" in r and "Delete all" in r)),
    ("Q('.edit button','Delete all').click()", None),
    (msg, is_("delete all", lambda r: "COS 212" not in cal())),
    ("$('undo').click()", None),
    ("R('Coffee').click()", None),
    (fill("Coffee mine"), None),
    (lambda: (D / "Calendar.md").write_text(cal().replace("Coffee", "Tea")), "WAIT"),
    ("document.querySelector('.edit').requestSubmit()", None),
    ("return document.querySelector('.edit').textContent", is_("changed in Obsidian meanwhile", lambda r: "changed in Obsidian" in r and "Coffee mine" not in cal())),
    ("closeEdit()", None),
    # --- moving about
    ("document.querySelector('.cell[aria-selected=true]').focus();K(document.activeElement,'ArrowDown');K(document.activeElement,'ArrowRight')", None),
    ("return C.sel+(document.activeElement.dataset.day===C.sel)", is_("arrow keys", lambda r: r == d(8) + "true")),
    ("K(document.body,'t');", None),
    ("K(document.activeElement,'PageDown')", None),
    ("return $('title').textContent+C.sel", is_("next month", lambda r: r.endswith("-01") and not r.startswith(f"{today:%B}"))),
    ("Q('.bar button','Today').click()", None),
    ("return C.sel", is_("back to today", lambda r: r == d(0))),
    # --- days
    ("Q('.bar button','Days').click()", None),
    (f"return [document.querySelector('.day').dataset.day,document.querySelectorAll('.day').length,$('title').textContent,{row(0)}.querySelectorAll('.om-task').length,document.querySelector('main').scrollWidth>document.querySelector('main').clientWidth].join()",
     is_("one row a day from today", lambda r: r.startswith(d(0)) and int(r.split(",")[1]) >= 61 and r.endswith("false"))),
    ("SHOT", "days"),
    ("$('main').scrollTop=1e6", None),
    ("return document.querySelectorAll('.day').length+','+(topDay().d>S.today)", is_("scrolling down adds more days", lambda r: int(r.split(",")[0]) >= 121 and r.endswith("true"))),
    ("window.T=topDay()", None),
    (lambda: (D / "Calendar.md").write_text(cal() + f"- {d(3)} Appears above\n"), "WAIT"),
    ("const t=topDay();return [t.d===T.d,Math.abs(t.y-T.y)<2,!!R('Appears above')].join()", is_("a change above does not move the page", lambda r: r == "true,true,true")),
    ("K(document.body,'t')", None),
    ("return topDay().d", is_("Today scrolls back", lambda r: r == d(0))),
    ("Q('button','Earlier days').click()", None),
    ("return topDay().d+','+document.querySelector('.day').dataset.day", is_("earlier days load above", lambda r: r in (f"{d(0)},{d(-30)}", f"{d(-1)},{d(-30)}"))),
    (f"{row(3)}.querySelector('.plus').click()", None),
    (fill("Market") + "f.requestSubmit()", None),
    (msg, is_("add from a day row", lambda r: f"- {d(3)} Market\n" in cal())),
    (f"pull1(R('Market'),{row(4)})", None),
    (msg, is_("drag between rows", lambda r: f"- {d(4)} Market\n" in cal())),
    ("cmd.value='Far away "+f"{today.year + 2}-03-05"+"';submit()", None),
    ("return topDay().d+R('Far away')?.closest('.day').dataset.day", is_("jumps to a far day", lambda r: r == f"{today.year + 2}-03-05" * 2)),
    ("cmd.blur();show(S.today)", None),
    ("R('Tea').focus();step(1)", None),
    ("return topDay().d+C.sel", is_("next month, with a row in focus", lambda r: r.endswith("-01") and r[:10] == r[10:])),
    ("Q('.bar button','Month').click()", None),
    ("show(S.today)", None),
    # --- Google
    ("Q('.bar button','Link Google').click()", None),
    ("return document.querySelector('.google').textContent", is_("explains signing in", lambda r: "choose Google and sign in" in r)),
    ("SHOT", "google-link"),
    (lambda: setattr(g, "step", "ready"), "WAIT"),
    ("omnia.woke()", None),
    ("return document.querySelector('.google').textContent+!!R('Team call')", is_("linked when the person comes back", lambda r: "Personal" in r and "Holidays" in r and "read-only" in r and r.endswith("true"))),
    ("SHOT", "google"),
    ("Q('.google button','Personal').click()", None),
    ("cmd.value='Haircut 15:00';suggest()", None),
    ("return menu.textContent", is_("offers both calendars", lambda r: r.index("to Personal") < r.index("to Obsidian"))),
    ("submit()", None),
    (msg + "+!!R('Haircut')", is_("add to Google", lambda r: r == "Added “Haircut” to Googletrue" and "Haircut" not in cal())),
    ("$('undo').click()", None),
    (msg + "+!!R('Haircut')", is_("undo in Google", lambda r: r.endswith("false") and r.startswith("Undone"))),
    (lambda: setattr(g, "fail", "Google said no."), "WAIT"),
    ("cmd.value='Haircut 15:00';submit()", None),
    (msg + "+cmd.value", is_("a refusal keeps the words", lambda r: r == "Google said no.!Haircut 15:00")),
    ("cmd.value='';cmd.blur();R('Guests').click()", None),
    (msg + "+document.querySelectorAll('.edit').length", is_("guests stay in Google", lambda r: "guests" in r and r.endswith("0"))),
    ("R('Weekly').click()", None),
    ("return document.querySelectorAll('.edit input').length+document.querySelector('.edit').textContent", is_("a series there takes a new name only", lambda r: r.startswith("1") and "Skip this day" in r)),
    ("closeEdit()", None),
    ("R('Team call').click()", None),
    (fill("Team chat", None, "11:15") + "f.requestSubmit()", None),
    (msg + "+!!R('Team chat')", is_("edit in Google", lambda r: r == "Changed “Team chat”true")),
    (f"pull1(R('Team chat'),{cell(near)})", None),
    (f"show('{d(near)}')", None),
    ("return !!R('Team chat')+''", is_("drag in Google", lambda r: r == "true")),
    (lambda: setattr(g, "slow", 1.2), "WAIT"),
    ("pull();window.t0=performance.now();return ''", None),
    ("R('Buy a lamp').querySelector('input').click();return ''", None),
    (lambda: (setattr(g, "slow", 0), setattr(g, "step", "expired")), "WAIT"),
    ("pull()", None),
    ("return document.querySelector('.google').textContent+Q('.bar button','Google').textContent", is_("asks to sign in again", lambda r: "sign in again" in r and r.endswith("!"))),
    ("document.querySelector('.google input').click()", None),
    ("return !!R('Team chat')+''", is_("hide a calendar", lambda r: r == "false")),
    ("Q('.google button','Unlink').click()", None),
    ("return Q('.bar button','Google').textContent+document.querySelectorAll('.google').length", is_("unlink", lambda r: r == "Link Google Calendar0")),
    # --- the two pages together
    ("cmd.value='task';suggest()", None),
    ("K(cmd,'Enter')", None),
    ("return page+$('code').textContent+!!Q('.om-panel','Next 7 days')", is_("type a page's name to open it", lambda r: r == "taskTASKtrue")),
    ("cmd.focus();cmd.value='Swim tomorrow 7:00';suggest()", None),
    ("return menu.textContent", is_("task page offers an event for a time", lambda r: r.startswith("TASK") and "Add “Swim” as an event" in r)),
    ("K(cmd,'ArrowUp');K(cmd,'Enter')", None),
    (msg, is_("event from the task page", lambda r: f"- {d(1)} 07:00 Swim\n" in cal())),
    ("cmd.blur();go('cal');$('theme').click()", None),
    ("SHOT", "day"),
    (lambda: (D / "Calendar.md").write_text("- " + d(0) + " x 🔁 every day\n" + "".join(f"- {d(i % 300)} 10:00 Event {i}\n" for i in range(1500))), "WAIT"),
    ("setView('days')", None),
    ("const a=performance.now();draw();document.body.offsetHeight;return String(Math.round(performance.now()-a))", is_("a full list redraws in ms", lambda r: r.isdigit() and int(r) < 400)),
]
drive(steps, g)
