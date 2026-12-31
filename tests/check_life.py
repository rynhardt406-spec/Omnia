"""The day, food, gym, film, book, photo and habit pages, in a hidden window on a throwaway folder.

    python3 tests/check_life.py [width height] [folder for screenshots]
"""
import datetime as dt

import gi

from ui import D, app, chk, day as d, drive

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf  # noqa: E402

today = dt.date.today()
PH = D.parent.parent / "Photos"
(PH / "trip").mkdir(parents=True)
for i, (name, colour, w, h) in enumerate([(f"trip/IMG_{d(0).replace('-', '')}_072000.png", 0xe8b98aff, 900, 600), (f"trip/IMG_{d(0).replace('-', '')}_110500.png", 0x2f6178ff, 600, 900),
                                          (f"IMG_{d(-3).replace('-', '')}_154000.png", 0x7c4636ff, 300, 200), (f"Screenshot from {d(-1)} 10-00-00.png", 0x4a3b33ff, 800, 450)]):
    pic = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, w, h)
    pic.fill(colour)
    pic.savev(str(PH / name), "png", [], [])
(PH / f"IMG_{d(-3).replace('-', '')}_160000.jpg").write_text("damaged")
(D / "Tasks.md").write_text(f"- [ ] Call the dentist 📅 {d(-2)}\n- [ ] Pack 📅 {d(2)}\n")
(D / "Calendar.md").write_text(f"- {d(0)} 09:00-09:15 Stand-up\n- {d(0)} Holiday\n")
(D / "Gym.md").write_text("# Gym\n\n" + "".join(f"- {d(-7 * i)} Squat {100 - 2.5 * i} kg x 5 x 3\n- {d(-7 * i)} Bench press {75 - 1.25 * i} kg x 5\n" for i in range(10, 0, -1)))
(D / "Habits.md").write_text("# Habits\n\n- Read the Bible, from WORD\n- Train, from GYM\n- Write, from LOG\n- Sleep, 8 h\n- No sugar\n\n" + "".join(f"- {d(-i)} Sleep {5 + i % 4}\n" + (f"- {d(-i)} No sugar\n" if i % 3 else "") for i in range(1, 200)))
read = lambda n: (D / n).read_text() if (D / n).exists() else ""
is_ = lambda name, want: (lambda r: chk(f"{name}: {r[:230]}", want(r)))
do = lambda s, i=0: f"(async()=>{{cmd.focus();cmd.value={s!r};await suggest();pick={i};await submit()}})()"
msg = "return $('msg').textContent"
main = "return main.textContent"
menu = lambda code: f"return Q('.side button',{code!r}).textContent"
fill = lambda *v: "const f=document.querySelector('.edit'),i=f.querySelectorAll('input');" + "".join(f"i[{n}].value={x!r};" for n, x in enumerate(v)) + "f.requestSubmit()"
wide = "return [document.documentElement.scrollWidth>innerWidth,main.scrollWidth>main.clientWidth,...[...document.querySelectorAll('.om-panel')].map(p=>p.scrollWidth>p.clientWidth+1)].join()"
fits = lambda name: (wide, lambda r: chk(f"{name} fits", "true" not in r))
pause = (lambda: None, "WAIT")
shot = lambda n: ("SHOT", n)

steps = [
    # --- the day
    ("return [...document.querySelectorAll('.side b')].map(x=>x.textContent).join()", is_("PRAY is gone", lambda r: r == "DAY,TASK,CAL,LOG,WORD,FOOD,GYM,BOOK,FILM,PICS,HEAT")),
    ("return document.querySelectorAll('.side :disabled').length+page+$('code').textContent", is_("every page opens, and the day is first", lambda r: r == "0dayDAY")),
    (main, is_("today on one screen", lambda r: all(x in r for x in ["Call the dentist", "2 days late", "Coming up", "Pack", "all dayHoliday", "09:00Stand-upuntil 09:15", "Energy0 / 2,300 kcal", "Add a Bible on the WORD page", "Sleep0 / 8 h"]))),
    fits("DAY"),
    ("R('Call the dentist').querySelector('input').click()", None),
    (menu("DAY"), is_("tick a task there", lambda r: r == "DAYhome" and "[x] Call the dentist" in read("Tasks.md"))),
    ("R('No sugar').querySelector('input').click()", None),
    (msg, is_("tick a habit there", lambda r: r == "No sugar: done" and f"- {d(0)} No sugar" in read("Habits.md"))),
    ("R('Stand-up').click()", None),
    ("return page", is_("an event opens the calendar", lambda r: r == "cal")),
    # --- food
    ("Q('.side button','FOOD').click()", None),
    (do("Oats, banana, milk 430 kcal 18 g"), None), (do("Two eggs on rye 310 19"), None), (do("Lentil soup"), None),
    (main, is_("food adds up", lambda r: "Oats, banana, milk430 kcal18 g" in r and "Total740 kcal37 g" in r and "1,560kcal" in r)),
    ("Q('button','+ Water').click()", None), ("K(document.body,'w')", None),
    (main, is_("water", lambda r: "2 / 8 cups" in r and f"- {d(0)} Water, 2 cups" in read("Food.md"))),
    ("R('Lentil soup').click()", None),
    shot("food-edit"),
    (fill("Lentil soup 420 kcal 22 g", "yesterday"), None),
    ("return main.textContent.includes('Lentil soup')+$('msg').textContent", is_("edit, and move to another day", lambda r: r.startswith("false") and f"- {d(-1)} Lentil soup, 420 kcal, 22 g protein" in read("Food.md"))),
    ("K(document.body,'ArrowLeft')", None),
    (main, is_("the day before", lambda r: "Yesterday" in r and "Lentil soup420 kcal" in r)),
    ("K(document.body,'t')", None),
    ("cmd.focus();cmd.value='oats';suggest()", None),
    ("return menu.textContent", is_("remembers what you ate", lambda r: "Ate Oats, banana, milk, 430 kcal" in r)),
    ("cmd.value='';cmd.blur()", None),
    (do("buy oats"), None), (do("buy spinach 2 bags"), None),
    ("R('oats').querySelector('input').click()", None),
    ("Q('button','Clear ticked').click()", None),
    ("return $('msg').textContent+S.tasks.length+S.shopping.length", is_("shopping, apart from the tasks", lambda r: r.endswith("21") and "- [ ] spinach 2 bags" in read("Shopping.md") and "oats" not in read("Shopping.md"))),
    ("document.querySelectorAll('[data-key^=\"Dinners\"]')[2].click()", None),
    (fill("Omelette and greens, 15 min"), None),
    (main, is_("dinners", lambda r: "WedOmelette and greens15 min" in r)),
    ("Q('button','Goals').click()", None),
    (fill("x", "1", "1"), None),
    ("return document.querySelector('.edit .bad').textContent", is_("a wrong goal is explained", lambda r: "whole numbers" in r)),
    (fill("2000", "120", "6"), None),
    (main, is_("goals", lambda r: "740 / 2,000 kcal" in r)),
    (menu("FOOD"), is_("in the menu", lambda r: r == "FOOD1,260 left")),
    fits("FOOD"), shot("food"),
    # --- gym
    ("Q('.side button','GYM').click()", None),
    (do("squat 102.5x5x2"), None), (do("run 5 km 28 min"), None), (do(f"{today:%a} 17:30 Legs"), None),
    (main, is_("training", lambda r: "Squat102.5 kg5 x 2new best" in r and "Volume1,025 kg" in r and "Legs" in r and "SquatSquat" not in r)),
    ("return document.querySelector('.curve polyline').getAttribute('points').split(' ').length+main.textContent", is_("progress line", lambda r: r.startswith("11") and "Squat, best set" in r)),
    ("const s=document.querySelector('.curve'),b=s.getBoundingClientRect();P(s,'pointermove',b.x+b.width*.08,b.y+50);return document.querySelector('output').textContent", is_("point at it", lambda r: "75 kg x 5" in r)),
    ("Q('[data-key^=Records]','Bench').click()", None),
    (main, is_("another lift", lambda r: "Bench press, best set" in r)),
    ("cmd.focus();cmd.value='squ';suggest()", None),
    ("submit()", None),
    ("return cmd.value+(document.activeElement===cmd)", is_("fills in your best", lambda r: r == "Squat 102.5 kg x 5true")),
    ("cmd.value='';suggest();cmd.blur()", None),
    ("const r=Q('[data-key^=Training]','Run');r.focus();K(r,'Delete')", None),
    ("return $('msg').textContent+main.textContent.includes('28 min')", is_("delete a line", lambda r: r.startswith("Deleted") and r.endswith("false"))),
    ("$('undo').click()", None),
    (main, is_("undo", lambda r: "28 min" in r)),
    (menu("GYM"), is_("in the menu", lambda r: r == "GYMtrained")),
    fits("GYM"), shot("gym"),
    # --- films
    ("Q('.side button','FILM').click()", None),
    (main, is_("films, empty", lambda r: "Type a film" in r)),
    (do("Perfect Days 2023 4.5"), None), (do("Ikiru 1952 5 24 dec"), None), (do("Tokyo Story 1953 136 min"), None), (do("Columbus 2017"), None),
    (main, is_("diary and watchlist", lambda r: "Perfect Days2023 4.5" in r and "Tokyo Story1953, 136 min" in r and "5 of 51" in r)),
    ("const a=document.querySelector('.tonight .om-big').textContent;Q('button','Pick another').click();return a+document.querySelector('.tonight .om-big').textContent", is_("tonight", lambda r: r in ("Tokyo StoryColumbus", "ColumbusTokyo Story"))),
    ("F.tonight=0;draw();document.querySelector('.tonight [aria-label=\"4 of 5\"]').click()", None),
    ("return $('msg').textContent+V.films.seen.length+V.films.watch.length", is_("watched it", lambda r: r == "Watched Tokyo Story31" and "Tokyo Story (1953), 4" in read("Films.md"))),
    ("Q('.item','Ikiru').click()", None),
    (fill("Ikiru 1952 4.5", "24 dec"), None),
    ("return V.films.seen.find(f=>f.title==='Ikiru').rating+''", is_("rate again", lambda r: r == "4.5")),
    fits("FILM"), shot("film"),
    # --- books
    ("Q('.side button','BOOK').click()", None),
    (do("Gilead by Marilynne Robinson 247"), None), (do("148"), None), (do("p. 141 number our days"), None), (do("Walden by Henry David Thoreau", 1), None),
    (main, is_("a book", lambda r: "148of 247 pages" in r and "number our daysp. 141" in r and "Want to read" in r and "148 pages today" in r)),
    ("Q('button','Edit').click()", None),
    (fill("M. Robinson", "250", "nine"), None),
    ("return document.querySelector('.edit .bad').textContent", is_("a wrong rating is explained", lambda r: "0.5 to 5" in r or "whole" in r or "halves" in r)),
    (fill("M. Robinson", "250", ""), None),
    (do("250"), None),
    ("return $('msg').textContent+V.books.find(b=>b.title==='Gilead').status", is_("the last page finishes it", lambda r: r == "Finished Gileadread")),
    ("Q('.shelf .item','Gilead').click()", None),
    ("document.querySelector('[aria-label=\"4 of 5\"]').click()", None),
    (main, is_("and it can be rated", lambda r: "4of 5" in r and "1 read in" in r)),
    fits("BOOK"), shot("book"),
    # --- photos
    ("Q('.side button','PICS').click()", None),
    ("UNTIL", "Ph.photos&&document.querySelectorAll('.photo img').length===3"),
    ("return pp.body.textContent+document.querySelectorAll('.photo').length", is_("photos by day, without screenshots", lambda r: "2 photos" in r and "Cannot be shown" in r and r.endswith("4"))),
    ("return [...document.querySelectorAll('.photo img')].map(i=>i.complete&&i.naturalWidth>0).join()", is_("they really show", lambda r: r == "true,true,true")),
    ("Q('button','Screenshots').click()", None),
    ("return document.querySelectorAll('.photo').length+''", is_("with screenshots", lambda r: r == "5")),
    ("Q('button','Screenshots').click();document.querySelector('.photo').click()", None),
    pause,
    ("return viewer.hidden+viewed+viewer.querySelector('img').naturalWidth", is_("open one", lambda r: r.startswith("falsetrip/") and r.endswith("110500.png600"))),
    ("const i=viewer.querySelector('[aria-label=Caption]');i.value='The pier';i.onchange()", None),
    ("const i=viewer.querySelector('[aria-label=\"New album\"]');i.value='Walks';i.form.requestSubmit()", None),
    ("return Ph.notes.albums[0].name+Object.values(Ph.notes.captions)+viewer.querySelector('.under [aria-pressed=true]').textContent", is_("caption and album", lambda r: r == "WalksThe pierWalks" and "## Album: Walks" in read("Photos.md"))),
    shot("pics-open"),
    ("K(document.body,'ArrowRight')", None),
    ("return viewed", is_("next with the arrow", lambda r: r.endswith("072000.png"))),
    ("K(document.body,'Escape');return viewer.hidden+''", is_("Esc closes", lambda r: r == "true")),
    ("Q('main .om-row','Walks').click();return document.querySelectorAll('.photo').length+''", is_("an album", lambda r: r == "1")),
    (do("pier"), None),
    ("return Ph.find+document.querySelectorAll('.photo').length", is_("find by caption", lambda r: r == "pier1")),
    ("Q('button','Show all').click()", None),
    pause,
    fits("PICS"), shot("pics"),
    # --- habits
    ("Q('.side button','HEAT').click()", None),
    (main, is_("habits", lambda r: "Trainfrom GYM" in r and "No sugar" in r and "Pages read250 pages" in r and "Protein" in r)),
    (do("sleep 8"), None),
    ("return V.habits.find(h=>h.name==='Sleep').days[S.today]+$('msg').textContent", is_("an amount", lambda r: r == "8Sleep: 8 h")),
    (f"document.querySelector('.picks [data-day=\"{d(-3) if d(-3)[:4] == d(0)[:4] else d(0)}\"]').click()", None),
    ("return F.heat+document.querySelector('.picks').nextSibling.textContent", is_("choose a day in the year", lambda r: r[:10] == (d(-3) if d(-3)[:4] == d(0)[:4] else d(0)) and "of 5" in r)),
    ("K(document.body,'t')", None),
    (do("Stretch"), None),
    ("const r=R('Stretch');r.focus();K(r,' ')", None),
    ("return R('Stretch').querySelector('input').checked+''", is_("a new habit, ticked with Space", lambda r: r == "true" and f"- {d(0)} Stretch" in read("Habits.md"))),
    ("document.querySelector('[aria-label=\"Year before\"]').click();return F.year+''", is_("last year", lambda r: r == str(today.year - 1))),
    ("F.year++;draw()", None),
    fits("HEAT"), shot("heat"),
    (do("Floss"), None),
    ("cmd.focus();cmd.dispatchEvent(new KeyboardEvent('keydown',{key:'z',ctrlKey:true,bubbles:true,cancelable:true}))", None),
    ("return $('msg').textContent+main.textContent.includes('Floss')", is_("Ctrl+Z in the empty bar takes back the last change", lambda r: r.startswith("Undone") and r.endswith("false"))),
    ("cmd.blur()", None),
    # --- edits from outside, while a form is open
    ("R('Stretch').click();document.querySelector('.edit input').value='Stretching'", None),
    (lambda: (D / "Habits.md").write_text("Mine\n" + read("Habits.md")), "WAIT"),
    ("return document.querySelector('.edit input').value", is_("a form survives a change in Obsidian", lambda r: r == "Stretching")),
    ("document.querySelector('.edit').requestSubmit()", None),
    ("return $('msg').textContent", is_("and saves to the right line", lambda r: r == "Changed “Stretching”" and f"- {d(0)} Stretching" in read("Habits.md") and read("Habits.md").startswith("Mine\n"))),
    ("Q('.side button','DAY').click()", None),
    pause,
    (main, is_("the day knows it all", lambda r: "740 / 2,000 kcal" in r and "Legs" in r)),
    fits("DAY"), shot("day"),
    ("$('theme').click()", None), shot("day-light"),
    ("go('heat')", None), shot("heat-light"),
]
drive(steps, limit=80, start="day")
