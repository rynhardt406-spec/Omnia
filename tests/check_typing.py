"""Types into the journal for a while, with random pauses, saves, day changes and
edits from outside, and checks that no word is lost, doubled or out of place.

    python3 tests/check_typing.py [width height] [folder] [seed] [alone]
"""
import datetime as dt
import random
import sys

from gi.repository import GLib

from ui import D, chk, day as d, drive

seed = int(sys.argv[4]) if len(sys.argv) > 4 else random.randrange(10**6)
print("seed", seed)
rnd = random.Random(seed)
note = D / "Journal" / f"{d(0)}.md"
outside = []


def obsidian():
    """Now and then a line is put at the top from outside, as Obsidian or a phone would."""
    if "alone" in sys.argv:
        return False
    if note.exists() and len(outside) < 12:
        outside.append(f"outside{len(outside)}")
        note.write_text(outside[-1] + "\n" + note.read_text())
    return len(outside) < 12


def check(r):
    typed, page, state = r.split("\x01")
    if "alone" in sys.argv:
        chk("nobody else wrote, so nothing was merged", "0 merges" in state)
    kept = note.read_text()
    mine = "\n".join(x for x in kept.split("\n") if not x.startswith("outside"))
    chk(f"note is what was typed, {len(typed)} characters, {state}", mine == typed + "\n" and page + "\n" == kept)
    chk(f"{len(outside)} lines from outside, each kept once", all(kept.count(x + "\n") == 1 for x in outside) and len(outside) == 12 or "alone" in sys.argv)
    if mine != typed + "\n":
        at = next((i for i, (a, b) in enumerate(zip(mine, typed)) if a != b), min(len(mine), len(typed)))
        print(f"  from letter {at}: typed {typed[max(0, at - 20):at + 60]!r}\n  note has {mine[max(0, at - 20):at + 60]!r}")


GLib.timeout_add(1900, lambda: GLib.timeout_add(rnd.randint(400, 900), obsidian) and False)
drive([
    ("go('log')", None),
    ("const put0=omnia.reply;omnia.reply=r=>{if(r.ok?.merged)window.merges=(window.merges||0)+1;put0(r)}", None),
    (f"""let seed={rnd.randint(1, 10**6)};const r=()=>(seed=seed*16807%2147483647)/2147483647;
        window.typed='';let n=0;
        const step=()=>{{
          if(n>=700){{window.over=true;return}}
          const s=r()<.07?'\\n':r()<.5?' w'+(++n):String.fromCharCode(97+r()*26|0);n++;
          if(L.day===S.today&&document.activeElement===write){{
            if(write.selectionStart!==write.value.length)window.moved=(window.moved||0)+1;
            document.execCommand('insertText',false,s);typed+=s}}
          if(r()<.02)save();
          if(r()<.006)openDay(plus(S.today,-1)).then(()=>openDay(S.today,true));
          setTimeout(step,r()<.05?300+r()*900:r()*12)}};
        step()""", None),
    ("UNTIL", "window.over"),
    ("UNTIL", "!L.dirty&&!L.saving"),
    (lambda: None, "WAIT"),
    ("return [typed,write.value,'caret moved '+(window.moved||0)+' times, '+(window.merges||0)+' merges'].join('\\x01')", check),
])
