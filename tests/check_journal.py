"""The journal page, driven in a hidden window on a throwaway folder.

    python3 tests/check_journal.py [width height] [folder for screenshots]
"""
import datetime as dt
import shutil

from ui import D, chk, day as d, drive

today = dt.date.today()
J = D / "Journal"
J.mkdir()
(J / f"{d(-1)}.md").write_text("Ridge walk before breakfast.\n\nThe kettle broke, so tea came late.\n")
(J / f"{d(-2)}.md").write_text("# Anna laughed at the soup\n")
(J / f"{d(-400)}.md").write_text("A long time ago\n")
(D / "Tasks.md").write_text(f"- [ ] Prac 📅 {d(0)}\n")
note = lambda n=0: (J / f"{d(n)}.md").read_text() if (J / f"{d(n)}.md").exists() else None
long = lambda n: f"{today + dt.timedelta(n):%A} {(today + dt.timedelta(n)).day} {today + dt.timedelta(n):%B}"
nice = lambda n: f"{today + dt.timedelta(n):%a} {(today + dt.timedelta(n)).day} {today + dt.timedelta(n):%b}"
is_ = lambda name, want: (lambda r: chk(f"{name}: {r[:170]}", want(r)))
# What a keyboard does: put text at the caret, and say so.
typing = lambda s: f"write.focus();document.execCommand('insertText',false,{s!r})"
foot = "return document.querySelector('.writing footer').textContent"
title = "return document.querySelector('.bar h2').textContent"
pause = (lambda: None, "WAIT")

steps = [
    ("return [...document.querySelectorAll('.side b')].map(x=>x.textContent).join()", is_("sidebar", lambda r: r == "DAY,TASK,CAL,LOG,WORD,PRAY,FOOD,GYM,BOOK,FILM,PICS,HEAT")),
    ("return Q('.side button','LOG').textContent", is_("not written yet", lambda r: r == "LOGjournal")),
    ("Q('.side button','LOG').click()", None),
    ("return [document.querySelector('.bar h2').textContent,document.activeElement===write,write.value,write.readOnly,$('code').textContent].join('|')", is_("opens today, ready to write", lambda r: r == f"{long(0)}|true||false|LOG")),
    ("return [...document.querySelectorAll('.entries .om-task')].map(r=>r.textContent).join('|')+[document.documentElement.scrollWidth>innerWidth,main.scrollWidth>main.clientWidth]",
     is_("entries, newest first, no sideways scroll", lambda r: r.startswith(f"Ridge walk before breakfast.{nice(-1)}|Anna laughed at the soup{nice(-2)}|A long time ago") and r.endswith("false,false"))),
    ("SHOT", "log-empty"),
    (pause[0], "WAIT"),
    ("return ''", lambda r: chk("looking makes no note", note() is None)),
    # --- writing
    (typing("Slow morning. Quiet house."), None),
    (foot, is_("says it is saving", lambda r: "4 words, saving…" in r)),
    pause, pause, pause,
    (foot + "+Q('.side button','LOG').textContent", is_("saves by itself", lambda r: "4 words, saved" in r and "written today" in r and note() == "Slow morning. Quiet house.\n")),
    ("window.node=write.isConnected&&document.activeElement===write;return [node,write.selectionStart,document.querySelector('.entries [aria-current]').textContent].join()", is_("still writing, and listed", lambda r: r == "true,26,Slow morning. Quiet house.today")),
    (typing("\nSecond line"), None),
    ("K(write,'x');write.dispatchEvent(new KeyboardEvent('keydown',{key:'s',ctrlKey:true,bubbles:true,cancelable:true}))", None),
    ("return ''", lambda r: chk("Ctrl+S saves at once", note() == "Slow morning. Quiet house.\nSecond line\n")),
    ("K(write,'z');write.dispatchEvent(new KeyboardEvent('keydown',{key:'z',ctrlKey:true,bubbles:true,cancelable:true}))", None),
    ("UNTIL", "!L.dirty&&!L.saving"),
    ("return write.value", lambda r: chk("Ctrl+Z takes back the last typing", r.startswith("Slow morning. Quiet house.") and "Second line" not in r and note() == r + "\n")),
    ("for(let i=0;i<4;i++)write.dispatchEvent(new KeyboardEvent('keydown',{key:'Z',ctrlKey:true,shiftKey:true,bubbles:true,cancelable:true}))", None),
    ("UNTIL", "!L.dirty&&!L.saving"),
    ("return write.value", lambda r: chk("and Ctrl+Shift+Z brings it back", r.endswith("Second line") and note() == r + "\n")),
    ("write.setSelectionRange(1e6,1e6)", None),
    # typed in bursts, with saves going on in between
    ("window.n=0;window.I=setInterval(()=>{document.execCommand('insertText',false,' w'+(++n));if(n%9==0)save();if(n==60)clearInterval(I)},12)", None),
    ("UNTIL", "n===60&&!L.dirty&&!L.saving"),
    ("return n+write.value.slice(-8)+L.dirty", lambda r: chk("nothing lost while typing through saves: " + r, note() == "Slow morning. Quiet house.\nSecond line" + "".join(f" w{i}" for i in range(1, 61)) + "\n")),
    ("SHOT", "log"),
    # --- Obsidian
    (lambda: (J / f"{d(0)}.md").write_text("From Obsidian.\n" + note()), "WAIT"),
    ("return write.value.slice(0,15)+(write.selectionStart===write.value.length)+(document.activeElement===write)", is_("a change in Obsidian comes in, caret stays", lambda r: r == "From Obsidian.\ntruetrue")),
    ("write.setSelectionRange(14,14);" + typing(" Mine too."), None),
    (lambda: (J / f"{d(0)}.md").write_text(note() + "End from Obsidian.\n"), "WAIT"),
    pause, pause, pause,
    (foot + "+'|'+write.value.slice(0,24)+write.selectionStart", is_("both changed: both kept", lambda r: r.endswith("From Obsidian. Mine too.24") and note().startswith("From Obsidian. Mine too.\n") and note().endswith("End from Obsidian.\n"))),
    # --- other days
    ("Q('.entries .om-task','Ridge').click()", None),
    (title + "+'|'+write.value.slice(0,10)+document.activeElement.className+document.querySelector('.entries [aria-current]').textContent", is_("open an earlier one", lambda r: r.startswith(f"{long(-1)}") and "|Ridge walk" in r and "Ridge" in r.split("|")[1][10:])),
    ("SHOT", "log-earlier"),
    ("write.setSelectionRange(0,0);" + typing("Early. ") + ";document.querySelector('.bar [aria-label=\"Day before\"]').click()", None),
    (title + "+write.value", is_("leaving a day saves it first", lambda r: r == f"{long(-2)}# Anna laughed at the soup" and note(-1).startswith("Early. Ridge walk"))),
    ("write.blur();K(document.body,'ArrowLeft')", None),
    (title + "+write.value+write.placeholder", is_("a day with nothing", lambda r: r == f"{long(-3)}Nothing written on this day.")),
    ("K(document.body,'ArrowRight');K(document.body,'ArrowRight')", None),
    ("K(document.body,'ArrowRight')", None),
    ("K(document.body,'t')", None),
    ("return L.day+document.querySelector('[aria-label=\"Day after\"]').disabled+(document.activeElement===write)", is_("T goes to today, and no further", lambda r: r == d(0) + "truetrue")),
    ("K(write,'Escape');K(document.body,'ArrowRight')", None),
    ("return L.day", is_("no writing in the future", lambda r: r == d(0))),
    ("R('Anna').click();R('Ridge').click()", None),
    ("return L.day+write.value.slice(0,5)", is_("two quick clicks: the last one wins", lambda r: r == d(-1) + "Early")),
    # --- the command line
    ("cmd.focus();cmd.value='kettle';suggest()", None),
    ("return menu.textContent", is_("finds words", lambda r: "Add “kettle”today" in r and f"The kettle broke, so tea came late.{nice(-1)}" in r)),
    ("SHOT", "log-find"),
    ("K(cmd,'ArrowUp');K(cmd,'Enter')", None),
    ("return L.day+cmd.value", is_("and opens the entry", lambda r: r == d(-1))),
    ("cmd.value='2 days ago';submit()", None),
    ("return L.day+cmd.value", is_("a day by name", lambda r: r == d(-2))),
    ("cmd.value='Ice cream after all';submit()", None),
    ("return [$('msg').textContent,L.day,write.value.endsWith('Ice cream after all'),$('undo').hidden].join()", is_("adds a line to today", lambda r: r == f"Added a line to the journal,{d(0)},true,false" and note().endswith("End from Obsidian.\nIce cream after all\n"))),
    ("$('undo').click()", None),
    ("return $('msg').textContent+write.value.endsWith('End from Obsidian.')", is_("undo", lambda r: r.endswith("true") and note().endswith("End from Obsidian.\n"))),
    # --- a task in an entry
    ("cmd.blur();write.setSelectionRange(1e6,1e6);" + typing("\n- [ ] Call Sam") + ";Q('.side button','TASK').click()", None),
    ("return page+R('Call Sam').textContent+Q('.side button','TASK').textContent", is_("changing page saves, a checkbox is a task", lambda r: r.startswith("taskCall Sam") and note().endswith("- [ ] Call Sam\n"))),
    ("R('Call Sam').querySelector('input').click()", None),
    ("cmd.value='log';suggest()", None),
    ("K(cmd,'Enter')", None),
    ("return page+write.value.split('\\n').pop()+(document.activeElement===write)", is_("ticked there, seen here", lambda r: r == f"log- [x] Call Sam ✅ {d(0)}true")),
    # --- things that go wrong
    (lambda: (J / f"{d(0)}.md").chmod(0o444), "WAIT"),
    (typing(" Precious"), None),
    pause, pause, pause,
    (foot, is_("says when it cannot save", lambda r: "Not saved" in r and "read-only" in r)),
    ("SHOT", "log-unsaved"),
    ("go('task')", None),
    ("return page+write.value.endsWith('Precious')", is_("and does not leave the words behind", lambda r: r == "logtrue")),
    (lambda: (J / f"{d(0)}.md").chmod(0o644), "WAIT"),
    ("save()", None),
    (foot, is_("saves once it can", lambda r: ", saved" in r and note().endswith("Precious\n"))),
    (lambda: shutil.move(D, D.parent / "Gone"), "WAIT"),
    ("return main.textContent", is_("folder gone", lambda r: "is missing" in r)),
    (lambda: shutil.move(D.parent / "Gone", D), "WAIT"),
    ("return write.isConnected+write.value.slice(-8)", is_("folder back", lambda r: r == "truePrecious")),
    (lambda: (J / f"{d(-2)}.md").write_bytes(b"\xff\xfe"), "WAIT"),
    (f"openDay('{d(-2)}')", None),
    (foot + "+write.readOnly", is_("a damaged note is not written over", lambda r: "cannot be read" in r and r.endswith("true"))),
    (f"openDay('{d(0)}',true)", None),
    (lambda: (J / f"{d(0)}.md").unlink(), "WAIT"),
    ("return write.value+L.exists+Q('.side button','LOG').textContent", is_("entry deleted in Obsidian", lambda r: r == "falseLOGjournal")),
    # --- midnight
    ("L.day=plus(S.today,-1);L.typed=Date.now();turnOver()", None),
    ("return L.day", is_("past midnight you can finish", lambda r: r == d(-1))),
    ("L.typed=0;turnOver()", None),
    ("return L.day", is_("later it is a new page", lambda r: r == d(0))),
    # --- closing
    (typing("Last words"), None),
    ("omnia.closing()", None),
    ("return ''", lambda r: chk("closing hands over the last words", note() == "Last words\n")),
    # --- years of it
    (lambda: [(J / f"{d(-i)}.md").write_text(f"Entry {i}\n" + "words and more words\n" * 30) for i in range(3, 1500)], "WAIT"),
    pause,
    ("return document.querySelectorAll('.entries .om-task').length+'/'+document.querySelector('.om-r.om-muted').textContent+Q('.entries button','Older').textContent", is_("a long list comes in parts", lambda r: r.startswith("100/") and r.endswith("Older entries"))),
    ("Q('.entries button','Older').click();return document.querySelectorAll('.entries .om-task').length+''", is_("more of it", lambda r: r == "300")),
    ("$('theme').click()", None),
    ("SHOT", "log-day"),
]
drive(steps)
