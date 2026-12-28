import datetime as dt
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from omnia.tasks import Line, Store, TaskError, parse_date, parse_entry, parse_note  # noqa: E402

MON = dt.date(2026, 12, 28)


class Lines(unittest.TestCase):
    def test_untouched_lines_survive(self):
        for raw in ["- [ ] Plain", "  * [x] In [[Gilead]] #book 🔼 📅 2026-12-30 ✅ 2026-12-28",
                    "1. [/] Numbered ⏳ 2027-01-01 ^abc-1", "> - [ ] Quoted 🔁 every week 📅 2026-12-30\r",
                    "- [ ] Lunch 🍕 at 12", "- [ ] Id 🆔 ab1 ⛔ cd2,ef3"]:
            self.assertEqual(Line(raw).render(), raw)

    def test_fields(self):
        t = Line("- [ ] Call 📅 2026-12-30 #home ⏫")
        self.assertEqual((t.text, t.get("due"), t.get("priority")), ("Call #home", "2026-12-30", "⏫"))

    def test_note(self):
        note = "- [ ] a\n```\n- [ ] code\n```\n- [-] cancelled\n- [ ]  \n- not a task\n- [X] b\n- [ ] bad 📅 2026-13-40"
        self.assertEqual([(t["text"], t["done"], t["due"]) for t in parse_note(note, "x.md")],
                         [("a", False, None), ("b", True, None), ("bad", False, None)])

    def test_code_blocks(self):
        note = "```inline``` starts this line\n- [ ] a\n```\n```js\n- [ ] code\n```\n- [ ] b\n~~~\n```\n- [ ] code\n~~~\n- [ ] c"
        self.assertEqual([t["text"] for t in parse_note(note, "x.md")], ["a", "b", "c"])


class Dates(unittest.TestCase):
    def test_dates(self):
        for s, want in {"today": "2026-12-28", "Tomorrow": "2026-12-29", "fri": "2027-01-01", "mon": "2027-01-04",
                        "next week": "2027-01-04", "5 jan": "2027-01-05", "jan 5th": "2027-01-05",
                        "28 dec": "2026-12-28", "27 dec": "2027-12-27", "in 2 weeks": "2027-01-11",
                        "29 feb": "2028-02-29", "3 march 2028": "2028-03-03",
                        "Tue 29 Dec": "2026-12-29", "wed 30 dec 2026": "2026-12-30", "tuesday, 5 jan": "2027-01-05", "2027-02-01": "2027-02-01"}.items():
            self.assertEqual(str(parse_date(s, MON)), want, s)
        for s in ["", "soon", "31 feb", "2027-02-31", "may", "friday night"]:
            self.assertIsNone(parse_date(s, MON), s)

    def test_entry(self):
        for s, want in {"Call Sam fri": ("Call Sam", "2027-01-01", False),
                        "Pay rent by 1 jan !": ("Pay rent", "2027-01-01", True),
                        "Pay rent ! tomorrow": ("Pay rent", "2026-12-29", True),
                        "Call Sam tue 29 dec": ("Call Sam", "2026-12-29", False),
                        "Buy sat nav": ("Buy sat nav", None, False),
                        "Friday": ("Friday", None, False), "Wow!": ("Wow!", None, False)}.items():
            e = parse_entry(s, MON)
            self.assertEqual((e["text"], e["due"], e["high"]), want, s)


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.s = Store(self.dir, lambda: MON)
        self.addCleanup(self.tmp.cleanup)

    def put(self, text, name="A.md"):
        (self.dir / name).write_bytes(text.encode())

    def get(self, name="A.md"):
        return (self.dir / name).read_bytes().decode()

    def ref(self, n=0):
        t = self.s.state()["tasks"][n]
        return t["file"], t["line"], t["raw"]

    def test_add(self):
        self.s.add("First", "2027-01-01", True)
        self.s.add("Second\nline")
        self.assertEqual(self.get("Tasks.md"), "# Tasks\n\n- [ ] First ⏫ 📅 2027-01-01\n- [ ] Second line\n")
        self.put("no newline", "Tasks.md")
        self.s.add("x")
        self.assertEqual(self.get("Tasks.md"), "no newline\n- [ ] x\n")
        self.assertRaises(TaskError, self.s.add, "  ")

    def test_toggle_keeps_everything_else(self):
        note = "---\ntags: [x]\n---\r\n\u2028odd\n\n- [ ] A 📅 2026-12-27 ^id\r\n\ttail  "
        self.put(note)
        self.s.toggle(*self.ref())
        self.assertEqual(self.get(), note.replace("[ ] A 📅 2026-12-27", "[x] A 📅 2026-12-27 ✅ 2026-12-28"))
        self.s.toggle(*self.ref())
        self.assertEqual(self.get(), note)

    def test_moved_changed_and_doubled_lines(self):
        self.put("- [ ] A\n- [ ] B\n")
        ref = self.ref(1)
        self.put("new\n- [ ] A\n- [ ] B\n")
        self.s.toggle(*ref)
        self.assertEqual(self.get(), "new\n- [ ] A\n- [x] B ✅ 2026-12-28\n")
        self.assertRaises(TaskError, self.s.toggle, *ref)
        self.put("- [ ] B\n- [ ] B\n")
        self.assertRaises(TaskError, self.s.toggle, "A.md", 9, "- [ ] B")
        self.assertEqual(self.get(), "- [ ] B\n- [ ] B\n")

    def test_edit(self):
        self.put("- [ ] A 🔁 every week 📅 2026-12-27 🔽\n")
        self.s.edit(*self.ref(), "New [[B]]", "fri", False)
        self.assertEqual(self.get(), "- [ ] New [[B]] 🔁 every week 📅 2027-01-01 🔽\n")
        self.s.edit(*self.ref(), "New", "", True)
        self.assertEqual(self.get(), "- [ ] New 🔁 every week ⏫\n")
        self.assertRaises(TaskError, self.s.edit, *self.ref(), "New", "someday", True)
        self.assertRaises(TaskError, self.s.edit, *self.ref(), " ", "", True)

    def test_repeating_task_is_left_alone(self):
        self.put("- [ ] A 🔁 every week 📅 2026-12-27\n")
        self.assertRaises(TaskError, self.s.toggle, *self.ref())
        self.assertIn("[ ]", self.get())

    def test_delete_and_undo(self):
        note = "- [ ] A\n  - [ ] child\n\tnote\n- [ ] B\n"
        self.put(note)
        self.assertIn("2 lines", self.s.delete(*self.ref()))
        self.assertEqual(self.get(), "- [ ] B\n")
        self.s.undo()
        self.assertEqual(self.get(), note)
        self.assertRaises(TaskError, self.s.undo)

    def test_undo_never_overwrites_newer_text(self):
        self.put("- [ ] A\n")
        self.s.toggle(*self.ref())
        self.put(self.get() + "typed in Obsidian\n")
        self.assertRaises(TaskError, self.s.undo)
        self.assertIn("typed in Obsidian", self.get())

    def test_undo_first_add_keeps_the_note(self):
        self.s.add("x")
        self.s.undo()
        self.assertEqual(self.get("Tasks.md"), "# Tasks\n")

    def test_tick_changes_nothing_but_the_tick(self):
        for raw in ["- [ ] Call  twice 📅 2026-12-27 #home ⏫", "- [ ] A   📅  2026-12-27  ^id", "- [ ] #only"]:
            self.put(raw + "\n")
            self.s.toggle(*self.ref())
            got = self.get()
            self.assertEqual(got.replace("[x]", "[ ]").replace(" ✅ 2026-12-28", ""), raw + "\n")
            self.assertTrue(self.s.state()["tasks"][0]["done"])
            self.assertEqual(self.s.state()["tasks"][0]["doneOn"], "2026-12-28", got)
            self.s.toggle(*self.ref())
            self.assertEqual(self.get(), raw + "\n")

    def test_read_only_note_is_respected(self):
        self.put("- [ ] A\n")
        ref = self.ref()
        (self.dir / "A.md").chmod(0o444)
        self.assertRaises(TaskError, self.s.toggle, *ref)
        self.assertEqual(self.get(), "- [ ] A\n")

    def test_failed_undo_can_be_tried_again(self):
        self.put("- [ ] A\n")
        self.s.toggle(*self.ref())
        (self.dir / "A.md").chmod(0o444)
        self.assertRaises(TaskError, self.s.undo)
        (self.dir / "A.md").chmod(0o644)
        self.s.undo()
        self.assertEqual(self.get(), "- [ ] A\n")

    def test_undo_many_steps_across_notes(self):
        self.put("- [ ] A\n")
        self.put("- [ ] B\n", "B.md")
        for n in (0, 1):
            self.s.toggle(*self.ref(n))
        self.s.edit(*self.ref(0), "A2", "", True)
        self.s.add("C")
        for _ in range(4):
            self.s.undo()
        self.assertEqual((self.get(), self.get("B.md")), ("- [ ] A\n", "- [ ] B\n"))

    def test_random_lines_keep_their_words(self):
        rnd = random.Random(1)
        bits = ["Call", "Sam", "📅 2026-12-30", "⏫", "✅ 2026-01-01", "#tag", "[[A|b]]", "🔁 every week", "🍕", "^x", "📅",
                "2026-12-30", "🆔 q1", "!", "`code`", "⏳ 2026-12-29", "é", "[x]"]
        for _ in range(3000):
            raw = "- [ ] " + " ".join(rnd.choices(bits, k=rnd.randint(1, 7)))
            t = Line(raw)
            self.assertEqual(sorted(t.render().split()), sorted(raw.split()), raw)
            self.assertEqual(Line(t.render()).render(), t.render(), raw)

    def test_random_use_can_all_be_undone(self):
        rnd, start = random.Random(2), {"A.md": "# A\r\n- [ ] one 📅 2026-12-29\r\n  - [ ] two\r\n\r\ntext", "B.md": "- [x] three ✅ 2026-12-01\n* [ ] four #t ⏫\n"}
        for _ in range(30):
            for n, t in start.items():
                self.put(t, n)
            (self.dir / "Tasks.md").unlink(missing_ok=True)
            self.s.undo_stack, done = [], 0
            for i in range(20):
                tasks, op = self.s.state()["tasks"], rnd.choice(["add", "toggle", "edit", "delete"])
                if op == "add" or not tasks:
                    self.s.add(f"new {i}", rnd.choice([None, "2027-01-01"]), rnd.random() < .5)
                else:
                    t = rnd.choice(tasks)
                    ref = t["file"], t["line"], t["raw"]
                    if op == "edit":
                        self.s.edit(*ref, f"edit {i}", rnd.choice(["", "fri", "5 jan"]), rnd.random() < .5)
                    else:
                        getattr(self.s, op)(*ref)
            done = len(self.s.undo_stack)
            for _ in range(done):
                self.s.undo()
            self.assertEqual({n: self.get(n) for n in start}, start)

    def test_stays_in_folder(self):
        for bad in ["../x.md", "/etc/passwd", "a.txt"]:
            self.assertRaises(TaskError, self.s.toggle, bad, 0, "- [ ] A")

    def test_hidden_bad_and_missing(self):
        (self.dir / ".trash").mkdir()
        self.put("- [ ] no", ".trash/x.md")
        (self.dir / "bad.md").write_bytes(b"\xff\xfe- [ ] no")
        st = self.s.state()
        self.assertEqual((st["tasks"], st["unread"]), ([], ["bad.md"]))
        gone = Store(self.dir / "gone", lambda: MON)
        self.assertTrue(gone.state()["missing"])
        self.assertRaises(TaskError, gone.add, "x")

    def test_no_temp_files_left(self):
        self.s.add("x")
        self.assertEqual([p.name for p in self.dir.iterdir()], ["Tasks.md"])


if __name__ == "__main__":
    unittest.main()
