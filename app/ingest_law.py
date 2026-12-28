"""Load government PDFs: python -m app.ingest_law --valid-from 2006-10-02 [--lang en-IN] [folder]"""
import argparse, hashlib
from datetime import date
from pathlib import Path
from . import law, sarvam as sv, vectors
from .db import conn


def ingest_pdf(path: Path, lang: str, valid_from: str) -> int:
    source = f"{path.name}:{hashlib.sha256(path.read_bytes()).hexdigest()[:12]}"
    c = conn()
    if c.execute("SELECT 1 FROM law WHERE source=?", (source,)).fetchone():
        return 0
    # translate everything before the first insert, so a failed call leaves no half-loaded file
    parts = vectors.to_english(vectors.clauses(sv.ocr(str(path), lang)), lang)
    # shortcut: parts are keyed by position, so a revised PDF does not cleanly close the old one; key by section number later
    for n, text in enumerate(parts):
        law.add_version(f"{path.stem}#{n}", f"{path.stem} part {n + 1}", text, valid_from, source, c=c)
    return len(parts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", nargs="?", default="data/notices")
    ap.add_argument("--lang", default="en-IN", help="language of the PDFs")
    ap.add_argument("--valid-from", required=True, type=lambda s: date.fromisoformat(s).isoformat(),
                    help="date these provisions took effect, YYYY-MM-DD")
    a = ap.parse_args()
    law.seed()
    for pdf in sorted(Path(a.folder).glob("*.pdf")):
        print(pdf.name, ingest_pdf(pdf, a.lang, a.valid_from), "parts added")
    print(vectors.sync_law(), "new rows embedded")
