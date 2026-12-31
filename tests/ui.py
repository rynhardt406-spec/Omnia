"""Opens the real page in a hidden window, on a throwaway folder, and walks it through steps.

A step is ("js to run", None or what to do with its result), ("SHOT", name),
("UNTIL", "js that becomes true"), or (a Python function, "WAIT") for something
that happens outside the page.
"""
import datetime as dt
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
sys.dont_write_bytecode = True
from omnia import app  # noqa: E402
from gi.repository import GLib, Gtk, WebKit2  # noqa: E402

tmp = tempfile.TemporaryDirectory()
D = Path(tmp.name) / "My Vault/Omnia"
D.mkdir(parents=True)
(D.parent / ".obsidian").mkdir()
W, H = (int(sys.argv[1]), int(sys.argv[2])) if len(sys.argv) > 2 else (1200, 800)
SHOTS = Path(sys.argv[3]) if len(sys.argv) > 3 else None
app.save_config = lambda c: None
fails, opened = [], []
HELP = """const R=t=>[...document.querySelectorAll('.om-task')].find(r=>r.textContent.includes(t));
const K=(e,k)=>e.dispatchEvent(new KeyboardEvent('keydown',{key:k,bubbles:true,cancelable:true}));
const Q=(s,t='')=>[...document.querySelectorAll(s)].find(r=>r.textContent.includes(t));
const P=(e,type,x,y)=>e.dispatchEvent(new PointerEvent(type,{bubbles:true,clientX:x,clientY:y,buttons:type==='pointerup'?0:1}));
const mid=e=>{const b=e.getBoundingClientRect();return [b.x+b.width/2,b.y+Math.min(b.height/2,20)]};
const pull1=(a,b)=>{const p=mid(a);P(a,'pointerdown',...p);P(a,'pointermove',p[0]+9,p[1]);b.scrollIntoView({block:'center'});const q=mid(b);P(a,'pointermove',...q);P(document.elementFromPoint(...q),'pointerup',...q)};
"""


def day(n):
    return (dt.date.today() + dt.timedelta(n)).isoformat()


def chk(name, ok):
    print("ok  " if ok else "FAIL", name)
    ok or fails.append(name)


def drive(steps, google=None, limit=58, **config):
    bridge = app.Bridge(app.Store(D), {**app.DEFAULTS, "start": "task", "photos": str(D.parent.parent / "Photos"), **config}, google)
    bridge.obsidian = opened.append
    bridge.boxd.memory, bridge.boxd.cache = D.parent.parent / "letterboxd.json", D.parent.parent / "posters"
    bridge.pictures.cache = D.parent.parent / "cache"
    bridge.open_accounts = lambda: opened.append("accounts")
    app.Page.CHECK_EVERY = 60
    win = Gtk.OffscreenWindow()
    win.set_default_size(W, H)
    page = app.Page(bridge)
    page.set_size_request(W, H)
    win.add(page)
    win.show_all()
    page.get_settings().set_enable_write_console_messages_to_stdout(True)
    finished = []

    def js(code, then):
        def done(view, r):
            try:
                x = view.evaluate_javascript_finish(r).to_string()
            except Exception as e:
                x = "ERR " + str(e)
            then(x)
        page.evaluate_javascript("(()=>{" + HELP + code + "})()", -1, None, None, None, done)

    def shot(name, then):
        if not SHOTS:
            return then()

        def done(view, r):
            view.get_snapshot_finish(r).write_to_png(str(SHOTS / f"{name}-{W}.png"))
            then()
        page.get_snapshot(WebKit2.SnapshotRegion.VISIBLE, WebKit2.SnapshotOptions.NONE, None, done)

    def go(i=0):
        if i == len(steps):
            finished.append(1)
            print("FAILED" if fails else "ALL OK", fails or "")
            Gtk.main_quit()
            return False
        a, b = steps[i]

        def after(ms=70):
            """Next step once the page has had its answers and drawn them."""
            idle = lambda r: GLib.timeout_add(20, after, 0) if r == "false" else go(i + 1)
            GLib.timeout_add(ms, lambda: js("return String(!busy&&!waiting.size)", idle) or False)
            return False
        if a == "SHOT":
            shot(b, after)
        elif a == "UNTIL":
            js(f"return String(!!({b}))", lambda r: after() if r == "true" else GLib.timeout_add(100, go, i))
        elif callable(a):
            a()
            after(300)
        else:
            def then(r):
                if b:
                    b(r)
                elif r.startswith("ERR"):
                    print("  js", r, "in", a)
                    fails.append(a[:60])
                after()
            js(a, then)
        return False

    def ready(r=""):
        if r == "true":
            go()
        else:
            GLib.timeout_add(50, lambda: js("return String(!!S&&!waiting.size)", ready) or False)
    ready()
    GLib.timeout_add_seconds(limit, lambda: (print("TIMEOUT"), Gtk.main_quit()))
    Gtk.main()
    sys.exit(bool(fails) or not finished)
