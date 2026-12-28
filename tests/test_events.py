import datetime as dt
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from omnia.events import Calendar, Event, Repeat, parse_clock, parse_event, parse_hours, parse_line, parse_span  # noqa: E402
from omnia.tasks import Store, TaskError  # noqa: E402

MON = dt.date(2026, 12, 28)
D = dt.date.fromisoformat


def rule(s):
    return Repeat.parse(s, MON)


class Words(unittest.TestCase):
    def test_clock(self):
        for s, want in {"9": "09:00", "9:05": "09:05", "14h30": "14:30", "09h00": "09:00", "5pm": "17:00", "12am": "00:00",
                        "12 pm": "12:00", "23:59": "23:59", "8.15": "08:15"}.items():
            self.assertEqual(parse_clock(s), want, s)
        for s in ["", "24:00", "9:60", "13pm", "0am", "noon", "9:5"]:
            self.assertIsNone(parse_clock(s), s)

    def test_hours(self):
        for (a, b), want in {("5", "6pm"): ("17:00", "18:00"), ("11", "1pm"): ("11:00", "13:00"), ("9", "5pm"): ("09:00", "17:00"),
                             ("9", "10am"): ("09:00", "10:00"), ("22:00", "01:00"): ("22:00", "01:00"),
                             ("12", "1pm"): ("12:00", "13:00"), ("9:00", ""): ("09:00", None), ("9:00", "5"): ("09:00", "17:00"),
                             ("14h30", "3"): ("14:30", "15:00"), ("5pm", "9"): ("17:00", "21:00"), ("22:00", "1"): ("22:00", "01:00"),
                             ("10pm", "1"): ("22:00", "01:00"), ("9", "10"): ("09:00", "10:00")}.items():
            self.assertEqual(parse_hours(a, b), want, (a, b))

    def test_span(self):
        self.assertEqual(parse_span("28 dec to 3 jan", MON), (MON, D("2027-01-03")))
        self.assertEqual(parse_span("fri - sun", MON), (D("2027-01-01"), D("2027-01-03")))
        self.assertEqual(parse_span("2026-12-29 to 2026-12-30", MON), (D("2026-12-29"), D("2026-12-30")))
        for s in ["", "soon", "fri to soon", "to fri"]:
            self.assertIsNone(parse_span(s, MON), s)

    def test_entries(self):
        base = D("2026-12-30")
        for s, want in {
            "Dentist tue 9:00-10:00": ("Dentist", "2026-12-29", "09:00", "10:00", ""),
            "Dentist 9am tomorrow": ("Dentist", "2026-12-29", "09:00", "", ""),
            "Dentist": ("Dentist", "2026-12-30", "", "", ""),
            "Braai sat 18h00": ("Braai", "2027-01-02", "18:00", "", ""),
            "Gym at 6": ("Gym", "2026-12-30", "06:00", "", ""),
            "Lunch with Sam 12-1pm 5 jan": ("Lunch with Sam", "2027-01-05", "12:00", "13:00", ""),
            "Cape Town 4 jan to 8 jan": ("Cape Town", "2027-01-04 to 2027-01-08", "", "", ""),
            "COS 212 lecture 10:30 to 11:20 every mon and wed": ("COS 212 lecture", "2026-12-30", "10:30", "11:20", "every week on Monday, Wednesday"),
            "Lecture every mon until 4 jun 8:30": ("Lecture", "2027-01-04", "08:30", "", "every week on Monday until 2027-06-04"),
            "Rent 1 jan every month": ("Rent", "2027-01-01", "", "", "every month"),
            "Standup 9:00 every weekday": ("Standup", "2026-12-30", "09:00", "", "every weekday"),
            "Bins every other fri": ("Bins", "2027-01-01", "", "", "every 2 weeks on Friday"),
            "9:00 Dentist tue": ("Dentist", "2026-12-29", "09:00", "", ""),
            "Read chapters 9-10": ("Read chapters 9-10", "2026-12-30", "", "", ""),
            "COS 212": ("COS 212", "2026-12-30", "", "", ""),
            "Buy 2 may flowers": ("Buy 2 may flowers", "2026-12-30", "", "", ""),
            "9:00": ("9:00", "2026-12-30", "", "", ""),
            "every day": ("every day", "2026-12-30", "", "", ""),
            "Meet 25:00": ("Meet 25:00", "2026-12-30", "", "", ""),
        }.items():
            e = parse_event(s, MON, base)
            self.assertEqual((e["text"], e["when"], e["start"], e["stop"], e["repeat"]), want, s)


class Repeats(unittest.TestCase):
    def test_wording(self):
        for s, want in {"every day": "every day", "Every 2 Weeks on mon": "every 2 weeks on Monday", "weekly": "every week",
                        "every tues, thurs & fri": "every week on Tuesday, Thursday, Friday", "every weekday": "every weekday",
                        "every mon until 2027-02-01": "every week on Monday until 2027-02-01", "every 3 months": "every 3 months",
                        "every mondays and wednesdays": "every week on Monday, Wednesday"}.items():
            self.assertEqual(str(rule(s)), want, s)
            self.assertEqual(rule(want), rule(s))
        for s in ["", "every", "every blue moon", "every 0 days", "every month on monday", "every week until soon", "every week except x"]:
            self.assertIsNone(rule(s), s)

    def test_against_brute_force(self):
        """Compare with the plain definition, checked day by day."""
        rnd = random.Random(4)
        for _ in range(400):
            first = MON + dt.timedelta(rnd.randrange(400))
            days = tuple(sorted(rnd.sample(range(7), rnd.randint(0, 3))))
            unit = rnd.choice(["day", "week", "month", "year"])
            r = Repeat(unit, rnd.randint(1, 4), days if unit == "week" else (), rnd.choice([None, first + dt.timedelta(300)]),
                       (first + dt.timedelta(14),))
            lo = first + dt.timedelta(rnd.randrange(-60, 900))
            hi = lo + dt.timedelta(rnd.randrange(0, 90))

            def on(d):
                if d < first or r.until and d > r.until or d in r.skip:
                    return False
                if unit == "day":
                    return (d - first).days % r.n == 0
                if unit == "week":
                    weeks = ((d - dt.timedelta(d.weekday())) - (first - dt.timedelta(first.weekday()))).days // 7
                    return weeks % r.n == 0 and d.weekday() in (days or (first.weekday(),))
                months = (d.year - first.year) * 12 + d.month - first.month
                return d.day == first.day and months % (r.n * (12 if unit == "year" else 1)) == 0
            want = [d for i in range((hi - lo).days + 1) if on(d := lo + dt.timedelta(i))]
            self.assertEqual(list(r.dates(first, lo, hi)), want, (r, first, lo, hi))

    def test_agrees_with_the_standard_rules(self):
        try:
            from dateutil.rrule import rrulestr
        except ImportError:
            self.skipTest("dateutil not installed")
        for first, s, rr in [("2027-01-31", "every month", "FREQ=MONTHLY"), ("2024-02-29", "every year", "FREQ=YEARLY"),
                             ("2026-12-30", "every 2 weeks on Monday, Wednesday", "FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE")]:
            start = dt.datetime.fromisoformat(first)
            want = [x.date() for x in rrulestr(rr, dtstart=start).between(start, start + dt.timedelta(4000), inc=True)]
            self.assertEqual(list(rule(s).dates(start.date(), start.date(), start.date() + dt.timedelta(4000))), want, s)

    def test_far_future_is_quick(self):
        self.assertEqual(len(list(rule("every day").dates(D("1990-01-01"), D("2090-01-01"), D("2090-01-31")))), 31)


class Lines(unittest.TestCase):
    def test_read_and_write_back(self):
        for raw in ["- 2026-12-29 09:00-10:00 Dentist", "  * 2026-12-29 Party ^id-1", "- 2027-01-04 to 2027-01-08 Cape Town\r",
                    "- 2027-01-04 to 2027-01-06 18:00-12:00 Camp", "- 2026-12-28 22:00-01:00 Film [[Ikiru]] #out  ",
                    "- 2026-12-28 08:30 Class 🔁 every weekday until 2027-06-04 except 2027-01-04, 2027-01-05",
                    "- 2026-12-28 Odd 🔁 every full moon"]:
            head, e, end = parse_line(raw)
            self.assertEqual(head + e.words() + end, raw)

    def test_not_events(self):
        for raw in ["", "- [ ] 2026-12-29 task", "2026-12-29 no bullet", "- 2026-02-30 x", "- 2026-12-29", "- 2026-12-29 09:00",
                    "- 2027-01-08 to 2027-01-04 backwards", "- Dentist 2026-12-29"]:
            self.assertIsNone(parse_line(raw), raw)

    def test_form(self):
        read = lambda *a: Event.read(*a, MON)
        e = read(" Class ", "28 dec", "8h30", "9", "every tue until 1 mar")
        self.assertEqual(e.words(), "2026-12-29 08:30-09:00 Class 🔁 every week on Tuesday until 2027-03-01")
        self.assertEqual(read("a", "fri to sun", "", "", "").words(), "2027-01-01 to 2027-01-03 a")
        self.assertEqual(read("a", "fri", "9:00", "9:00", "").words(), "2027-01-01 09:00 a")
        for bad in [("", "fri", "", "", ""), ("a", "", "", "", ""), ("a", "blah", "", "", ""), ("a", "2027-01-05 to 2027-01-01", "", "", ""),
                    ("a", "fri", "", "9:00", ""), ("a", "fri", "9:99", "", ""), ("a", "fri", "9:00", "late", ""),
                    ("a", "fri", "", "", "sometimes"), ("a", "5 jan", "", "", "every day until 2027-01-01")]:
            self.assertRaises(TaskError, read, *bad)


class Notes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.store = Store(self.dir, lambda: MON)
        self.cal = Calendar(self.store)

    def get(self):
        return (self.dir / "Calendar.md").read_bytes().decode()

    def put(self, s):
        (self.dir / "Calendar.md").write_bytes(s.encode())

    def new(self, text, when="tomorrow", start="", stop="", repeat=""):
        return Event.read(text, when, start, stop, repeat, MON)

    def ref(self, n=0):
        i, raw, _ = self.cal.lines()[0][n]
        return i, raw

    def seen(self, lo, hi):
        return [(e["text"], e["day"]) for e in self.cal.between(D(lo), D(hi))[0]]

    def test_add_keeps_date_order(self):
        for text, when, start in [("C", "5 jan", ""), ("A", "29 dec", "9:00"), ("B", "29 dec", "14:00"), ("A0", "29 dec", ""), ("D", "6 jan", "")]:
            self.cal.add(self.new(text, when, start))
        self.assertEqual(self.get(), "# Calendar\n\n- 2026-12-29 A0\n- 2026-12-29 09:00 A\n- 2026-12-29 14:00 B\n- 2027-01-05 C\n- 2027-01-06 D\n")
        self.assertEqual(self.store.state()["tasks"], [])

    def test_add_into_other_text(self):
        self.put("intro\r\n- 2026-12-28 A\r\n  detail\r\n\r\nend")
        self.cal.add(self.new("B"))
        self.assertEqual(self.get(), "intro\r\n- 2026-12-28 A\r\n  detail\r\n- 2026-12-29 B\r\n\r\nend")
        self.put("- 2026-12-28 A")
        self.cal.add(self.new("B"))
        self.assertEqual(self.get(), "- 2026-12-28 A\n- 2026-12-29 B\n")
        self.put("only words")
        self.cal.add(self.new("B"))
        self.assertEqual(self.get(), "only words\n- 2026-12-29 B\n")

    def test_between(self):
        self.put("- 2026-12-20 to 2026-12-29 Trip\n- 2026-12-28 Class 🔁 every week except 2027-01-04\n- 2026-12-31 Old\n- 2026-13-01 typo\n- 2026-12-29\n- 2026-12-29 09:00\n- 2026-12-29 Odd 🔁 every full moon\n")
        self.assertEqual(self.seen("2026-12-28", "2027-01-18"),
                         [("Trip", "2026-12-20"), ("Class", "2026-12-28"), ("Class", "2027-01-11"), ("Class", "2027-01-18"), ("Old", "2026-12-31"), ("Odd", "2026-12-29")])
        self.assertEqual(self.seen("2026-12-30", "2026-12-30"), [])
        self.assertEqual(self.cal.between(MON, MON)[1], ["Calendar.md line 4"])

    def test_edit_move_skip_delete_undo(self):
        note = "- 2026-12-28 09:00-10:00 A ^x\n\tdetail\n* 2026-12-28 B 🔁 every week except 2027-01-04\ntext"
        self.put(note)
        self.cal.move(*self.ref(0), 3)
        self.assertIn("- 2026-12-31 09:00-10:00 A ^x\n\tdetail\n", self.get())
        self.cal.edit(*self.ref(1), self.new("B2", "28 dec", "8:00", "", "every mon"))
        self.assertIn("* 2026-12-28 08:00 B2 🔁 every week on Monday except 2027-01-04\ntext", self.get())
        self.cal.skip(*self.ref(1), "2027-01-11")
        self.assertIn("except 2027-01-04, 2027-01-11\n", self.get())
        self.assertRaises(TaskError, self.cal.move, *self.ref(1), 1)
        self.assertRaises(TaskError, self.cal.skip, *self.ref(0), "2026-12-31")
        self.assertIn("1 line under it", self.cal.delete(*self.ref(0)))
        self.assertTrue(self.get().startswith("* 2026-12-28"))
        for _ in range(4):
            self.store.undo()
        self.assertEqual(self.get(), note)

    def test_code_blocks_are_left_out(self):
        self.put("```\n- 2026-12-28 Example\n```\n- 2026-12-29 Real\n")
        self.assertEqual(self.seen("2026-12-01", "2027-01-01"), [("Real", "2026-12-29")])
        self.cal.add(self.new("First", "28 dec"))
        self.assertEqual(self.get(), "```\n- 2026-12-28 Example\n```\n- 2026-12-28 First\n- 2026-12-29 Real\n")

    def test_extreme_dates(self):
        self.put("- 0001-01-01 to 9999-12-31 Always 🔁 every 2 years\n- 9999-12-31 End 🔁 every day\n- 2026-12-28 Fine\n")
        self.assertIn(("Fine", "2026-12-28"), self.seen("2026-12-28", "2027-02-01"))
        for when in ["9999-12-31", "9999-12-31 to mon", "0001-01-01"]:
            self.assertRaises(TaskError, self.new, "x", when)
        parse_event("x every fri 9999-12-31", MON, MON)

    def test_end_before_start(self):
        self.assertRaises(TaskError, self.new, "x", "today", "10:00", "9:00")
        self.assertEqual(self.new("x", "today", "22:00", "1:00").stop, "01:00")
        self.assertEqual(Event.read("x", "today", "10:00", "09:00", "", MON, ("10:00", "09:00")).stop, "09:00")

    def test_unchanged_edit_writes_nothing(self):
        self.put("-   2026-12-29  9:00 - 10:00  A\n")
        self.assertEqual(self.cal.edit(*self.ref(), self.new("A", "tomorrow", "9:00", "10:00")), "Nothing changed")
        self.assertEqual(self.get(), "-   2026-12-29  9:00 - 10:00  A\n")

    def test_names_that_look_like_something_else(self):
        for text in ["10:00 club", "to 2027-01-01 x", "x 🔁 every day", "x ^y"]:
            self.assertRaises(TaskError, self.cal.add, self.new(text))
        self.assertFalse((self.dir / "Calendar.md").exists())
        self.cal.add(self.new("10:00 club", start="21:00"))
        self.assertEqual(self.seen("2026-12-29", "2026-12-29"), [("10:00 club", "2026-12-29")])

    def test_changed_outside(self):
        self.put("- 2026-12-29 A\n")
        ref = self.ref()
        self.put("- 2026-12-29 A changed\n")
        self.assertRaises(TaskError, self.cal.delete, *ref)
        self.assertRaises(TaskError, self.cal.move, *ref, 1)
        self.assertEqual(self.get(), "- 2026-12-29 A changed\n")

    def test_first_event_undone(self):
        self.cal.add(self.new("A"))
        self.store.undo()
        self.assertEqual(self.get(), "# Calendar\n")

    def test_tasks_move(self):
        (self.dir / "T.md").write_text("- [ ] a\n- [ ] b ⏳ 2026-12-29 #x\n- [ ] c 📅 2026-12-29 ⏫\n")
        for n in range(3):
            t = self.store.state()["tasks"][n]
            self.store.move(t["file"], t["line"], t["raw"], "2027-01-02")
        self.assertEqual((self.dir / "T.md").read_text(), "- [ ] a 📅 2027-01-02\n- [ ] b #x ⏳ 2027-01-02\n- [ ] c 📅 2027-01-02 ⏫\n")


if __name__ == "__main__":
    unittest.main()
