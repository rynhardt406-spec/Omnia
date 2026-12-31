import datetime as dt
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from omnia import life  # noqa: E402
from omnia.bible import Bible  # noqa: E402
from omnia.journal import Journal  # noqa: E402
from omnia.life import Life, film_line, food_line, gym_line, typed_day  # noqa: E402
from omnia.pics import Pics, taken  # noqa: E402
from omnia.tasks import Store, TaskError  # noqa: E402

TUE = dt.date(2026, 12, 29)
T = "2026-12-29"


class Words(unittest.TestCase):
    def test_food(self):
        for s, want in {"Oats, banana 430 kcal 18 g": "Oats, banana, 430 kcal, 18 g protein", "oats 430 18": "oats, 430 kcal, 18 g protein", "Oats, 430 kcal, 18 g protein": "Oats, 430 kcal, 18 g protein",
                        "coffee 60": "coffee, 60 kcal", "2 eggs": "2 eggs", "Shake 25 g": "Shake, 25 g protein", "toast": "toast", "7up 140 kcal": "7up, 140 kcal", "Soup 300 kcal 7,5g": "Soup, 300 kcal, 7.5 g protein"}.items():
            self.assertEqual(food_line(s), want, s)

    def test_gym(self):
        for s, want in {"squat 100x5x3": "Squat 100 kg x 5 x 3", "squat 100 5 3": "Squat 100 kg x 5 x 3", "Squat 102,5 kg x 5": "Squat 102.5 kg x 5", "pull-ups x 10 x 3": "Pull-ups x 10 x 3",
                        "Run 5 km 28 min": "Run 5 km 28 min", "Bench press 75×5": "Bench press 75 kg x 5", "Squat 100 kg x 5 x 3": "Squat 100 kg x 5 x 3", "Yoga": "Yoga", "dips x12": "Dips x 12"}.items():
            self.assertEqual(gym_line(s), want, s)
        self.assertEqual(gym_line("bench press 80 5", ["Bench Press"]), "Bench Press 80 kg x 5")

    def test_film(self):
        for s, want in {"Perfect Days 2023 4.5": "Perfect Days (2023), 4.5", "Ikiru (1952), 5": "Ikiru (1952), 5", "Past Lives": "Past Lives", "Apollo 13": "Apollo 13", "1917 2019 4": "1917 (2019), 4", "2001 A Space Odyssey 1968": "2001 A Space Odyssey (1968)"}.items():
            self.assertEqual(film_line(s, True), want, s)
        self.assertEqual(film_line("Tokyo Story 1953 136 min", False), "Tokyo Story (1953), 136 min")
        self.assertEqual(film_line("Toy Story 3", False), "Toy Story 3")

    def test_days(self):
        for s, want in {"Squat 100x5 yesterday": ("Squat 100x5", "2026-12-28"), "Ikiru 5 24 dec": ("Ikiru 5", "2026-12-24"), "Black Friday": ("Black Friday", None), "Run on monday": ("Run", "2026-12-28"),
                        "yesterday": ("yesterday", None), "Oats 3 days ago": ("Oats", "2026-12-26"), "Trip 2027-02-01": ("Trip 2027-02-01", None), "Oats": ("Oats", None)}.items():
            self.assertEqual(typed_day(s, TUE), want, s)


class Notes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name, "Omnia")
        self.dir.mkdir()
        self.now = TUE
        self.store = Store(self.dir, lambda: self.now)
        self.x = Life(self.store, Bible(self.store), Journal(self.store))

    def text(self, name):
        return (self.dir / name).read_text()

    def do(self, kind, typed, i=0, day=None, file=None):
        """What Enter does with the i-th thing offered."""
        what, *args = self.x.options(kind, typed, day, file)[i]["do"]
        return getattr(self.x, {"life_add": "add"}.get(what, what))(*args)

    def test_empty(self):
        self.assertEqual(self.x.food(T)["rows"], [])
        self.assertEqual(self.x.gym(T, "")["lift"], "")
        self.assertEqual((self.x.films(), self.x.books()), ({"seen": [], "watch": []}, []))
        self.assertEqual([h["name"] for h in self.x.habits()["habits"]], ["Read the Bible", "Train", "Write"])
        self.assertEqual(list(self.dir.iterdir()), [])  # looking makes nothing

    def test_food(self):
        self.do("food", "Oats and milk 430 18")
        self.do("food", "Eggs 310 kcal 19 g yesterday")
        self.do("food", "water")
        self.do("food", "water 2")
        self.assertEqual(self.text("Food.md"), "# Food\n\n- 2026-12-29 Oats and milk, 430 kcal, 18 g protein\n- 2026-12-28 Eggs, 310 kcal, 19 g protein\n- 2026-12-29 Water, 3 cups\n")
        f = self.x.food(T)
        self.assertEqual((f["kcal"], f["protein"], f["cups"], len(f["rows"]), f["goal"]["kcal"]), (430, 18, 3, 1, 2300))
        self.assertEqual(self.x.options("food", "oat", None, None)[0]["label"], "Ate Oats and milk, 430 kcal, 18 g protein")  # eaten before
        self.x.water(T, 0)
        self.assertEqual(self.x.food(T)["cups"], 0)
        self.x.goals("2000", "120", "6")
        self.x.goals("2100", "120", "6")
        self.assertEqual(self.text("Food.md").count("Goals:"), 1)
        self.assertEqual(self.x.food(T)["goal"], {"kcal": 2100, "protein": 120, "cups": 6})
        for bad in [("x", 1, 1), (0, 1, 1), ("", "", "")]:
            self.assertRaises(TaskError, self.x.goals, *bad)
        self.assertRaises(TaskError, self.x.water, "2027-01-01", 1)

    def test_change_and_undo(self):
        self.do("food", "Oats 430")
        r = self.x.food(T)["rows"][0]
        ref = {k: r[k] for k in ("file", "line", "raw")}
        self.x.change("food", ref, "Oats 450 20", "yesterday")
        self.assertIn("- 2026-12-28 Oats, 450 kcal, 20 g protein", self.text("Food.md"))
        self.store.undo()
        self.assertIn("- 2026-12-29 Oats, 430 kcal", self.text("Food.md"))
        self.assertRaises(TaskError, self.x.change, "food", ref, "Oats", "someday")
        self.assertRaises(TaskError, self.x.change, "food", ref, "Oats", "2027-02-01")
        self.assertRaises(TaskError, self.x.change, "food", ref, " ", "today")
        self.x.remove(ref)
        self.assertEqual(self.text("Food.md"), "# Food\n\n")
        self.assertRaises(TaskError, self.x.remove, ref)

    def test_dinners_and_shopping(self):
        self.do("food", "thu dinner Salmon 35 min")
        self.x.dinner(T, "Soup")
        self.x.dinner(T, "Lentil soup, 40 min")
        week = {d["day"]: d["dinner"] and (d["dinner"]["text"], d["dinner"]["min"]) for d in self.x.food(T)["week"]}
        self.assertEqual((week["2026-12-31"], week[T], len(week)), (("Salmon", 35), ("Lentil soup", 40), 7))
        self.x.dinner(T, "")
        self.assertEqual(self.text("Dinners.md").count("- 2026"), 1)
        self.do("food", "buy oats")
        self.do("food", "buy eggs")
        self.assertEqual([t["text"] for t in self.store.state()["tasks"]], ["oats", "eggs"])
        t = self.store.state()["tasks"][0]
        self.store.toggle(t["file"], t["line"], t["raw"])
        self.x.tidy()
        self.assertEqual(self.text("Shopping.md"), "# Shopping\n\n- [ ] eggs\n")
        self.assertEqual(self.x.habits()["maps"], [])

    def test_gym(self):
        for d, s in [("2026-12-01", "squat 90x5"), ("2026-12-15", "Squat 95x5x3"), ("2026-12-22", "squat 97.5 5"), (T, "Squat 95x5"), (T, "squat 100x5"), (T, "Romanian deadlift 80x8x2"), (T, "Run 5 km 28 min")]:
            self.do("gym", s, day=d)
        g = self.x.gym(T, "Squat")
        self.assertEqual([(r["text"], r.get("was")) for r in g["rows"]], [("Squat", "last 97.5 x 5"), ("Squat", "new best"), ("Romanian deadlift", "first time"), ("Run 5 km 28 min", None)])
        self.assertEqual(g["volume"], 95 * 5 + 100 * 5 + 80 * 16)
        self.assertEqual(g["curve"], [["2026-12-01", 90, 5], ["2026-12-15", 95, 5], ["2026-12-22", 97.5, 5], [T, 100, 5]])
        self.assertEqual({(b["lift"], b["kg"], b["day"]) for b in g["best"]}, {("Squat", 100, T), ("Romanian deadlift", 80, T)})
        self.assertEqual((g["week"], len(g["recent"])), ([T], 4))
        self.do("gym", "mon 17:30 Legs")
        self.do("gym", "plan wed Push")
        self.assertEqual([(p["wd"], p["time"], p["text"]) for p in self.x.gym(T, "")["plan"]], [(0, "17:30", "Legs"), (2, "", "Push")])
        self.assertEqual(self.x.options("gym", "squ", None, None)[0]["fill"], "Squat 100 kg x 5")
        self.assertRaises(TaskError, self.x.change, "plan", {k: self.x.gym(T, "")["plan"][0][k] for k in ("file", "line", "raw")}, "Legs", None)

    def test_films(self):
        self.do("film", "Ikiru 1952 5 24 dec")
        self.do("film", "Tokyo Story 1953 136 min")
        self.do("film", "Toy Story 3", 1)
        self.assertEqual(self.text("Films.md"), "# Films\n\n- 2026-12-24 Ikiru (1952), 5\n- Tokyo Story (1953), 136 min\n- Toy Story 3\n")
        f = self.x.films()
        self.assertEqual([(x["title"], x["year"], x["rating"]) for x in f["seen"]], [("Ikiru", "1952", 5)])
        self.x.saw({k: f["watch"][0][k] for k in ("file", "line", "raw")}, 4)
        self.assertIn("- 2026-12-29 Tokyo Story (1953), 4\n", self.text("Films.md"))
        self.assertEqual(len(self.x.films()["watch"]), 1)

    def test_books(self):
        self.do("book", "Gilead by Marilynne Robinson 247")
        self.do("book", "Walden", 1)
        self.assertRaises(TaskError, self.x.add_book, "gilead", "", "", "reading")
        self.assertRaises(TaskError, self.x.add_book, "../..", "", "", "reading")
        file = "Books/Gilead.md"
        self.x.read_to(file, 100, "2026-12-28")
        self.do("book", "148", file=file)
        self.do("book", "gilead 150")
        self.do("book", "p. 141 number our days", file=file)
        b = self.x.books()[0]
        self.assertEqual((b["title"], b["author"], b["at"], b["today"], b["pace"], b["left"], b["days"]), ("Gilead", "Marilynne Robinson", 150, 50, 75, 2, {"2026-12-28": 100, T: 50}))
        self.assertEqual([(q["page"], q["text"]) for q in b["quotes"]], [(141, "number our days")])
        self.assertEqual(self.text(file), "# Gilead\n\nAuthor: Marilynne Robinson\nPages: 247\nStatus: reading\nRating:\n\n## Pages read\n\n- 2026-12-28 to page 100\n- 2026-12-29 to page 150\n\n## Highlights\n\n- p. 141 number our days\n\n")
        self.assertRaises(TaskError, self.x.read_to, file, 300, T)
        self.assertRaises(TaskError, self.x.read_to, "Tasks.md", 3, T)
        self.x.read_to(file, 247, T)
        b = next(b for b in self.x.books() if b["title"] == "Gilead")
        self.assertEqual((b["status"], b["finished"]), ("read", T))
        self.x.set_book(file, "M. Robinson", "247", "read", "4.5")
        self.assertEqual(next(b for b in self.x.books() if b["title"] == "Gilead")["rating"], 4.5)
        for bad in [("a", "x", "read", ""), ("a", "1", "gone", ""), ("a", "1", "read", "7"), ("a", "1", "read", "good")]:
            self.assertRaises(TaskError, self.x.set_book, file, *bad)

    def test_a_book_note_of_my_own(self):
        (self.dir / "Books").mkdir()
        (self.dir / "Books/Mine.md").write_text("# Mine\n\nSome thoughts\n")
        self.x.read_to("Books/Mine.md", 20, T)
        self.x.set_book("Books/Mine.md", "Me", "", "reading", "3")
        b = self.x.books()[0]
        self.assertEqual((b["at"], b["author"], b["status"], b["rating"]), (20, "Me", "reading", 3))
        self.assertIn("Some thoughts", self.text("Books/Mine.md"))

    def test_habits(self):
        self.do("heat", "Sleep 8 h")
        self.do("heat", "No sugar")
        self.assertEqual(self.text("Habits.md"), "# Habits\n\n- Read the Bible, from WORD\n- Train, from GYM\n- Write, from LOG\n- Sleep, 8 h\n- No sugar\n")
        self.do("heat", "sleep 7.5")
        self.do("heat", "no sugar yesterday")
        self.do("heat", "no sugar")
        h = {h["name"]: h for h in self.x.habits()["habits"]}
        self.assertEqual((h["Sleep"]["days"], h["No sugar"]["days"], h["Sleep"]["unit"]), ({T: 7.5}, {"2026-12-28": 1, T: 1}, "h"))
        self.x.tick("No sugar", T, None)
        self.assertNotIn("2026-12-29 No sugar", self.text("Habits.md"))
        self.do("gym", "Squat 100x5")
        self.x.journal.add(T, "a b c")
        h = {h["name"]: h for h in self.x.habits()["habits"]}
        self.assertEqual((h["Train"]["days"], h["Write"]["days"]), ({T: 1}, {T: 3}))
        self.assertRaises(TaskError, self.x.tick, "Train", T, 1)
        self.assertRaises(TaskError, self.x.tick, "Nope", T, 1)
        self.assertRaises(TaskError, self.x.add, "habit", None, "no sugar")
        ref = {k: h["No sugar"][k] for k in ("file", "line", "raw")}
        self.x.change("habit", ref, "No sweets", None)
        self.assertEqual({h["name"]: h["days"] for h in self.x.habits()["habits"]}["No sweets"], {"2026-12-28": 1})
        self.store.undo()
        self.assertIn("- 2026-12-28 No sugar\n", self.text("Habits.md"))

    def test_removing_a_habit_that_was_there_from_the_start(self):
        h = self.x.habits()["habits"][1]
        self.x.remove({k: h[k] for k in ("file", "line", "raw")})
        self.assertEqual([h["name"] for h in self.x.habits()["habits"]], ["Read the Bible", "Write"])

    def test_own_lines_and_damage(self):
        (self.dir / "Food.md").write_text("Shop at the market\r\n\r\n- 2026-12-29 Oats, 430 kcal\r\n- 2026-13-40 Odd, 1 kcal\r\n")
        self.do("food", "Tea 5 kcal")
        self.assertEqual((self.dir / "Food.md").read_bytes(), "Shop at the market\r\n\r\n- 2026-12-29 Oats, 430 kcal\r\n- 2026-13-40 Odd, 1 kcal\r\n- 2026-12-29 Tea, 5 kcal\r\n".encode())
        self.assertEqual(self.x.food(T)["kcal"], 435)
        (self.dir / "Food.md").write_bytes(b"\xff\xfe")
        self.assertEqual(self.x.food(T)["rows"], [])
        self.assertRaises(TaskError, self.x.add, "food", T, "x")
        self.assertEqual((self.dir / "Food.md").read_bytes(), b"\xff\xfe")

    def test_nonsense_never_breaks(self):
        for kind in ("food", "gym", "film", "book", "heat"):
            for s in ["", " ", "(", "x x x", "- [ ] a", "1", "4.5", "2026-12-29", "by", "p. 3", "[[a]]", "é" * 300, "water 99 cups", "mon", "x 5", ", 5 kcal"]:
                self.x.options(kind, s, None, None)

    def test_photos(self):
        folder = self.dir.parent / "Photos"
        (folder / "a").mkdir(parents=True)
        (folder / ".var").mkdir()
        import gi
        gi.require_version("GdkPixbuf", "2.0")
        from gi.repository import GdkPixbuf
        pic = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, True, 8, 1000, 600)
        pic.fill(0xff8800ff)
        for n in ("a/IMG_20261224_183000.png", "a/Screenshot from 2026-12-20 10-11-12.png", ".var/x.png", "plain.png"):
            pic.savev(str(folder / n), "png", [], [])
        (folder / "bad.jpg").write_text("no picture")
        (folder / "notes.txt").write_text("x")
        os.utime(folder / "plain.png", (1.75e9, 1.75e9))
        p = Pics(self.store, self.dir.parent / "cache")
        got = {x["p"]: (x["day"], x["time"], x["shot"]) for x in p.look(folder)}
        self.assertEqual((got["a/IMG_20261224_183000.png"], got["a/Screenshot from 2026-12-20 10-11-12.png"]), (("2026-12-24", "18:30", False), ("2026-12-20", "10:11", True)))
        self.assertEqual(sorted(got), ["a/IMG_20261224_183000.png", "a/Screenshot from 2026-12-20 10-11-12.png", "bad.jpg", "plain.png"])
        small = p.thumbs(folder, ["plain.png", "bad.jpg", "../Omnia/x.png", "gone.png"])
        self.assertTrue(small["plain.png"].startswith("file://"))
        self.assertEqual((small["bad.jpg"], small["../Omnia/x.png"], small["gone.png"]), ("", "", ""))
        self.assertRaises(TaskError, p.inside, folder, "../Omnia/x.png")
        p.caption("plain.png", "Orange: all of it")
        p.album("Walks", "plain.png", True)
        p.album("Walks", "plain.png", True)
        p.album("Walks", "a/x.png", True)
        self.assertEqual(p.notes(), {"captions": {"plain.png": "Orange: all of it"}, "albums": [{"name": "Walks", "photos": ["plain.png", "a/x.png"]}]})
        p.caption("plain.png", "")
        p.album("Walks", "a/x.png", False)
        self.assertEqual(p.notes(), {"captions": {}, "albums": [{"name": "Walks", "photos": ["plain.png"]}]})
        self.assertEqual(sorted(x.name for x in folder.iterdir()), [".var", "a", "bad.jpg", "notes.txt", "plain.png"])

    def test_photo_names(self):
        for name, want in {"IMG-20260301-WA0007.jpg": "2026-03-01", "20260301_120000.jpg": "2026-03-01 12:00", "Screenshot_2026-03-04-19-42-38.png": "2026-03-04 19:42", "PXL_20260301_101112345.png": "2026-03-01 10:11"}.items():
            p = self.dir / name
            p.write_text("x")
            self.assertEqual(taken(p, p.stat()), want, name)

    def test_names_that_look_like_dates_or_years(self):
        (self.dir / "Films.md").write_text("- 2001: A Space Odyssey (1968)\n- 28 Days Later (2002)\n- 2026-13-40 Nothing\n")
        self.assertEqual([f["title"] for f in self.x.films()["watch"]], ["2001: A Space Odyssey", "28 Days Later"])
        (self.dir / "Habits.md").write_text("- 20 push-ups\n- 2026-12-29 20 push-ups\n")
        self.assertEqual([(h["name"], len(h["days"])) for h in self.x.habits()["habits"]], [("20 push-ups", 1)])
        self.assertEqual(film_line("Blade Runner 2049 4.5", True), "Blade Runner 2049, 4.5")
        self.assertRaises(TaskError, self.x.add, "habit", None, "2026-12-29 Read")

    def test_notes_that_cannot_be_read(self):
        (self.dir / "Books").mkdir(exist_ok=True)
        for f in ["Shopping.md", "Books/A.md"]:
            (self.dir / f).write_bytes(b"\xff\xfe")
        self.assertRaises(TaskError, self.x.tidy)
        self.assertRaises(TaskError, self.x.quote, "Books/A.md", 3, "x")
        (self.dir / "Books/A.md").write_text("Pages: ²\n")
        self.assertEqual(self.x.books()[0]["pages"], 0)


if __name__ == "__main__":
    unittest.main()
