"""Load a folder of India Code PDFs named "India Law NN <Act> <year>.pdf" into the law store and vector DB:
python -m app.ingest_acts path/to/folder
BNS and BNSS go through ingest_bns. All text is kept: sections one by one, Schedules (CPC Orders) as parts."""
import hashlib, re, sys
from bisect import bisect_left
from pathlib import Path
from . import ingest_bns, law, vectors
from .db import conn

# number in the file name: (key, title, in force from, how people name it in a question)
# Dates were typed from general knowledge, not read from the PDFs. Several Acts commenced in phases.
ACTS = {
    0: ("const", "Constitution", "1950-01-26", r"constitution"),
    3: ("bsa", "BSA 2023", "2024-07-01", r"\bbsa\b|sakshya|evidence act"),
    4: ("cpc", "CPC 1908", "1909-01-01", r"\bcpc\b|civil procedure"),
    5: ("lsa", "Legal Services Authorities Act 1987", "1995-11-09", r"legal services"),
    6: ("rti", "RTI Act 2005", "2005-10-12", r"\brti\b|right to information"),
    7: ("mva", "Motor Vehicles Act 1988", "1989-07-01", r"\bmva\b|motor vehicle"),
    8: ("railways", "Railways Act 1989", "1990-07-01", r"railways? act"),
    9: ("metro", "Metro Railways (O&M) Act 2002", "2002-12-17", r"metro"),
    10: ("rera", "RERA 2016", "2017-05-01", r"\brera\b|real estate"),
    11: ("tpa", "Transfer of Property Act 1882", "1882-07-01", r"transfer of property"),
    12: ("regn", "Registration Act 1908", "1909-01-01", r"registration act"),
    13: ("clinical", "Clinical Establishments Act 2010", "2012-03-01", r"clinical establishment"),
    14: ("mhca", "Mental Healthcare Act 2017", "2018-05-29", r"mental health"),
    15: ("cpa", "Consumer Protection Act 2019", "2020-07-20", r"consumer protection"),
    16: ("fssa", "Food Safety and Standards Act 2006", "2006-08-23", r"food safety"),
    17: ("it", "IT Act 2000", "2000-10-17", r"\bit act\b|information technology"),
    18: ("dpdp", "DPDP Act 2023", "2025-11-13", r"\bdpdp\b|data protection"),
    19: ("dv", "Domestic Violence Act 2005", "2006-10-26", r"domestic violence"),
    20: ("posh", "POSH Act 2013", "2013-12-09", r"\bposh\b|sexual harassment"),
    21: ("pocso", "POCSO Act 2012", "2012-11-14", r"\bpocso\b"),
    22: ("hma", "Hindu Marriage Act 1955", "1955-05-18", r"hindu marriage"),
    23: ("sma", "Special Marriage Act 1954", "1955-01-01", r"special marriage"),
    24: ("hsa", "Hindu Succession Act 1956", "1956-06-17", r"hindu succession"),
    25: ("senior", "Senior Citizens Act 2007", "2007-12-29", r"senior citizen"),
    26: ("wages", "Code on Wages 2019", "2025-11-21", r"code on wages|wage code"),
    27: ("rte", "RTE Act 2009", "2010-04-01", r"\brte\b|right of children|right to education"),
    28: ("rpwd", "Rights of Persons with Disabilities Act 2016", "2017-04-19", r"\brpwd\b|disabilit"),
    29: ("contract", "Indian Contract Act 1872", "1872-09-01", r"contract act"),
}

FOOTNOTE = re.compile(r"(?m)^[ \t]*\d{1,3}\.[ \t]*(?:Subs\.|Ins\.|Added |Rep\.|Omitted |The [Ww]ords? |The proviso |"
                      r"The brackets |Certain words|Cl\. |\d{1,2}(?:st|nd|rd|th) )(?![^\n]*[—–―])")
ENACTING = re.compile(r"(?i)\bb\s?e\s+it\s+(?:hereby\s+)?enacted|it\s+is\s+hereby\s+enacted|WE,\s+THE\s+PEOPLE")
HEADING = re.compile(r"(?m)^[ \t]*(?:\d{1,3}\[)?[ \t]*(\d{1,3})([A-Z]{0,3})[ \t]*\.[ \t]*"
                     r"((?:(?!\n[ \t]*\d+[A-Z]*\.)[^—–―]){2,300}?)(?:\.\s*[—–―-]+|\s*[—–―])")
SCHEDULE = re.compile(r"(?m)^[ \t]*(?:\d*\[)?(?:THE[ \t]+)?(?:[A-Z]+[ \t]+)?SCHEDULE\b[^a-z\n]{0,12}$")


def read(path: Path) -> str:
    """Enacting words onward, without page numbers, footnotes or the IndiaCode stamp."""
    from pypdf import PdfReader
    pages = []
    for p in PdfReader(path).pages:
        t = re.sub(r"(?m)^\s*IndiaCode\s*$", "", re.sub(r"\A\s*\d+[ \t]*\n", "", p.extract_text() or ""))
        note = FOOTNOTE.search(t)  # footnotes run to the foot of the page
        pages.append(t[:note.start()] if note else t)
    text = "\n".join(pages).split("STATEMENT OF OBJECTS")[0]
    start = ENACTING.search(text)
    if not start:
        titles = list(re.finditer(r"(?m)^[ \t]*1\.[ \t]*Short title", text))
        if not titles:
            raise ValueError(f"{path.name}: start of the Act not found")
        start = titles[-1]  # the first one is the table of contents
    return text[start.start():]


def _increasing(found: list) -> list:
    """Longest run of rising section numbers, so lists and stray numbers inside a section do not split it."""
    tails, ends, back = [], [], []
    for i, m in enumerate(found):
        key = (int(m[1]), m[2])
        j = bisect_left(tails, key)
        back.append(ends[j - 1] if j else None)
        tails[j:j + 1], ends[j:j + 1] = [key], [i]
    out, i = [], ends[-1] if ends else None
    while i is not None:
        out.append(found[i])
        i = back[i]
    return out[::-1]


def parts(text: str) -> list[tuple[str, str, str]]:
    """(key suffix, label, body) covering the whole text."""
    cut = next((m.start() for m in SCHEDULE.finditer(text) if m.start() > len(text) // 10), len(text))
    main, rest = text[:cut], text[cut:]
    heads = _increasing(list(HEADING.finditer(main)))
    out = [("pre", "preamble", main[:heads[0].start()] if heads else main)]
    for m, end in zip(heads, [h.start() for h in heads[1:]] + [len(main)]):
        n = m[1] + m[2]
        out.append((n, f"s.{n}: {' '.join(m[3].split())}", main[m.start():end]))
    for i, block in enumerate(re.split(r"(?m)^(?=[ \t]*(?:\d*\[)?ORDER [IVXL]+[A-Z]?\b)", rest)):
        order = re.match(r"[ \t]*(?:\d*\[)?(ORDER [IVXL]+[A-Z]?)", block)
        out.append((f"sch{i}", f"Schedule, {order[1]}" if order else "Schedule", block))
    return [(k, label, body.strip()) for k, label, body in out if body.strip()]


def load(path: Path, number: int) -> int:
    slug, title, in_force, _ = ACTS[number]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    c = conn()
    if c.execute("SELECT 1 FROM law WHERE source LIKE ?", (f"%:{digest}",)).fetchone():
        return 0
    found = parts(read(path))  # parse everything before the first insert
    if slug == "const":
        found = [(k, label.replace("s.", "art.", 1) if label.startswith("s.") else label, b) for k, label, b in found]
    added = 0
    for key, label, body in found:
        for i, text in enumerate(ingest_bns.chunks(body)):
            law.add_version(f"{slug}-{key}#{i}", f"{title} {label}", text, in_force, f"{path.name}:{digest}", c=c)
            added += 1
    print(f"{title}: {sum(k[0].isdigit() for k, *_ in found)} sections, {added} rows", flush=True)
    return added


if __name__ == "__main__":
    law.seed()
    total = 0
    for path in sorted(Path(sys.argv[1]).glob("*.pdf")):
        m = re.match(r"India Law (\d+) ", path.name)
        number = int(m[1]) if m else None
        if number in ACTS:
            total += load(path, number)
        elif number in (1, 2):
            total += ingest_bns.load(path)
        else:
            print(f"SKIPPED (not listed in app/ingest_acts.py): {path.name}", flush=True)
    print(total, "rows added")
    print(vectors.sync_law(), "new rows embedded")
