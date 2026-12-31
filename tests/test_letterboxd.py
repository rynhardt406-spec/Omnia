"""Letterboxd, against a made-up feed and export. Never goes online."""
import csv
import datetime as dt
import sys
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from omnia import letterboxd as lb  # noqa: E402
from omnia.tasks import Store, TaskError  # noqa: E402


def feed(*films):
    items = "".join(f"<item><title>x</title><guid>letterboxd-watch-{i}</guid><letterboxd:watchedDate>{d}</letterboxd:watchedDate><letterboxd:filmTitle>{t}</letterboxd:filmTitle>"
                    f"<letterboxd:filmYear>{y}</letterboxd:filmYear>{f'<letterboxd:memberRating>{r}</letterboxd:memberRating>' if r else ''}"
                    f'<description><![CDATA[<p><img src="https://a.ltrbxd.com/{i}.jpg"/></p>]]></description></item>' for i, t, y, d, r in films)
    return f'<?xml version="1.0"?><rss xmlns:letterboxd="https://letterboxd.com"><channel>{items}<item><title>A list</title><guid>letterboxd-list-1</guid></item></channel></rss>'.encode()


IKIRU, INC = (1, "Ikiru", 1952, "2026-12-24", "5.0"), (2, "Monsters, Inc. &amp; more", 2001, "2026-12-26", "")


class All(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.top = Path(tmp.name)
        self.dir = self.top / "Omnia"
        self.dir.mkdir()
        self.note = self.dir / "Films.md"
        self.store = Store(self.dir, lambda: dt.date(2026, 12, 29))
        self.x = self.fresh()
        self.net, was = {}, lb.get
        self.addCleanup(setattr, lb, "get", was)

        def get(url, most=0):
            v = self.net.get(url, b"\xff\xd8jpeg" if "ltrbxd" in url else urllib.error.HTTPError(url, 404, "", {}, None))
            if isinstance(v, Exception):
                raise v
            return v
        lb.get = get

    def fresh(self):
        return lb.Letterboxd(self.store, self.top / "memory.json", self.top / "posters")

    def sync(self, *films):
        self.net["https://letterboxd.com/me/rss/"] = feed(*films)
        return self.x.merge(self.x.fetch("me"))

    def test_names(self):
        for s in ["Dave", "@dave", "letterboxd.com/dave", " https://letterboxd.com/dave/ "]:
            self.assertEqual(lb.user_name(s), "dave")
        for s in ["", "a b", "https://example.com/dave", "../x", "dave/films/x", "é"]:
            self.assertRaises(TaskError, lb.user_name, s)

    def test_sync(self):
        self.assertEqual(self.sync(INC, IKIRU), {"new": 2, "changed": 0, "watch": 0})
        self.assertEqual(self.note.read_text(), "# Films\n\n- 2026-12-24 Ikiru (1952), 5\n- 2026-12-26 Monsters, Inc. & more (2001)\n")
        self.assertTrue(self.x.poster_of("Ikiru", "1952").startswith("file://"))
        self.assertEqual(self.x.poster_of("Ikiru", "2020"), "")
        self.x = self.fresh()  # as after a restart
        stamp = self.note.stat().st_mtime_ns
        self.assertEqual(self.sync(INC, IKIRU)["new"], 0)
        self.assertEqual(self.note.stat().st_mtime_ns, stamp)

    def test_changes_there_and_here(self):
        self.sync(IKIRU, INC)
        self.assertEqual(self.sync(IKIRU, (*INC[:4], "4.5"))["changed"], 1)
        self.assertIn("& more (2001), 4.5\n", self.note.read_text())
        self.note.write_text(self.note.read_text().replace("(1952), 5", "(1952), 3"))  # rated differently here
        self.sync((*IKIRU[:4], "4.0"), (*INC[:4], "4.5"))
        self.assertIn("Ikiru (1952), 3\n", self.note.read_text())
        self.note.write_text("# Films\n\nmine\n")  # deleted here: they stay away
        self.sync((*IKIRU[:4], "4.0"), (*INC[:4], "4.5"))
        self.assertEqual(self.note.read_text(), "# Films\n\nmine\n")
        self.sync(IKIRU, (3, "Ran", 1985, "2026-12-29", "4.0"))
        self.assertEqual(self.note.read_text(), "# Films\n\nmine\n- 2026-12-29 Ran (1985), 4\n")

    def test_a_film_already_here(self):
        self.note.write_text("# Films\n\n- 2026-12-24 ikiru (1952)\n- Monsters, Inc. & more (2001), 92 min\n- Stalker (1979)\n")
        self.assertEqual(self.sync(IKIRU, INC), {"new": 1, "changed": 1, "watch": 0})
        self.assertEqual(self.note.read_text(), "# Films\n\n- 2026-12-24 Ikiru (1952), 5\n- Stalker (1979)\n- 2026-12-26 Monsters, Inc. & more (2001)\n")

    def test_trouble(self):
        self.assertRaisesRegex(TaskError, "no public profile", self.x.fetch, "nobody")
        self.net["https://letterboxd.com/me/rss/"] = OSError("offline")
        self.assertRaisesRegex(TaskError, "reached", self.x.fetch, "me")
        self.net["https://letterboxd.com/me/rss/"] = b"<html>busy"
        self.assertRaisesRegex(TaskError, "cannot read", self.x.fetch, "me")
        self.net["https://a.ltrbxd.com/1.jpg"] = OSError("offline")
        self.assertEqual(self.sync(IKIRU)["new"], 1)
        self.assertEqual(self.x.poster_of("Ikiru", "1952"), "")
        self.note.write_bytes(b"\xff\xfe")
        self.assertRaises(TaskError, self.sync, INC)
        self.assertEqual(self.x.unsent(), [])
        self.note.unlink()
        self.assertEqual(self.sync(INC)["new"], 1)  # was not counted as brought in

    def zip(self, **files):
        path = self.top / "export.zip"
        with zipfile.ZipFile(path, "w") as z:
            for n, t in files.items():
                z.writestr(n + ".csv", t)
        return path

    def test_export_of_theirs(self):
        self.sync(IKIRU)
        path = self.zip(diary="Date,Name,Year,Letterboxd URI,Rating,Rewatch,Tags,Watched Date\n2026-12-25,Ikiru,1952,u,5,,,2026-12-24\n2020-01-02,\"Crouching Tiger, Hidden Dragon\",2000,u,3.5,,,2020-01-01\n",
                        ratings="Date,Name,Year,Letterboxd URI,Rating\n2019-05-05,Ran,1985,u,4\n2026-12-25,Ikiru,1952,u,5\n", watchlist="Date,Name,Year,Letterboxd URI\n2021-01-01,Stalker,1979,u\n2021-01-01,Ran,1985,u\n")
        self.assertEqual(self.x.merge(*lb.read_export(path), label="Imported"), {"new": 2, "changed": 0, "watch": 1})
        self.assertEqual(self.note.read_text(), "# Films\n\n- 2026-12-24 Ikiru (1952), 5\n- 2019-05-05 Ran (1985), 4\n- 2020-01-01 Crouching Tiger, Hidden Dragon (2000), 3.5\n- Stalker (1979)\n")
        self.assertEqual(self.x.merge(*lb.read_export(path)), {"new": 0, "changed": 0, "watch": 0})
        self.store.undo()
        self.assertEqual(self.note.read_text(), "# Films\n\n- 2026-12-24 Ikiru (1952), 5\n")
        for bad in [__file__, self.top / "none.zip", self.zip(other="x")]:
            self.assertRaises(TaskError, lb.read_export, bad)

    def test_sending_back(self):
        self.sync(IKIRU)
        self.assertRaises(TaskError, self.x.export, self.top)
        self.note.write_text(self.note.read_text() + "- 2026-12-28 Crouching Tiger, Hidden Dragon (2000), 4.5\n- Stalker (1979)\n")
        file, n = self.x.export(self.top)
        self.assertEqual((n, list(csv.reader(file.read_text().splitlines()))), (1, [["Title", "Year", "Rating", "WatchedDate"], ["Crouching Tiger, Hidden Dragon", "2000", "4.5", "2026-12-28"]]))
        self.sync(IKIRU, (9, "Crouching Tiger, Hidden Dragon", 2000, "2026-12-28", "4.5"))  # it comes back in the feed
        self.assertEqual((self.x.unsent(), self.note.read_text().count("Tiger")), ([], 1))


if __name__ == "__main__":
    unittest.main()
