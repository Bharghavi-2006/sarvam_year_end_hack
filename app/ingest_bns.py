"""Load the Bharatiya Nyaya Sanhita or Bharatiya Nagarik Suraksha Sanhita from its India Code PDF,
one law row per section: python -m app.ingest_bns path/to/a2023-45.pdf"""
import hashlib, re, sys
from pathlib import Path
from . import law, vectors
from .db import conn

IN_FORCE = "2024-07-01"  # S.O. 850(E) and 848(E); BNS section 106(2) was left out
TOTAL = 358  # BNS
TOTALS = {"BNS": TOTAL, "BNSS": 531}


def read(path: Path) -> str:
    """Body text only: no table of contents, page furniture, footnote, Schedules or Statement of Objects."""
    from pypdf import PdfReader
    text = "\n".join(re.sub(r"\A\s*\d+[ \t]*\n", "", p.extract_text()) for p in PdfReader(path).pages)
    text = text[text.index("BE it enacted"):].split("STATEMENT OF OBJECTS")[0]
    # shortcut: BNSS Schedules (offence classification table, forms) extract badly and are left out
    text = text.split("THE FIRST SCHEDULE \n")[0]
    text = re.sub(r"(?m)^\s*1\. 1st (day of )?July, 2024,.*\n.*$", "", text)
    return re.sub(r"(?m)^\s*IndiaCode\s*$", "", text)


def sections(text: str, total=TOTAL) -> list[tuple[int, str, str]]:
    """(number, heading, text). Numbers are searched in order, so numbered lists inside a section do not split it."""
    starts, pos = [], 0
    for n in range(1, total + 1):
        m = re.compile(rf"^[ \t]*{n}\.[—–]?\s*((?:(?!\n[ \t]*\d+\.)[^—–]){{1,300}}?)\.?\s*[—–]", re.M).search(text, pos)  # PDF typos in s.217 and s.255
        if not m:
            raise ValueError(f"section {n} not found")
        starts.append((n, " ".join(m[1].split()), m.start()))
        pos = m.end()
    out = []
    for (n, head, a), (*_, b) in zip(starts, starts[1:] + [(0, "", len(text))]):
        body = re.split(r"\n\s*CHAPTER [IVXL]+", text[a:b])[0]
        body = re.sub(r"(\n\s*Of [^\n.;:]*)+\s*\Z", "", body)  # sub-heading of the next group
        body = re.sub(r"\n\s*[A-E]\.[ ]?[—–][^\n]*(\n[^\n(.;:]*)?\s*\Z", "", body)  # BNSS "B.—Warrant of arrest"
        out.append((n, head, re.sub(r"[ \t]+\n", "\n", body).strip()))
    return out


def chunks(body: str) -> list[str]:
    """Whole section where it fits; else its sub-sections packed up to the embedder limit."""
    out = []
    for part in vectors.clauses(body):
        if out and len(out[-1]) + len(part) < vectors.MAX_CHARS:
            out[-1] += "\n" + part
        else:
            out.append(part)
    return out


def load(path: Path) -> int:
    source = f"{path.name}:{hashlib.sha256(path.read_bytes()).hexdigest()[:12]}"
    c = conn()
    if c.execute("SELECT 1 FROM law WHERE source LIKE ?", (f"%:{source.rsplit(':', 1)[1]}",)).fetchone():  # same file, any name
        return 0
    text = read(path)
    act = "BNSS" if "Nagarik Suraksha Sanhita" in " ".join(text[:1000].split()) else "BNS"
    found = sections(text, TOTALS[act])  # parse everything before the first insert
    added = 0
    for n, head, body in found:
        note = " (sub-section (2) is not yet in force)" if act == "BNS" and n == 106 else ""
        for i, text in enumerate(chunks(body)):
            law.add_version(f"{act.lower()}-{n}#{i}", f"{act} 2023 s.{n}: {head}{note}", text, IN_FORCE, source, c=c)
            added += 1
    return added


if __name__ == "__main__":
    law.seed()
    print(load(Path(sys.argv[1])), "rows added")
    print(vectors.sync_law(), "new rows embedded")
