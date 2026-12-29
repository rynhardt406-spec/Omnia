"""Turn almost any Bible EPUB into clean book / chapter / verse rows.

Publishers mark verses in very different ways, so three readers are tried and
the one that lines up best with the known chapter and verse counts wins, book by book:

  marked  - verse numbers in their own element: <sup>16</sup>, <span class="v">16</span>
  colon   - numbers written in the text: '3:16 For God so loved...'
  plain   - bare numbers in the text: '16 For God so loved...'
"""
import html
import posixpath
import re
import zipfile
from html.parser import HTMLParser
from urllib.parse import unquote
from xml.etree import ElementTree as ET

from .canon import BOOKS, BY_CODE, is_title_filler, match_book, match_book_chapter

BLOCK = set("""p div h1 h2 h3 h4 h5 h6 li ul ol dl dt dd table tr td th blockquote section article
header footer nav aside body figure figcaption hr pre center""".split())
HEAD = {"h1", "h2", "h3", "h4", "h5", "h6"}
VOID = set("br hr img meta link input col area base source wbr".split())
SKIP_TAG = {"script", "style", "head", "svg", "nav", "rt"}
NOTE_CLASS = re.compile(r"(foot|end|cross)-?_?(note|ref)|note(ref|mark|backref|call)|\bxref|\bxt\b|\bfnote|\bfn\b|\brf\b", re.I)
TITLE_CLASS = re.compile(r"head|title|\bmt\d?\b|\bms\d?\b|\bs[1-4]?\b|psalmlabel|chapter|book|\bct\b|\bcn\b|\bd\b|\bqa\b|subhead", re.I)
CHAP_CLASS = re.compile(r"chap|psalmlabel|\bcn\b|\bcnum|drop-?cap|\bc\b", re.I)
VERSE_CLASS = re.compile(r"verse|\bvn?\b|\bvs\b|vnum|v-num|v_num|\bver\b", re.I)
POETRY_CLASS = re.compile(r"\bq[1-4]?\b|poet|\bline|indent|stanza|\bpi\d?\b", re.I)
RED_CLASS = re.compile(r"\bwj\b|\bwoc\b|words?-?of-?(christ|jesus)|jesus|red-?letter|\bred\b", re.I)
NUM = re.compile(r"^[\s\[(]*(?:(\d{1,3})\s*:\s*)?(\d{1,3})(?:\s*[-–]\s*\d{1,3})?[\s\])..]*$")
CHAP_WORD = re.compile(r"^\s*(?:chapter|psalm|hoofstuk|kapitel|cap[ií]tulo|chapitre)\s+(\d{1,3})\s*$", re.I)


class EpubError(Exception):
    """A problem worth showing to the reader in plain words."""


class Run:
    __slots__ = ("text", "it", "wj", "own", "strong", "chap", "link", "anchor")

    def __init__(self, text="", it=False, wj=False, own=False, strong=False,
                 chap=False, link=False, anchor=None):
        self.text, self.it, self.wj, self.own = text, it, wj, own
        self.strong, self.chap, self.link, self.anchor = strong, chap, link, anchor


class Block:
    __slots__ = ("tag", "cls", "runs")

    def __init__(self, tag, cls):
        self.tag, self.cls, self.runs = tag, cls, []

    @property
    def text(self):
        return re.sub(r"\s+", " ", "".join(r.text for r in self.runs)).strip()


class Flattener(HTMLParser):
    """XHTML -> flat list of Blocks, dropping footnotes and navigation."""

    def __init__(self, fname):
        super().__init__(convert_charrefs=True)
        self.fname, self.stack, self.skip = fname, [], None
        self.blocks = [Block("body", "")]
        self.blocks[0].runs.append(Run(anchor=(fname, "")))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if tag == "br":
            self.blocks[-1].runs.append(Run("\n"))
            return
        if tag in VOID:
            return
        etype = (a.get("epub:type") or "") + " " + (a.get("role") or "")
        note = ("note" in etype or NOTE_CLASS.search(cls)) and not VERSE_CLASS.search(cls)
        self.stack.append((tag, cls, a))
        if self.skip is None and (tag in SKIP_TAG or note):
            self.skip = len(self.stack)
        if self.skip is None:
            if tag in BLOCK:
                self.blocks.append(Block(tag, cls))
            if a.get("id") or (tag == "a" and a.get("name")):
                self.blocks[-1].runs.append(Run(anchor=(self.fname, a.get("id") or a.get("name"))))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                break
        else:
            return
        del self.stack[i:]
        if self.skip is not None:
            if len(self.stack) < self.skip:
                self.skip = None
            return
        if tag in BLOCK:
            parent = next((s for s in reversed(self.stack) if s[0] in BLOCK), ("body", "", {}))
            self.blocks.append(Block(parent[0], parent[1]))

    def handle_data(self, data):
        if self.skip is not None or not data:
            return
        it = wj = strong = chap = link = own = False
        for tag, cls, a in reversed(self.stack):
            inline = tag not in BLOCK
            if inline:
                own = True
                it |= tag in ("i", "em") or cls in ("add", "it", "italic")
                strong |= tag == "sup"
                strong |= bool(VERSE_CLASS.search(cls))
                chap |= bool(CHAP_CLASS.search(cls))
                link |= tag == "a" and bool(a.get("href"))
            wj |= bool(RED_CLASS.search(cls))
            if not inline and not wj:
                break
        # A superscript letter or symbol is a footnote caller, not scripture.
        if strong and re.fullmatch(r"\s*[a-z*†‡§¶,]{1,3}\s*", data) and self.stack[-1][0] in ("sup", "a"):
            return
        self.blocks[-1].runs.append(Run(data, it, wj, own, strong, chap, link))


# ---------------------------------------------------------------- opening the file

def _strip(tag):
    return tag.rsplit("}", 1)[-1]


def _xml(data):
    return ET.fromstring(data.lstrip(b"\xef\xbb\xbf"))


def open_epub(path):
    """-> (title, [(filename, bytes)], {(file, fragment): label})"""
    try:
        z = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        raise EpubError("This file isn't a readable EPUB. It may be damaged or only partly downloaded.")
    names = set(z.namelist())
    locked = "META-INF/rights.xml" in names
    if "META-INF/encryption.xml" in names:  # scrambled fonts are harmless, scrambled pages are not
        locked |= bool(re.search(rb"CipherReference[^>]*URI=[\"'][^\"']+\.x?html?[\"']", z.read("META-INF/encryption.xml"), re.I))
    if locked:
        raise EpubError("This EPUB is copy-protected (DRM), so its text can't be read. "
                        "Look for a DRM-free copy.")
    try:
        root = _xml(z.read("META-INF/container.xml"))
        opf = next(e.get("full-path") for e in root.iter() if _strip(e.tag) == "rootfile")
        pkg = _xml(z.read(opf))
    except (KeyError, StopIteration, ET.ParseError):
        raise EpubError("This EPUB is missing its table of parts, so it can't be opened.")
    base = posixpath.dirname(opf)

    def full(href, rel=base):
        return posixpath.normpath(posixpath.join(rel, unquote(href)))

    title, items, spine, toc_files = "", {}, [], []
    for e in pkg.iter():
        t = _strip(e.tag)
        if t == "title" and not title:
            title = (e.text or "").strip()
        elif t == "item" and e.get("href"):
            items[e.get("id")] = full(e.get("href"))
            if e.get("media-type") == "application/x-dtbncx+xml" or "nav" in (e.get("properties") or "").split():
                toc_files.append(full(e.get("href")))
        elif t == "itemref":
            spine.append(e.get("idref"))
    docs = []
    for s in spine:
        f = items.get(s)
        if f in names:
            docs.append((f, z.read(f)))
    toc = {}
    for f in toc_files:
        if f not in names:
            continue
        raw, rel = z.read(f).decode("utf-8", "replace"), posixpath.dirname(f)
        pairs = re.findall(r"<text>\s*(.*?)\s*</text>.*?<content[^>]*?src=[\"']([^\"']+)", raw, re.S)
        pairs += [(b, a) for a, b in re.findall(r"<a[^>]*?href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", raw, re.S)]
        for label, href in pairs:
            label = html.unescape(re.sub(r"<[^>]+>", "", label)).strip()
            file, _, frag = html.unescape(href).partition("#")
            toc.setdefault((full(file, rel), frag), label)
    return title, docs, toc


def flatten(docs):
    out = []
    for fname, data in docs:
        p = Flattener(fname)
        m = re.match(rb"""<\?xml[^>]*encoding=["']([\w-]+)""", data.lstrip(b"\xef\xbb\xbf"))
        enc = m[1].decode() if m else "utf-8"
        try:
            text = data.decode(enc, "replace")
        except LookupError:
            text = data.decode("utf-8", "replace")
        p.feed(text.lstrip("\ufeff"))
        p.close()
        out.append((fname, [b for b in p.blocks if b.runs]))
    return out


# ---------------------------------------------------------------- finding books

def split_books(files, toc):
    """Assign every block to a book. -> {book_idx: [items]} where an item is a Block or ('chap', n)."""
    books, cur = {}, None
    for fname, blocks in files:
        stem = posixpath.basename(fname).rsplit(".", 1)[0].upper()
        code = re.sub(r"^\d+[-_](?=[A-Z0-9]{3}$)", "", stem)
        first, locked = True, code in BY_CODE       # a file called GEN.xhtml is Genesis, full stop
        if locked:
            cur, first = BY_CODE[code], False
        elif stem in ("INDEX", "COPYRIGHT", "COVER", "TOC", "NAV", "FRT", "GLO"):
            cur = None
        for b in blocks:
            for r in b.runs:
                label = toc.get(r.anchor) if r.anchor else None
                if not label:
                    continue
                bc = match_book_chapter(label)
                bk = bc[0] if bc else match_book(label)
                if bk and not locked:
                    cur, first = bk, False
                m = CHAP_WORD.match(label)
                if (bc or m) and cur:
                    books.setdefault(cur.idx, []).append(("chap", bc[1] if bc else int(m[1])))
            t = b.text
            if not t:
                continue
            titled = b.tag in HEAD or TITLE_CLASS.search(b.cls)
            linked = all(r.link for r in b.runs if r.text.strip())
            if len(t) < 110 and (titled or (first and not linked)):
                bc = match_book_chapter(t)
                bk = bc[0] if bc else match_book(t)
                # 'of Jeremiah' is the second line of Lamentations' title, not a new book.
                if bk and not bc and t.lower().startswith("of "):
                    bk = None
                if bk and not locked and bk is not cur:
                    cur, first = bk, False
                if bc and cur:
                    books.setdefault(cur.idx, []).append(("chap", bc[1]))
                    continue
                if bk and titled:
                    continue
            if cur:
                books.setdefault(cur.idx, []).append(b)
    return books


# ---------------------------------------------------------------- finding verses

def _clean(s):
    return re.sub(r"\s+", " ", s.replace("¶", ""))


def tokens(items, mode):
    """Blocks -> ('para', poetry) ('head', text) ('chap', n) ('num', ch, v, strong) ('text', run)"""
    out = []
    for b in items:
        if isinstance(b, tuple):
            out.append(b)
            continue
        t = b.text
        runs = [r for r in b.runs if r.text]
        solid = [r for r in runs if r.text.strip()]
        if not solid:
            continue
        titled = b.tag in HEAD or bool(TITLE_CLASS.search(b.cls))
        m = CHAP_WORD.match(t)
        if m:
            out.append(("chap", int(m[1])))
            continue
        if re.fullmatch(r"\d{1,3}\.?", t):
            if all(r.link for r in solid) and not titled:
                continue                                    # navigation link
            out.append(("num", None, int(t.rstrip(".")), False) if not titled
                       else ("chap", int(t.rstrip("."))))
            continue
        if len(solid) > 2 and all(r.link for r in solid):
            continue                                        # row of links
        out.append(("para", bool(POETRY_CLASS.search(b.cls))))
        has_num = any(r.own and NUM.match(r.text) for r in solid)
        if titled and not has_num and b.tag != "p" or (b.tag in HEAD and not has_num):
            out.append(("head", _clean(t).strip()))
            continue
        for r in runs:
            if mode == "marked":
                m = NUM.match(r.text) if r.own else None
                if m:
                    if r.chap and not r.strong:
                        out.append(("chap", int(m[2])))
                    else:
                        out.append(("num", int(m[1]) if m[1] else None, int(m[2]), r.strong))
                    continue
                out.append(("text", r.text, r))
            else:
                pat = (r"(?<![\d:])(\d{1,3}):(\d{1,3})(?![\d:])" if mode == "colon"
                       else r"(?<![\d:,.])()(\d{1,3})(?=[\s.]|[^\W\d_]|[“‘\"'])")
                pos = 0
                for m in re.finditer(pat, r.text):
                    if m.start() > pos:
                        out.append(("text", r.text[pos:m.start()], r))
                    out.append(("num", int(m[1]) if m[1] else None, int(m[2]), False, m[0], r))
                    pos = m.end()
                if pos < len(r.text):
                    out.append(("text", r.text[pos:], r))
    return out


class Verse:
    __slots__ = ("parts", "heads", "para")

    def __init__(self, heads, para):
        self.parts, self.heads, self.para = [], heads, para

    def add(self, text, run=None):
        t = html.escape(_clean(text), quote=False)
        if run is not None and t.strip():
            if run.it:
                t = f"<i>{t}</i>"
            if run.wj:
                t = f'<span class="wj">{t}</span>'
        self.parts.append(t)

    def html(self):
        s = re.sub(r"\s+", " ", "".join(self.parts))
        s = s.replace("</span><span class=\"wj\">", "").replace("</i><i>", "")
        s = re.sub(r"(\s*<br>\s*)+", "<br>", s)
        s = re.sub(r"^(?:\s|<br>)+|(?:\s|<br>)+$", "", s)
        return re.sub(r"^((?:<[^>]+>)+)\s+", r"\1", s)


def assemble(items, book, mode):
    """Walk the tokens, accepting a number only where the verse sequence allows it."""
    toks = tokens(items, mode)
    nums = [(i, t) for i, t in enumerate(toks) if t[0] in ("num", "chap")]
    nxt = {i: nums[k + 1][1] if k + 1 < len(nums) else None for k, (i, _) in enumerate(nums)}
    counts = book.counts
    chapters, ch, v = {}, 0, 0
    cur, heads, para, before = None, [], True, []

    # Some traditions number differently: Joel has 4 chapters in Hebrew-style Bibles, Malachi 3 has 24 verses.
    last = max(len(counts), 1) + (book.code == "JOL")

    def limit(c, step=2):
        """Highest believable verse number. The very next number is trusted further than a jump."""
        room = 25 if step == 1 else 3
        return counts[c - 1] + room if 0 < c <= len(counts) else (30 if c <= last else 0) if counts else 180

    def start_chapter(n):
        nonlocal ch, v, cur, heads, before, para
        if n == ch and v == 0:
            return
        ch, v, cur, before, para = n, 0, None, [], True
        heads = [h for h in heads if h]
        chapters.setdefault(ch, {})

    def start_verse(n):
        nonlocal v, cur, heads, para
        v = n
        cur = Verse(heads, para)
        chapters[ch][n] = cur
        heads, para = [], False

    def flush_before(as_verse_one):
        """Words between a chapter mark and its first number: a psalm title, or an unnumbered verse 1."""
        nonlocal before
        if before:
            if as_verse_one:
                start_verse(1)
                for t, r in before:
                    cur.add(t, r)
            else:
                t = _clean("".join(x for x, _ in before)).strip()
                if 2 < len(t) < 300:
                    heads.append(t)
        before = []

    def filled():
        return max((c for c, vs in chapters.items() if vs), default=0)

    for i, t in enumerate(toks):
        kind = t[0]
        if kind == "para":
            para = True
            # After the last verse of a book, longer paragraphs are licence text or back matter.
            if cur is not None and counts and ch == len(counts) and v >= counts[-1] and any(
                    re.search(r"\w", p) for p in cur.parts):
                tail = "".join(x[1] for x in toks[i + 1:i + 12] if x[0] == "text")
                follows = next((x for x in toks[i + 1:i + 4] if x[0] == "num"), None)
                if follows and follows[2] == v + 1:
                    pass                        # one more verse than the KJV, as in 3 John 15
                elif len(tail) > 120 or tail.lstrip().startswith("*"):
                    break
            if cur is not None:
                cur.parts.append("<br>" if t[1] else " ")
            elif before:
                before.append((" ", None))
        elif kind == "head":
            if not re.fullmatch(r"[\d\s:–-]+", t[1]) and not (filled() == 0 and is_title_filler(t[1])):
                heads.append(t[1])
        elif kind == "chap":
            n = t[1]
            # Contents lists run through every chapter without verses; only real progress counts.
            if n <= last and (n == filled() + 1 or n > ch or (n == ch and v == 0)):
                if n != ch:
                    if before and ch and v == 0:
                        flush_before(True)
                    start_chapter(n)
            elif 0 < n <= last and not chapters.get(n):
                start_chapter(n)
        elif kind == "num":
            tch, n, strong = t[1], t[2], t[3]
            after = nxt.get(i)
            an = after[2] if after and after[0] == "num" else None
            ok = False
            if tch is not None:
                if tch == ch and v < n <= v + 3 and n <= limit(ch, n - v):
                    ok = True
                elif n == 1 and tch in (ch + 1, filled() + 1) and 0 < tch <= last:
                    start_chapter(tch)
                    ok = True
            else:
                newch = filled() + 1
                if n == newch and an in (1, 2) and newch <= last \
                        and not (n == v + 1 and an == n + 1 and ch) and (ch == 0 or v > 1 or ch < n):
                    start_chapter(n)            # chapter number set as a drop cap
                    if an == 2:
                        start_verse(1)
                    continue
                if ch == 0 and n == 1:
                    start_chapter(1)
                step = 1 if mode == "plain" else 3
                if ch and v < n <= v + step and n <= limit(ch, n - v):
                    ok = True
                elif strong and ch and v < n <= limit(ch) and n < v + 12 and an == n + 1:
                    ok = True                   # pick the thread up again after a gap
                elif n == 1 and v > 1 and an in (2, 3) and ch < last:
                    start_chapter(ch + 1)       # numbering restarted: next chapter
                    ok = True
            if ok:
                if v == 0:
                    flush_before(n == 2)
                start_verse(n)
            elif len(t) > 4:                    # an ordinary number in the text
                (cur.add(t[4], t[5]) if cur else before.append((t[4], t[5])) if ch else None)
            elif not strong and not chapters.get(n) and cur is not None and mode == "marked":
                cur.add(str(n))
        elif kind == "text":
            if cur is not None:
                if t[1] == "\n":
                    cur.parts.append("<br>")
                else:
                    if t[1].strip():
                        para = False
                        if heads:               # heading fell in the middle of a verse
                            cur.parts.append("<br>")
                            heads = []
                    cur.add(t[1], t[2])
            elif ch:
                before.append((t[1], t[2]))
    if v == 0 and before and ch:
        flush_before(True)

    out = {}
    for c, vs in chapters.items():
        rows = {}
        for n, vv in vs.items():
            h = vv.html()
            if re.search(r"\w", re.sub(r"<[^>]+>", "", h)):
                rows[n] = (h, " · ".join(dict.fromkeys(vv.heads)), vv.para)
        if rows:
            out[c] = rows
    return out


def score(chapters, book):
    """Share of the expected verses that were found (0..1)."""
    if not book.counts:
        return min(1.0, sum(len(v) for v in chapters.values()) / 100)
    hit = sum(min(len([n for n in vs if n <= book.counts[c - 1] + 2]), book.counts[c - 1])
              for c, vs in chapters.items() if 0 < c <= len(book.counts))
    return hit / sum(book.counts)


def to_plain(h):
    s = re.sub(r"<br>", " ", h)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def parse(path, progress=lambda done, total, label: None):
    """-> {'title', 'books': {idx: {ch: {v: (html, heading, para)}}}, 'report': {...}}"""
    title, docs, toc = open_epub(path)
    progress(0, 1, "Opening")
    books = split_books(flatten(docs), toc)
    result, coverage = {}, {}
    for k, (idx, items) in enumerate(sorted(books.items())):
        book = BOOKS[idx]
        progress(k, len(books), book.name)
        best, best_s, how = {}, 0, ""
        for mode in ("marked", "colon", "plain"):
            got = assemble(items, book, mode)
            s = score(got, book)
            if s > best_s + 0.005:
                best, best_s, how = got, s, mode
            if best_s > 0.985:
                break
        if best_s >= 0.05:
            result[idx] = best
            coverage[idx] = (round(best_s, 4), how)
    total = sum(len(vs) for b in result.values() for vs in b.values())
    if total < 20:
        raise EpubError("No Bible verses were found in this EPUB. It may be a study guide or a "
                        "scanned (picture) edition instead of a text Bible.")
    return {"title": title or "Untitled Bible", "books": result, "coverage": coverage, "verses": total}
