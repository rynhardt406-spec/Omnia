"""Rewrites the KJV into the page layouts publishers use, then checks every verse survives import.

Run:  python3 tests/test_epub.py
"""
import multiprocessing
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from omnia import epub  # noqa: E402
from omnia.canon import BOOKS  # noqa: E402

FN = '<a class="noteref" href="notes.xhtml#n1"><sup>a</sup></a>'


def dropcap(b, c, vs):      # chapter number as drop cap, verse 1 unnumbered, footnotes, section headings
    out = f'<h3 class="s1">A section heading</h3><p class="p"><span class="chapter-num">{c}</span>'
    for v, t in vs:
        out += (f"<sup>{v}</sup>" if v > 1 else "") + t + (FN if v % 5 == 0 else "") + " "
    return out + "</p>"


def dropcap_unclassed(b, c, vs):
    return f'<p><span class="calibre7">{c}</span>' + " ".join(
        (f'<span class="calibre9">{v}</span>' if v > 1 else "") + t for v, t in vs) + "</p>"


def bold(b, c, vs):
    return f"<h2>{b.singular} {c}</h2><p>" + " ".join(f"<b>{v}</b> {t}" for v, t in vs) + "</p>"


def linked(b, c, vs):       # numbers link back to the contents page
    return f'<h2><a href="toc.xhtml">Chapter {c}</a></h2>' + "".join(
        f'<p><a href="toc.xhtml"><sup>{v}</sup></a>&#160;{t}</p>' for v, t in vs)


def plain(b, c, vs):
    return f"<h3>CHAPTER {c}</h3><p>" + " ".join(f"{v} {t}" for v, t in vs) + "</p>"


def lines(b, c, vs):
    return f"<p>Chapter {c}</p>" + "".join(f"<p>{v}. {t}</p>" for v, t in vs)


def colon(b, c, vs):
    return "<p>" + "<br/>".join(f"{c}:{v} {t}" for v, t in vs) + "</p>"


def afrikaans(b, c, vs):
    return f"<h2>{b.singular} {c}</h2><p>" + " ".join(f'<span class="vers">{v}</span>{t}' for v, t in vs) + "</p>"


def make(path, bible, style, per_chapter, title):
    docs, nav = [], []
    for idx, chs in bible.items():
        b = BOOKS[idx]
        name = title(b)
        chunks = [style(b, c, [(v, epub.to_plain(r[0]).replace("&", "&amp;").replace("<", "")) for v, r in vs.items()])
                  for c, vs in chs.items()]
        links = "".join(f'<li><a href="#c{c}">{c}</a></li>' for c in chs)
        chunks[0] = f"<h1>{name}</h1><ul>{links}</ul>" + chunks[0]
        start = len(docs)
        docs += chunks if per_chapter else ["".join(chunks)]
        nav.append((f"part{start:04}.xhtml", name))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                   '<rootfiles><rootfile full-path="c.opf"/></rootfiles></container>')
        items = "".join(f'<item id="d{i}" href="part{i:04}.xhtml" media-type="application/xhtml+xml"/>' for i in range(len(docs)))
        z.writestr("c.opf", '<package xmlns="http://www.idpf.org/2007/opf" xmlns:dc="http://purl.org/dc/elements/1.1/">'
                   f'<metadata><dc:title>Test</dc:title></metadata><manifest>{items}'
                   '<item id="n" href="nav.xhtml" properties="nav" media-type="application/xhtml+xml"/></manifest><spine>'
                   '<itemref idref="n"/>' + "".join(f'<itemref idref="d{i}"/>' for i in range(len(docs))) + "</spine></package>")
        z.writestr("nav.xhtml", "<html><body><ol>" + "".join(f'<li><a href="{f}">{n}</a></li>' for f, n in nav) + "</ol></body></html>")
        for i, d in enumerate(docs):
            z.writestr(f"part{i:04}.xhtml", f"<html><head><title>x</title></head><body>{d}</body></html>")


def words(h):
    return re.sub(r"\W+", " ", epub.to_plain(h)).strip()


CASES = [(dropcap, True), (dropcap_unclassed, False), (bold, True), (linked, False),
         (plain, False), (lines, True), (colon, False), (afrikaans, False)]
AF = {0: "Genesis", 1: "Eksodus", 42: "Die Evangelie volgens Johannes", 61: "1 Johannes", 25: "Esegiël", 65: "Openbaring"}
SRC = {}


def load():
    SRC.update(epub.parse(ROOT / "data" / "King James Version.epub")["books"])


def check(i):
    style, per = CASES[i]
    names = AF if style is afrikaans else None
    bible = {k: SRC[k] for k in names} if names else SRC
    with tempfile.NamedTemporaryFile(suffix=".epub") as f:
        make(f.name, bible, style, per, (lambda b: names[b.idx]) if names else (lambda b: b.name))
        got = epub.parse(f.name)["books"]
    want = {(b, c, v): words(r[0]) for b, cs in bible.items() for c, vs in cs.items() for v, r in vs.items()}
    have = {(b, c, v): words(r[0]) for b, cs in got.items() for c, vs in cs.items() for v, r in vs.items()}
    wrong = [k for k in want if have.get(k) != want[k]]
    extra = [k for k in have if k not in want]
    ok = len(wrong) <= len(want) * 0.001 and not extra
    msg = f"{'ok  ' if ok else 'FAIL'} {style.__name__:18} {len(want) - len(wrong)}/{len(want)} verses exact, {len(extra)} extra"
    for k in (wrong + extra)[:4]:
        msg += f"\n       {BOOKS[k[0]].name} {k[1:]} | got: {(have.get(k) or '-')[:70]} | want: {(want.get(k) or '-')[:50]}"
    return ok, msg


def check_numbering(style):
    """Hebrew-style numbering: Joel in 4 chapters, Malachi 3 with 24 verses, 3 John 15, two extra verses per psalm."""
    def ch(n):
        return {v: (f"Sentence {chr(96 + v % 26 + 1)} of a text long enough to look like a real verse, which goes on for a "
                    "good while so that it is realistic.", "", True) for v in range(1, n + 1)}
    ix = {b.code: b.idx for b in BOOKS}
    bible = {ix["PSA"]: {c + 1: ch(n + 2) for c, n in enumerate(BOOKS[ix["PSA"]].counts)},
             ix["JOL"]: {1: ch(20), 2: ch(27), 3: ch(5), 4: ch(21)}, ix["MAL"]: {1: ch(14), 2: ch(17), 3: ch(24)}, ix["3JN"]: {1: ch(15)}}
    with tempfile.NamedTemporaryFile(suffix=".epub") as f:
        make(f.name, bible, style, False, lambda b: b.name)
        got = epub.parse(f.name)["books"]
    bad = [(BOOKS[b].code, c) for b, cs in bible.items() for c, vs in cs.items() if set(got.get(b, {}).get(c, {})) != set(vs)]
    return not bad, f"{'FAIL' if bad else 'ok  '} other numbering, {style.__name__} {bad[:5] or ''}"


def main():
    load()                                      # forked workers share the parsed source
    with multiprocessing.get_context("fork").Pool(min(4, max(1, (os.cpu_count() or 2) - 1))) as pool:
        results = pool.map(check, range(len(CASES)), chunksize=1)
        results += pool.map(check_numbering, [dropcap, linked, lines, colon, bold, plain])
    print("\n".join(m for _, m in results))
    sys.exit(not all(ok for ok, _ in results))


if __name__ == "__main__":
    main()
