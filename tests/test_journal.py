import datetime as dt
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from omnia.journal import Journal, merge, parse_past, shown, title, written  # noqa: E402
from omnia.tasks import Store, TaskError  # noqa: E402

MON = dt.date(2026, 12, 28)
TODAY = "2026-12-28"


class Text(unittest.TestCase):
    def test_a_blank_line_first_on_an_empty_page(self):
        self.assertEqual(merge("", "\n", "outside"), "outside\n\n")
        self.assertEqual(merge("", "mine", "outside"), "outside\nmine")

    def test_line_ends_survive(self):
        for raw in ["a\n", "a\n\n", "a\r\nb\r\n", "a\r\n\r\n", ""]:
            self.assertEqual(written(shown(raw), raw), raw)
        self.assertEqual(shown("a"), "a")
        self.assertEqual(shown(None), "")

    def test_title(self):
        for text, want in {"# A *day*\nmore": "A *day*", "\n\n  - [ ] call Sam": "call Sam", "---\ntags: x\n---\n\nReal": "Real",
                           "> 1. quoted": "quoted", "": "", "---\n": "---", "-5 degrees": "-5 degrees", "#tag first": "#tag first",
                           "x" * 300: "x" * 200}.items():
            self.assertEqual(title(text), want, text)

    def test_past(self):
        for s, want in {"yesterday": "2026-12-27", "today": TODAY, "mon": TODAY, "fri": "2026-12-25", "last Friday": "2026-12-25",
                        "24 dec": "2026-12-24", "dec 24": "2026-12-24", "2 jan": "2026-01-02", "29 feb": "2024-02-29", "3 days ago": "2026-12-25",
                        "2 weeks ago": "2026-12-14", "24 dec 2025": "2025-12-24", "2025-01-02": "2025-01-02"}.items():
            self.assertEqual(str(parse_past(s, MON)), want, s)
        for s in ["", "tomorrow", "next week", "in 3 days", "2027-01-05", "5 jan 2027", "quiet day", "next fri", "31 feb"]:
            self.assertIsNone(parse_past(s, MON), s)


class Merge(unittest.TestCase):
    def test_cases(self):
        for base, mine, theirs, want in [
            ("a", "a b", "a", "a b"), ("a", "a", "a c", "a c"), ("a", "a b", "a b", "a b"),
            ("1\n2\n3", "1\n2\n3\n4", "0\n1\n2\n3", "0\n1\n2\n3\n4"),
            ("1\n2\n3", "1\n2 mine\n3", "1\n2 theirs\n3", "1\n2 theirs\n2 mine\n3"),
            ("1\n2\n3", "1\n3", "1\n2\n3\n4", "1\n3\n4"),
            ("", "mine", "theirs", "theirs\nmine"),
            ("Slow", "Slow mor", "top\nSlow", "top\nSlow mor"), ("Slow", "Slow mor", "Slow\nend", "Slow mor\nend"),
            ("Slow", "new\nSlow", "Slower", "new\nSlower"), ("a\nb", "a\nb c", "a\nx\nb", "a\nx\nb c"),
        ]:
            self.assertEqual(merge(base, mine, theirs), want, (base, mine, theirs))

    def test_typing_on_while_lines_come_in(self):
        """The usual case: one end is being typed, the other side adds whole lines. Nothing twice."""
        rnd = random.Random(5)
        for _ in range(2000):
            base = [f"l{i}" for i in range(rnd.randint(1, 5))]
            mine = base[:-1] + [base[-1] + " more", *(["next"] if rnd.random() < .5 else [])]
            theirs, want = list(base), list(mine)
            for k in range(rnd.randint(1, 3)):
                at = rnd.randint(0, len(base) - 1)  # anywhere above the line being typed
                theirs.insert(at, f"o{k}")
                want.insert(at, f"o{k}")
            self.assertEqual(merge(*("\n".join(x) for x in (base, mine, theirs))), "\n".join(want), (base, mine, theirs))

    def test_new_words_are_never_lost(self):
        rnd, n = random.Random(2), 0

        def change(lines, who):
            nonlocal n
            lines, new = list(lines), []
            for _ in range(rnd.randint(1, 3)):
                n += 1
                new.append(f"{who}{n}")
                at = rnd.randint(0, len(lines))
                if rnd.random() < .5 or at == len(lines):
                    lines.insert(at, new[-1])
                else:
                    if lines[at] in new:
                        new.remove(lines[at])
                    lines[at] = new[-1]
            return lines, new
        for _ in range(3000):
            base = [str(rnd.randint(0, 5)) for _ in range(rnd.randint(0, 8))]
            (mine, a), (theirs, b) = change(base, "m"), change(base, "t")
            out = merge(*("\n".join(x) for x in (base, mine, theirs))).split("\n")
            for word in a + b:
                self.assertEqual(out.count(word), 1, (base, mine, theirs, out))


class Notes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name, "Omnia")
        self.dir.mkdir()
        self.store = Store(self.dir, lambda: MON)
        self.log = Journal(self.store)
        self.note = self.dir / "Journal" / f"{TODAY}.md"

    def test_first_entry(self):
        self.assertEqual(self.log.entry(TODAY)["exists"], False)
        self.assertEqual(self.log.save(TODAY, "", "  \n")["exists"], False)  # nothing to keep yet
        self.assertFalse(self.note.parent.exists())
        self.assertEqual(self.log.save(TODAY, "", "Slow morning.\n\nTea."), {"text": "Slow morning.\n\nTea.", "merged": False, "exists": True})
        self.assertEqual(self.note.read_bytes(), b"Slow morning.\n\nTea.\n")
        self.assertEqual(self.log.entry(TODAY)["text"], "Slow morning.\n\nTea.")
        self.assertTrue(self.log.has(TODAY))
        self.assertEqual(self.store.undo_stack, [])

    def test_same_text_is_not_written(self):
        self.log.save(TODAY, "", "a")
        self.note.write_text("a")  # Obsidian leaves the last line end off
        os.utime(self.note, (1, 1))
        self.log.save(TODAY, "a", "a")
        self.assertEqual((self.note.read_text(), self.note.stat().st_mtime), ("a", 1))

    def test_line_ends_and_emptying(self):
        self.log.save(TODAY, "", "a")
        self.note.write_bytes(b"a\r\nb\r\n")
        self.log.save(TODAY, "a\nb", "a\nb\nc")
        self.assertEqual(self.note.read_bytes(), b"a\r\nb\r\nc\r\n")
        self.log.save(TODAY, "a\nb\nc", "")
        self.assertEqual((self.note.read_bytes(), self.log.entries(), self.log.has(TODAY)), (b"", [], False))

    def test_changed_in_obsidian(self):
        self.log.save(TODAY, "", "one\ntwo")
        self.note.write_text("zero\none\ntwo\n")
        self.assertEqual(self.log.save(TODAY, "one\ntwo", "one\ntwo\nthree"), {"text": "zero\none\ntwo\nthree", "merged": True, "exists": True})
        self.assertEqual(self.note.read_text(), "zero\none\ntwo\nthree\n")
        self.note.unlink()
        self.assertEqual(self.log.save(TODAY, "zero", "zero more")["text"], "zero more")

    def test_unreadable_is_left_alone(self):
        self.note.parent.mkdir()
        self.note.write_bytes(b"\xff\xfe")
        self.assertRaises(TaskError, self.log.entry, TODAY)
        self.assertRaises(TaskError, self.log.save, TODAY, "", "x")
        self.assertRaises(TaskError, self.log.add, TODAY, "x")
        self.assertEqual(self.note.read_bytes(), b"\xff\xfe")
        self.assertEqual((self.log.entries(), self.log.has(TODAY)), ([], False))

    def test_folder_gone_or_read_only(self):
        self.dir.rename(self.dir.with_name("Away"))
        self.assertRaises(TaskError, self.log.save, TODAY, "", "x")
        self.assertFalse(self.dir.exists())
        self.dir.with_name("Away").rename(self.dir)
        self.log.save(TODAY, "", "x")
        self.note.chmod(0o444)
        self.assertRaises(TaskError, self.log.save, TODAY, "x", "xy")

    def test_odd_days(self):
        for day in ["2026-02-30", "../../x", "", "28 dec"]:
            self.assertRaises(TaskError, self.log.save, day, "", "x")

    def test_list(self):
        for day, text in {"2026-12-01": "# First", "2026-12-24": "Wrapped presents\nbadly", "2025-12-28": "Rain"}.items():
            self.log.save(day, "", text)
        for name in ["2026-13-01.md", "Ideas.md", "2026-12-02.txt"]:
            (self.note.parent / name).write_text("no")
        self.assertEqual(self.log.entries(), [{"day": "2026-12-24", "title": "Wrapped presents"}, {"day": "2026-12-01", "title": "First"}, {"day": "2025-12-28", "title": "Rain"}])

    def test_add(self):
        self.log.add(TODAY, "  one ")
        self.log.add(TODAY, "two")
        self.assertEqual(self.note.read_text(), "one\ntwo\n")
        self.store.undo()
        self.assertEqual(self.note.read_text(), "one\n")
        self.assertRaises(TaskError, self.log.add, TODAY, " ")

    def test_find(self):
        self.log.save("2026-12-01", "", "x\nThe house was quiet enough to hear the Kettle think about it")
        self.log.save("2026-12-02", "", "kettle broke")
        self.assertEqual([f["day"] for f in self.log.find("kettle")], ["2026-12-02", "2026-12-01"])
        self.assertEqual(self.log.find("house kettle"), [{"day": "2026-12-01", "text": "The house was quiet enough to hear the Kettle think about it"}])
        self.assertEqual(self.log.find("kettle think")[0]["text"], "…enough to hear the Kettle think about it")
        self.assertEqual(self.log.find("nothing here"), [])

    def test_tasks_in_an_entry_are_tasks(self):
        self.log.save(TODAY, "", "Good day\n- [ ] Call Sam 📅 2026-12-29")
        t = self.store.state()["tasks"]
        self.assertEqual([(x["text"], x["file"]) for x in t], [("Call Sam", f"Journal/{TODAY}.md")])
        self.log.save(TODAY, "Good day\n- [ ] Call Sam 📅 2026-12-29", "Good day")
        self.assertEqual(self.store.state()["tasks"], [])
        self.note.unlink()
        self.store.state()
        self.assertEqual(self.store.known, {})


if __name__ == "__main__":
    unittest.main()
