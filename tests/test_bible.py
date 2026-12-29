import datetime as dt
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from omnia import bible, epub  # noqa: E402
from omnia.bible import Bible, Study, guess, text_file  # noqa: E402
from omnia.canon import BOOKS  # noqa: E402
from omnia.tasks import Store, TaskError  # noqa: E402

KJV = Path(__file__).parents[1] / "data" / "King James Version.epub"
MON = dt.date(2026, 12, 28)
JOHN, PSALMS, JUDE = 42, 18, 64
shared = tempfile.TemporaryDirectory()


def setUpModule():
    """One vault with the whole KJV in it, for the tests that only read it."""
    global B, ADDED
    folder = Path(shared.name, "Vault", "Omnia")
    folder.mkdir(parents=True)
    B = Bible(Store(folder, lambda: MON))
    ADDED = B.add(KJV, "KJV")


def tearDownModule():
    shared.cleanup()


class Text(unittest.TestCase):
    def test_all_of_it_is_there(self):
        self.assertEqual((ADDED["verses"], ADDED["books"], ADDED["thin"], ADDED["missing"]), (31102, 66, [], []))
        self.assertEqual(len(B.load("KJV")), 31102)
        self.assertEqual(len(list((B.home / "KJV").rglob("*.md"))), 1190)
        self.assertEqual([p.name for p in B.home.iterdir()], ["KJV"])
        self.assertEqual(B.versions(), ["KJV"])

    def test_every_verse_reads_back(self):
        src = epub.parse(KJV)["books"]
        for b, chs in src.items():
            for c, vs in chs.items():
                self.assertEqual([(v["n"], v["text"]) for v in B.verses("KJV", b, c)], [(n, bible.plain(x[0])) for n, x in sorted(vs.items())], (b, c))

    def test_sorted_into_folders(self):
        self.assertEqual(text_file("KJV", JOHN, 3), "Bible/KJV/New Testament/6 Gospels and Acts/43 John/John 3 KJV.md")
        self.assertEqual(text_file("KJV", PSALMS, 23), "Bible/KJV/Old Testament/3 Poetry and Wisdom/19 Psalms/Psalm 23 KJV.md")

    def test_the_text_is_not_searched_for_tasks(self):
        self.assertEqual(list(B.store.notes()), [])

    def test_poetry_and_headings(self):
        note = bible.chapter_note("NIV", PSALMS, 23, {1: ("The Lord is my shepherd,<br>I lack <i>nothing</i> &amp; rest.", "A psalm", True), 2: ("He makes me", "", False)})
        self.assertIn("**1** The Lord is my shepherd,\nI lack nothing & rest. ^v1\n", note)
        self.assertEqual(bible.read_chapter(note), [{"n": 1, "text": "The Lord is my shepherd,\nI lack nothing & rest.", "head": "A psalm"}, {"n": 2, "text": "He makes me", "head": ""}])

    def test_adding_goes_wrong(self):
        for path, name in [(KJV, "KJV"), (KJV, "kjv"), (KJV, "Notes"), (KJV, "../x"), (KJV, ""), (KJV, "a/b"), (__file__, "NIV"), ("/nowhere.epub", "NIV")]:
            self.assertRaises(TaskError, B.add, path, name)
        self.assertEqual([p.name for p in B.home.iterdir()], ["KJV"])

    def test_names(self):
        for title, want in {"The Holy Bible, New International Version": "NIV", "NKJV, Holy Bible": "NKJV", "New King James Version Study Bible": "NKJV",
                            "King James (Authorized) Version": "KJV", "World English Bible Updated": "WEB", "NIV Life Application": "NIV", "Holy Bible": "", "ESV Bible": "ESV"}.items():
            self.assertEqual(guess(title), want, title)


class Finding(unittest.TestCase):
    def test_places(self):
        for typed, want in {"jn 3:16": "John 3:16", "John 3:16-18": "John 3:16-18", "ps 23": "Psalm 23", "1 cor 13": "1 Corinthians 13", "jude 5": "Jude 1:5", "gen": "Genesis 1", "rev 22:21": "Revelation 22:21", "1john 4 8": "1 John 4:8"}.items():
            self.assertEqual((B.place(typed) or {}).get("ref"), want, typed)
        for typed in ["john 30", "john 3:99", "love", "in the beginning", "", "3"]:
            self.assertIsNone(B.place(typed), typed)

    def test_words(self):
        r = B.find("so loved world", "KJV")
        self.assertIn("John 3:16", [f["ref"] for f in r["found"]])
        self.assertEqual([f["ref"] for f in B.find('"god so loved"', "KJV")["found"]], ["John 3:16", "1 John 4:11"])
        self.assertGreater(B.find("love", "KJV", 10)["count"], 10)
        self.assertNotIn("glove", str(B.find("love", "KJV")))
        for typed in ["", "a", "zzzz", '"', "(", "[a-"]:
            self.assertEqual(B.find(typed, "KJV")["count"], 0, typed)
        self.assertEqual(B.find("love", "")["count"], 0)

    def test_crossrefs(self):
        refs = B.crossrefs(JOHN, 3, 16, "KJV")
        self.assertIn("Romans 5:8", [r["ref"] for r in refs])
        self.assertTrue(all(r["text"] for r in refs))
        self.assertEqual(B.crossrefs(JOHN, 3, 99, "KJV"), [])
        self.assertEqual(len(bible.verse_ids()), 31102)

    def test_mentions(self):
        vault = B.store.folder.parent
        for name, text in {"3 Jhon.md": "no", "John 3.md": "Born again", "Sermon.md": "x\nWe read John 3:16 and 1 John 4:8", "Other.md": "1 John 3 and John 33 and john 3", "Bible/Jhon 3 b.md": "y"}.items():
            (vault / name).parent.mkdir(exist_ok=True)
            (vault / name).write_text(text)
        self.assertEqual([m["name"] for m in B.mentions(vault, JOHN, 3)], ["John 3", "Sermon", "Jhon 3 b"])
        self.assertEqual([m["name"] for m in B.mentions(vault, 61, 4)], ["Sermon"])
        self.assertEqual([m["name"] for m in B.mentions(vault, 61, 3)], ["Other"])


class Own(unittest.TestCase):
    """Highlights, notes, reading and learning."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name, "Omnia")
        self.dir.mkdir()
        self.day = MON
        self.b = Bible(Store(self.dir, lambda: self.day))
        (self.dir / "Bible").mkdir()
        john = Path(text_file("KJV", JOHN, 3)).parent
        shutil.copytree(B.store.folder / john, self.dir / john)
        shutil.copy(B.home / "KJV/KJV Bible.md", self.dir / "Bible/KJV")
        self.note = self.dir / "Bible/Notes/43 John/John 3 notes.md"

    def marks(self):
        return [(m["color"], m["a"], m["z"], m["phrase"], m["nth"]) for m in self.b.chapter(JOHN, 3, [])["marks"]]

    def hl(self, a, z, color, phrase="", nth=1):
        return self.b.highlight(JOHN, 3, a, z, color, phrase, nth, "KJV")

    def test_highlights(self):
        self.hl(16, 18, "yellow")
        self.hl(17, 17, "green")
        self.assertEqual(self.marks(), [("yellow", 16, 16, "", 1), ("green", 17, 17, "", 1), ("yellow", 18, 18, "", 1)])
        self.hl(17, 17, "yellow")
        self.assertEqual(self.marks(), [("yellow", 16, 18, "", 1)])
        self.assertEqual(self.note.read_text(), "# John 3 notes\n\n## Highlights\n\n- 🟡 [[John 3 KJV#^v16|16-18]]\n")
        self.hl(16, 16, "red", "only begotten  Son")
        self.hl(16, 16, "blue", "his", 2)
        self.assertEqual(self.marks(), [("yellow", 16, 18, "", 1), ("red", 16, 16, "only begotten Son", 1), ("blue", 16, 16, "his", 2)])
        self.assertEqual(self.hl(16, 16, "blue", "his", 2), "Nothing changed")
        self.hl(16, 16, "")
        self.assertEqual(self.marks(), [("yellow", 17, 18, "", 1)])
        self.b.store.undo()
        self.assertEqual(len(self.marks()), 3)
        for bad in [(16, 15, "red"), (0, 0, "red"), (1, 1, "pink")]:
            self.assertRaises(TaskError, self.hl, *bad)
        self.assertRaises(TaskError, self.b.highlight, JOHN, 30, 1, 1, "red", "", 1, "KJV")

    def test_notes(self):
        self.b.save_note(JOHN, 3, 16, 16, "", "Given, not earned.\n\nSee [[Romans 5]]")
        self.b.save_note(JOHN, 3, 0, 0, "", "Nicodemus comes at night")
        self.b.save_note(JOHN, 3, 3, 5, "", "Born again")
        self.hl(16, 16, "yellow")
        self.assertEqual([(n["a"], n["z"], n["text"]) for n in self.b.chapter(JOHN, 3, [])["notes"]],
                         [(0, 0, "Nicodemus comes at night"), (3, 5, "Born again"), (16, 16, "Given, not earned.\n\nSee [[Romans 5]]")])
        self.assertEqual(self.note.read_text(), "# John 3 notes\n\n## Highlights\n\n- 🟡 [[John 3 KJV#^v16|16]]\n\n## Whole chapter\n\nNicodemus comes at night\n\n"
                         "## Verses 3-5\n\nBorn again\n\n## Verse 16\n\nGiven, not earned.\n\nSee [[Romans 5]]\n")
        self.b.save_note(JOHN, 3, 3, 5, "Born again", "")
        self.assertNotIn("3-5", self.note.read_text())
        self.assertEqual([(m["ref"], m["kind"]) for m in self.b.mine("KJV")], [("John 3", "note"), ("John 3:16", "yellow"), ("John 3:16", "note")])
        self.assertTrue(self.b.mine("KJV")[1]["text"].startswith("For God so loved"))

    def test_nothing_is_made_by_looking(self):
        self.b.chapter(JOHN, 3, ["KJV"])
        self.b.save_note(JOHN, 3, 1, 1, "", "  ")
        self.assertFalse(self.note.exists())

    def test_changed_in_obsidian(self):
        self.b.save_note(JOHN, 3, 16, 16, "", "one")
        self.note.write_text("Intro of my own\n\n" + self.note.read_text().replace("one", "zero\none") + "\n## My heading\n\nkeep me\n")
        r = self.b.save_note(JOHN, 3, 16, 16, "one", "one\ntwo")
        text = self.note.read_text()
        self.assertTrue(r["merged"])
        for words in ["Intro of my own", "zero\none\ntwo", "## My heading", "keep me"]:
            self.assertIn(words, text)
        self.hl(1, 1, "green")
        for words in ["Intro of my own", "zero\none\ntwo", "## My heading", "keep me"]:
            self.assertIn(words, self.note.read_text())

    def test_marks_written_by_hand(self):
        s = Study("## Highlights\n- 🟢 3-4\n- 🔴 5 “water” (2)\n- what is this\n## Verse 2\nhi\n## Verse 2\nthere")
        self.assertEqual([(m["color"], m["a"], m["z"], m["phrase"], m["nth"]) for m in s.marks()], [("green", 3, 4, "", 1), ("red", 5, 5, "water", 2)])
        self.assertEqual(s.note(2, 2), "hi\nthere")
        s.set_marks(s.marks(), JOHN, 3)
        self.assertIn("- what is this", s.render())

    def test_a_note_cannot_split_itself(self):
        self.b.save_note(JOHN, 3, 1, 1, "", "a\n## Verse 2\nb\n# Big")
        self.assertEqual([(n["a"], n["text"]) for n in self.b.chapter(JOHN, 3, [])["notes"]], [(1, "a\n### Verse 2\nb\n### Big")])

    def test_damaged_note_is_left_alone(self):
        self.b.save_note(JOHN, 3, 1, 1, "", "a")
        self.note.write_bytes(b"\xff\xfe")
        self.assertRaises(TaskError, self.b.save_note, JOHN, 3, 1, 1, "a", "b")
        self.assertRaises(TaskError, self.hl, 1, 1, "red")
        self.assertEqual(self.note.read_bytes(), b"\xff\xfe")

    def test_reading(self):
        self.b.mark_read(JOHN, 1, True)
        self.day += dt.timedelta(1)
        self.b.mark_read(JOHN, 2, True)
        p = self.b.progress()
        self.assertEqual((p["streak"], p["read"], p["total"]), (2, [(JOHN, 1), (JOHN, 2)], 1189))
        self.b.mark_read(JOHN, 2, False)
        self.assertEqual((self.b.progress()["streak"], self.b.progress()["read"]), (1, [(JOHN, 1)]))
        self.day += dt.timedelta(2)
        self.assertEqual(self.b.progress()["streak"], 0)

    def test_plan(self):
        self.b.mark_read(39, 1, True)
        self.b.start_plan("Gospels", "in 88 days")   # 89 chapters in 89 days
        self.assertEqual([x["ref"] for x in self.b.progress()["plan"]["today"]], ["Matthew 1"])
        self.b.start_plan("Gospels", "in 29 days")
        plan = self.b.progress()["plan"]
        self.assertEqual(([x["ref"] for x in plan["today"]], [x["done"] for x in plan["today"]], plan["all"], plan["done"]), (["Matthew 1", "Matthew 2", "Matthew 3"], [True, False, False], 89, 1))
        self.assertEqual((self.dir / "Bible/Reading.md").read_text(), "# Bible reading\n\nPlan: Gospels from 2026-12-28 to 2027-01-26\n\n- 2026-12-28 Matthew 1\n")
        self.day += dt.timedelta(1)
        self.assertEqual(self.b.progress()["plan"]["today"][0]["ref"], "Matthew 2")
        self.day += dt.timedelta(60)
        self.assertTrue(self.b.progress()["plan"]["over"])
        for bad in [("Gospels", "yesterday"), ("Gospels", ""), ("Nope", "31 dec")]:
            self.assertRaises(TaskError, self.b.start_plan, *bad)
        self.b.stop_plan()
        self.assertIsNone(self.b.progress()["plan"])
        self.assertEqual(len(self.b.progress()["read"]), 1)

    def test_learning(self):
        self.b.memorise(JOHN, 3, 16, 17, "KJV")
        self.assertRaises(TaskError, self.b.memorise, JOHN, 3, 16, 17, "KJV")
        self.assertRaises(TaskError, self.b.memorise, JOHN, 3, 99, 99, "KJV")
        m = self.b.memory()[0]
        self.assertEqual((m["ref"], m["next"], m["step"]), ("John 3:16-17", "2026-12-28", 0))
        self.assertTrue(m["text"].startswith("For God so loved"))
        for day, step in [("2026-12-29", 1), ("2026-12-31", 2), ("2027-01-04", 3)]:
            self.b.review(self.b.memory()[0]["raw"], True)
            self.assertEqual((self.b.memory()[0]["next"], self.b.memory()[0]["step"]), (day, step))
        self.b.review(self.b.memory()[0]["raw"], False)
        self.assertEqual((self.b.memory()[0]["next"], self.b.memory()[0]["step"]), ("2026-12-29", 0))
        self.b.forget(self.b.memory()[0]["raw"])
        self.assertEqual(self.b.memory(), [])


if __name__ == "__main__":
    unittest.main()
