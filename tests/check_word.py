"""The Bible page, driven in a hidden window on a throwaway folder.

    python3 tests/check_word.py [width height] [folder for screenshots]
"""
import re
from pathlib import Path

from ui import D, app, chk, day as d, drive
from omnia.bible import Bible
from omnia.tasks import Store

EPUB = Path(__file__).parents[1] / "data" / "King James Version.epub"
note = lambda name="43 John/John 3": (D / f"Bible/Notes/{name} notes.md").read_text() if (D / f"Bible/Notes/{name} notes.md").exists() else ""
is_ = lambda name, want: (lambda r: chk(f"{name}: {r[:200]}", want(r)))
typing = lambda s: f"verseNote.focus();document.execCommand('insertText',false,{s!r})"
place = "return refName(W.at.b,W.at.c,W.sel?.a,W.sel?.z)"
V = "const V=n=>document.querySelector(`[data-v=\"${n}\"]`);const tap=(n,shiftKey=false)=>V(n).querySelector('.vt').dispatchEvent(new MouseEvent('mouseup',{bubbles:true,shiftKey}));"
# Drag from one word to another, as the mouse would leave it.
DRAG = V + """const drag=(n,from,m,to)=>{const f=(v,w,end)=>{const vt=V(v).querySelector('.vt'),t=document.createTreeWalker(vt,4);let x;while(x=t.nextNode()){const i=x.data.indexOf(w);if(i>=0)return [x,i+(end?w.length:0)]}};
const r=document.createRange();r.setStart(...f(n,from,false));r.setEnd(...f(m,to,true));const s=getSelection();s.removeAllRanges();s.addRange(r);V(m).dispatchEvent(new MouseEvent('mouseup',{bubbles:true}))};"""
pause = (lambda: None, "WAIT")
app.Bridge.choose_epub = lambda self: str(EPUB)
copied = []
app.Bridge.copy = lambda self, text: copied.append(text)
(D.parent / "Sermon.md").write_text("On John 3:16 last Sunday\n")

# The scripts share one space: a second function of the same name would quietly replace the first.
names = [n for f in (Path(__file__).parents[1] / "omnia/ui").glob("*.js") for n in re.findall(r"^(?:async )?(?:function|const|let) (\w+)", f.read_text(), re.M)]
chk(f"no name is used by two pages: {sorted({n for n in names if names.count(n) > 1})}", len(names) == len(set(names)))

steps = [
    ("return Q('.side button','WORD').textContent", is_("sidebar", lambda r: r == "WORDJohn 1")),
    ("Q('.side button','WORD').click()", None),
    ("return document.querySelector('.scripture').textContent", is_("no Bible yet", lambda r: "Add your Bible" in r)),
    ("Q('button','Choose EPUB').click()", None),
    ("return document.querySelector('.addform input').value+document.querySelector('.about').textContent", is_("title read, name guessed", lambda r: r.startswith("KJV") and "King James" in r)),
    ("SHOT", "word-add"),
    ("Q('.addform button','Add it').click()", None),
    ("UNTIL", "W.versions.length&&!W.busy"),
    ("return $('msg').textContent+document.querySelectorAll('.verse').length", is_("added, all of it", lambda r: "66 books, 31,102 verses" in r and r.endswith("51"))),
    ("return S.tasks.length+''", is_("no tasks out of it", lambda r: r == "0")),
    # --- going places
    ("cmd.focus();cmd.value='jn 3:16';suggest()", None),
    ("return menu.textContent", is_("a place by name", lambda r: "Open John 3:16" in r)),
    ("K(cmd,'Enter')", None),
    (place + "+document.querySelector('.chosen .vt').textContent.slice(0,16)", is_("opens on the verse", lambda r: r == "John 3:16For God so loved")),
    ("SHOT", "word"),
    ("return [document.documentElement.scrollWidth>innerWidth,...[...document.querySelectorAll('.bar,.tools,.tabs,.scripture,.study')].map(e=>e.scrollWidth>e.clientWidth)].join()", is_("nothing sticks out", lambda r: "true" not in r)),
    # --- highlights
    ("K(document.body,'1')", None),
    ("return $('msg').textContent+document.querySelector('[data-v=\"16\"] mark')?.className", is_("highlight a verse", lambda r: r == "Highlighted John 3:16yellow" and "🟡 [[John 3 KJV#^v16|16]]" in note())),
    (V + "tap(17);tap(18,true)", None),
    (place, is_("Shift+click takes a run", lambda r: r == "John 3:17-18")),
    ("document.querySelector('.tools .green').click()", None),
    ("return [...document.querySelectorAll('mark')].map(m=>m.className).join()", is_("three verses coloured", lambda r: r == "yellow,green,green")),
    (DRAG + "drag(16,'gotten',16,'Son')", None),
    ("return W.sel.phrase", is_("dragging takes whole words", lambda r: r == "begotten Son")),
    ("document.querySelector('.tools .blue').click()", None),
    ("return [...document.querySelectorAll('[data-v=\"16\"] mark')].map(m=>m.className+':'+m.textContent.length).join()", is_("words over a verse", lambda r: r.startswith("yellow:") and ",blue:12," in r and "“begotten Son”" in note())),
    (DRAG + "drag(19,'light',20,'every')", None),
    (place, is_("dragging over two verses takes both", lambda r: r == "John 3:19-20")),
    ("getSelection().removeAllRanges();$('undo').click()", None),
    ("return document.querySelectorAll('mark.blue').length+''", is_("undo", lambda r: r == "0")),
    # --- notes
    (V + "tap(16)", None),
    (typing("Given, not earned."), None),
    pause, pause, pause,
    ("return wp.noteState.textContent+(document.activeElement===verseNote)+verseNote.selectionStart", is_("note saves by itself, writing goes on", lambda r: r == "savedtrue18" and "## Verse 16\n\nGiven, not earned." in note())),
    (typing(" More.") + ";" + V + "tap(3)", None),
    ("return verseNote.value+'|'+wp.noteFor.textContent+'|'+wp.under.textContent", is_("another verse: saved first, then empty", lambda r: r.startswith("|John 3:3|") and "Given, not earned. More." in r and "earned. More." in note())),
    (typing("Born again") + ";K(verseNote,'Escape');K(document.body,'ArrowRight')", None),
    ("return chapterName(W.at.b,W.at.c)+verseNote.value+wp.noteFor.textContent", is_("next chapter, note left behind safely", lambda r: r == "John 4John 4" and "## Verse 3\n\nBorn again" in note() and not note("43 John/John 4"))),
    ("K(document.body,'ArrowLeft')", None),
    ("return document.querySelectorAll('sup.noted').length+''", is_("noted verses are marked", lambda r: r == "2")),
    (lambda: (D / "Bible/Notes/43 John/John 3 notes.md").write_text(note().replace("Born again", "Born from above")), "WAIT"),
    pause,
    ("return wp.under.textContent", is_("a change in Obsidian comes in", lambda r: "Born from above" in r)),
    ("SHOT", "word-notes"),
    # --- links
    (V + "tap(16);showTab('refs')", None),
    ("UNTIL", "W.refs&&W.said"),
    ("return wp.body.textContent", is_("links", lambda r: "Romans 5:8" in r and "Sermon" in r and "last Sunday" in r)),
    ("SHOT", "word-links"),
    ("Q('.hit','Romans 5:8').click()", None),
    (place, is_("follow one", lambda r: r == "Romans 5:8")),
    ("Q('.bar button','Back').click()", None),
    (place, is_("and come back", lambda r: r == "John 3:16")),
    # --- words
    ("cmd.focus();cmd.value='\"god so loved\"';suggest()", None),
    ("return menu.textContent", is_("find words", lambda r: "2" in r and "1 John 4:11" in r)),
    ("K(cmd,'Enter')", None),
    ("return W.tab+document.querySelectorAll('.study .hit').length+document.querySelector('.study em').textContent", is_("all of them", lambda r: r == "found2God so loved")),
    ("SHOT", "word-found"),
    # --- saved
    ("showTab('mine')", None),
    ("return wp.body.textContent", is_("saved list", lambda r: "John 3:16For God" in r.replace(" For", "For") and "Given, not earned" in r)),
    ("document.querySelector('.study .green').click();return document.querySelectorAll('.study .hit').length+''", is_("only green", lambda r: r == "1")),
    ("SHOT", "word-saved"),
    # --- plan
    ("Q('.bar button','Mark read').click()", None),
    ("return Q('.bar button','Read').textContent", is_("mark read", lambda r: r == "✓ Read" and f"- {d(0)} John 3" in (D / "Bible/Reading.md").read_text())),
    ("showTab('plan')", None),
    ("Q('.addform button','Gospels').click();document.querySelector('.addform input').value='in 29 days';Q('.addform button','Start').click()", None),
    ("return wp.body.textContent+Q('.side button','WORD').textContent", is_("a plan", lambda r: "Matthew 1today" in r and r.endswith("WORD3 to read"))),
    ("R('Matthew 1').querySelector('input').click()", None),
    ("return Q('.side button','WORD').textContent+R('Matthew 1').querySelector('input').checked", is_("tick one off", lambda r: r == "WORD2 to readtrue")),
    ("SHOT", "word-plan"),
    # --- learning
    (V + "tap(17);tap(16);Q('.tools button','Learn').click()", None),
    ("showTab('memory')", None),
    ("return document.querySelector('.card').textContent", is_("a hint first", lambda r: "F·· G·· s· l····" in r and "Show it" in r)),
    ("SHOT", "word-learn"),
    ("Q('.card button','Show it').click()", None),
    ("Q('.card button','I knew it').click()", None),
    ("return $('msg').textContent+wp.body.textContent", is_("comes back later", lambda r: "comes back in 1 day" in r and "Nothing to go over today" in r)),
    ("Q('.tools button','Copy').click()", None),
    ("return $('msg').textContent", lambda r: chk("copy", r == "Copied" and copied[0].startswith("“For God so loved") and copied[0].endswith("” John 3:16 (KJV)"))),
    # --- choosing a chapter
    ("document.querySelector('.chapter').click()", None),
    ("return document.querySelectorAll('.book').length+document.querySelector('.chapters .read').textContent+document.querySelector('.scripture').textContent.slice(0,20)", is_("all books, sorted", lambda r: r == "663Old TestamentLawGene")),
    ("SHOT", "word-books"),
    ("Q('.book','Psalms').click()", None),
    ("Q('.chapters button','119').click()", None),
    ("return chapterName(W.at.b,W.at.c)+document.querySelectorAll('.verse').length", is_("Psalm 119", lambda r: r == "Psalm 119176")),
    # --- two versions
    (lambda: Bible(Store(D)).add(EPUB, "NIV"), "WAIT"),
    ("document.querySelector('.bar [aria-label=\"Add a Bible\"]').click()", None),
    ("return document.querySelector('.about').textContent", is_("says where the NIV comes from", lambda r: "a copy you own" in r)),
    ("K(document.body,'Escape');reloadChapter()", None),
    ("UNTIL", "W.versions.length===2"),
    ("goTo({b:42,c:3,a:16,z:16})", None),
    ("Q('.bar button','Compare').click()", None),
    ("return W.versions+document.querySelectorAll('[data-v=\"16\"] p').length+[...document.querySelectorAll('[data-v=\"16\"] p')].map(p=>p.dataset.version)", is_("side by side", lambda r: r == "NIV,KJV2KJV,NIV")),
    ("SHOT", "word-compare"),
    ("Q('.bar button','Compare').click()", None),
    ("return document.querySelectorAll('[data-v=\"16\"] p').length+''", is_("and one again", lambda r: r == "1")),
    # --- trouble
    (lambda: (D / "Bible/Notes/43 John/John 3 notes.md").chmod(0o444), "WAIT"),
    ("showTab('notes');" + typing(" Precious"), None),
    pause, pause, pause,
    ("return wp.noteState.textContent", is_("says when it cannot save", lambda r: "Not saved" in r and "read-only" in r)),
    ("go('task')", None),
    ("return page+verseNote.value.includes('Precious')", is_("and does not leave the words behind", lambda r: r == "wordtrue")),
    (lambda: (D / "Bible/Notes/43 John/John 3 notes.md").chmod(0o644), "WAIT"),
    ("saveNote()", None),
    ("go('task')", None),
    ("return page", lambda r: chk("then it goes", r == "task" and "Precious" in note())),
    ("go('word')", None),
    (place, is_("back where it was", lambda r: r == "John 3:16")),
    (typing(" Last words"), None),
    ("omnia.closing()", None),
    ("return ''", lambda r: chk("closing hands over the last words", "Last words" in note())),
    ("$('theme').click();W.sel=null;repaint()", None),
    ("SHOT", "word-day"),
]
drive(steps, limit=110)
