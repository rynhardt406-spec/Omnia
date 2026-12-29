"""Book names, abbreviations and chapter/verse counts."""
import json
import re
import unicodedata
from pathlib import Path

VERSES = json.loads((Path(__file__).parent / "verse_counts.json").read_text())

# code, name, number prefix, match words (English / Afrikaans / common short forms)
_RAW = """
GEN|Genesis||genesis gen ge gn
EXO|Exodus||exodus exod exo ex eksodus eks
LEV|Leviticus||leviticus lev lv levitikus
NUM|Numbers||numbers num nm nb numeri
DEU|Deuteronomy||deuteronomy deut deu dt deuteronomium
JOS|Joshua||joshua josh jos josua
JDG|Judges||judges judg jdg jg rigters
RUT|Ruth||ruth rth ru rut
1SA|1 Samuel|1|samuel sam sa sm
2SA|2 Samuel|2|samuel sam sa sm
1KI|1 Kings|1|kings kgs ki kin konings kon
2KI|2 Kings|2|kings kgs ki kin konings kon
1CH|1 Chronicles|1|chronicles chron chr ch kronieke kron
2CH|2 Chronicles|2|chronicles chron chr ch kronieke kron
EZR|Ezra||ezra ezr esra
NEH|Nehemiah||nehemiah neh nehemia
EST|Esther||esther esth est ester
JOB|Job||job jb
PSA|Psalms||psalms psalm psalter pss psa ps
PRO|Proverbs||proverbs proverb prov pro prv pr spreuke spr
ECC|Ecclesiastes||ecclesiastes eccles eccl ecc qoheleth prediker pred
SNG|Song of Solomon||song songs canticles sos sng hooglied
ISA|Isaiah||isaiah isa is jesaja jes
JER|Jeremiah||jeremiah jer jeremia
LAM|Lamentations||lamentations lam klaagliedere klaagl
EZK|Ezekiel||ezekiel ezek eze ezk esegiel eseg
DAN|Daniel||daniel dan dn
HOS|Hosea||hosea hos
JOL|Joel||joel jol jl
AMO|Amos||amos amo am
OBA|Obadiah||obadiah obad oba ob obadja
JON|Jonah||jonah jon jnh jona
MIC|Micah||micah mic mi miga
NAM|Nahum||nahum nah nam na
HAB|Habakkuk||habakkuk hab habakuk
ZEP|Zephaniah||zephaniah zeph zep sefanja sef
HAG|Haggai||haggai hag hg
ZEC|Zechariah||zechariah zech zec sagaria sag
MAL|Malachi||malachi mal maleagi
MAT|Matthew||matthew matt mat mt matteus matheus
MRK|Mark||mark mrk mk markus
LUK|Luke||luke luk lk lukas
JHN|John||john jhn jn joh johannes
ACT|Acts||acts act ac handelinge hand
ROM|Romans||romans rom rm romeine
1CO|1 Corinthians|1|corinthians cor co korintiers korinthiers kor
2CO|2 Corinthians|2|corinthians cor co korintiers korinthiers kor
GAL|Galatians||galatians gal galasiers
EPH|Ephesians||ephesians eph efesiers ef
PHP|Philippians||philippians phil php filippense fil
COL|Colossians||colossians col kolossense kol
1TH|1 Thessalonians|1|thessalonians thess thes th tessalonisense tess
2TH|2 Thessalonians|2|thessalonians thess thes th tessalonisense tess
1TI|1 Timothy|1|timothy tim ti timoteus
2TI|2 Timothy|2|timothy tim ti timoteus
TIT|Titus||titus tit
PHM|Philemon||philemon philem phlm phm filemon
HEB|Hebrews||hebrews heb hebreers
JAS|James||james jas jm jakobus jak
1PE|1 Peter|1|peter pet pe pt petrus
2PE|2 Peter|2|peter pet pe pt petrus
1JN|1 John|1|john jhn jn joh johannes
2JN|2 John|2|john jhn jn joh johannes
3JN|3 John|3|john jhn jn joh johannes
JUD|Jude||jude jud judas
REV|Revelation||revelation revelations apocalypse rev rv openbaring openb
TOB|Tobit||tobit tob
JDT|Judith||judith jdt
WIS|Wisdom||wisdom wis
SIR|Sirach||sirach ecclesiasticus sir
BAR|Baruch||baruch bar
1MA|1 Maccabees|1|maccabees macc mac
2MA|2 Maccabees|2|maccabees macc mac
"""


class Book:
    __slots__ = ("idx", "code", "name", "num", "words", "counts")

    def __init__(self, idx, code, name, num, words):
        self.idx, self.code, self.name, self.num = idx, code, name, num
        self.words = words.split()
        self.counts = VERSES.get(code, [])

    @property
    def singular(self):
        """Name used for one chapter: 'Psalm 23', not 'Psalms 23'."""
        return "Psalm" if self.code == "PSA" else self.name


BOOKS = [Book(i, *line.split("|")) for i, line in enumerate(_RAW.strip().splitlines())]
BY_CODE = {b.code: b for b in BOOKS}
PROTESTANT = BOOKS[:66]
TOTAL_CHAPTERS = sum(len(b.counts) for b in PROTESTANT)

SECTIONS = [("Law", 0, 5), ("History", 5, 17), ("Poetry and Wisdom", 17, 22),
            ("Major Prophets", 22, 27), ("Minor Prophets", 27, 39),
            ("Gospels and Acts", 39, 44), ("Letters of Paul", 44, 57),
            ("General Letters", 57, 65), ("Revelation", 65, 66)]

_WORDS = {}
for _b in BOOKS:
    for _w in _b.words:
        _WORDS.setdefault(_w, {})[_b.num] = _b

_ORD = {"1": "1", "2": "2", "3": "3", "i": "1", "ii": "2", "iii": "3",
        "first": "1", "second": "2", "third": "3", "1st": "1", "2nd": "2", "3rd": "3",
        "eerste": "1", "tweede": "2", "derde": "3", "fourth": "4", "fifth": "5"}
_FILLER = set("""the a an of to from by for in and or book books gospel epistle epistles letter
letters general according paul pauls apostle apostles called commonly otherwise moses mosis st
saint s divine prophet prophets preacher solomon solomons jeremiah praises song songs holy
catholic new testament king kings acts wisdom evangelist theologian jesus christ
die van aan volgens brief briewe boek evangelie algemene profeet het
""".split())
# When a title holds several book words, the more specific one wins.
_WEAK = {"SNG", "JER", "1KI", "2KI", "ACT", "WIS", "JHN"}


def norm(s):
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = re.sub(r"['’‘`]", "", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def match_book(text):
    """Return the Book named by a heading such as 'The First Epistle General of John'."""
    n = norm(text)
    if not n or len(n) > 110:
        return None
    toks = re.sub(r"\b([123])([a-z]{2,})\b",
                  lambda m: m[0] if m[0] in _ORD else m[1] + " " + m[2], n).split()
    number, hits, loose = None, [], 0
    for t in toks:
        if t in _ORD and number is None:
            number = _ORD[t]
        elif t in _ORD:
            continue
        base = t if t in _WORDS else (t[:-1] if t.endswith("s") and t[:-1] in _WORDS else None)
        if base and t not in _ORD:
            hits.append(base)
        elif t not in _FILLER and t not in _ORD:
            loose += 1
    if loose or not hits:
        return None
    # Two-letter abbreviations only count when they are the entire name.
    if len(toks) > 2:
        hits = [h for h in hits if len(h) > 3 or h in ("job", "act")]
    found = []
    for h in hits:
        group = _WORDS[h]
        b = group.get(number) or group.get("")
        if b and b not in found:
            found.append(b)
    if not found:
        return None
    strong = [b for b in found if b.code not in _WEAK] or found
    return strong[0] if len({b.code for b in strong}) == 1 else None


def is_title_filler(text):
    """True for leftovers of a book title such as 'The First Book of Moses, Commonly Called'."""
    return all(t in _FILLER or t in _ORD or t in _WORDS for t in norm(text).split())


def match_book_chapter(text):
    """'Genesis 12', 'Psalm 23', '1 John 4' -> (Book, chapter) or None."""
    m = re.match(r"^\s*(.+?)[\s,.:-]*(?:chapter|hoofstuk)?\s*(\d{1,3})\s*$", text, re.I)
    if not m or ":" in text:
        return None
    b = match_book(m[1])
    return (b, int(m[2])) if b else None


def parse_ref(text):
    """'jn 3:16-18' -> (Book, chapter, verse|None, end|None) or None."""
    m = re.match(r"^\s*([1-3iI]*\s*[^\d:]+?)\.?\s*(?:(\d{1,3})(?:\s*[:.v ]\s*(\d{1,3})"
                 r"(?:\s*[-–]\s*(\d{1,3}))?)?)?\s*$", text)
    if not m:
        return None
    b = match_book(m[1]) or _prefix(m[1])
    if not b:
        return None
    ch, v, e = (int(x) if x else None for x in m.groups()[1:])
    if b.counts and len(b.counts) == 1 and ch and ch > 1 and v is None:
        ch, v = 1, ch                       # 'Jude 5' means verse 5
    return b, ch or 1, v, e


def _prefix(text):
    m = re.match(r"^([123]?)\s*([a-z ]{2,})$", norm(text))
    if not m:
        return None
    for b in BOOKS:
        if b.num == m[1] and norm(b.name).lstrip("123 ").startswith(m[2].strip()):
            return b
    return None


def ref_str(book, ch, verses=None):
    s = f"{BOOKS[book].singular} {ch}"
    if verses:
        s += ":" + compact(verses)
    return s


def compact(nums):
    """[1,2,3,5] -> '1-3,5'"""
    nums, out, i = sorted(set(nums)), [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        out.append(str(nums[i]) if i == j else f"{nums[i]}-{nums[j]}")
        i = j + 1
    return ",".join(out)
