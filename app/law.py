"""Versioned law store + keyword retrieval. Never overwrites: closes old version, adds new."""
import re
from datetime import date
from .db import conn

# Official text quoted from India Code / egazette (26 Dec 2026). BNS entry is a paraphrase: verify.
SEED = [
    ("msmed-15", "MSMED Act 2006 s.15: liability of buyer to make payment",
     "Liability of buyer to make payment.—Where any supplier supplies any goods or renders any services to any buyer, "
     "the buyer shall make payment therefor on or before the date agreed upon between him and the supplier in writing or, "
     "where there is no agreement in this behalf, before the appointed day: Provided that in no case the period agreed upon "
     "between the supplier and the buyer in writing shall exceed forty-five days from the day of acceptance or the day of "
     "deemed acceptance. (Appointed day: fifteen days from the day of acceptance, section 2(b) of the Act.)", "2006-10-02", None),
    ("itax-37-2-g", "Income-tax Act 2025 s.37(2)(g): delayed MSE payments",
     "amount payable by the assessee to a micro or small enterprise beyond the time limit specified in section 15 of the "
     "Micro, Small and Medium Enterprises Development Act, 2006 (27 of 2006).", "2026-04-01", None),
    ("ipc-bns-358", "BNS s.358: repeal of IPC and savings (paraphrase)",
     "The Indian Penal Code is repealed by the Bharatiya Nyaya Sanhita, but offences committed before "
     "1 July 2024 continue to be governed by the Indian Penal Code.", "2024-07-01", None),
]

# Demo notice for the alert replay: S.O. 5575(E), 12 Oct 2026 (egazette.gov.in/WriteReadData/2026/277080.pdf)
DEMO_NOTICE = (
    "S.O. 5575(E), 12 October 2026. In exercise of the powers conferred by sub-section (2) of section 1 of the Micro, "
    "Small and Medium Enterprises Development (Amendment) Act, 2026 (16 of 2026), the Central Government hereby appoints, "
    "(a) the 15th October, 2026 as the date on which the provisions of sections 2 to 7 (both inclusive), section 11 and "
    "sections 13 to 17 (both inclusive) of the said Act shall come into force; (b) the 15th December, 2026 as the date on "
    "which the provisions of section 12 of the said Act shall come into force.")


# question filler: OR-ed into BM25 it matches sections on "what" and "do". Words with legal weight (may, shall, not) stay.
STOP = set("a an and am are as at be been being but by can could did do does for from had has have he her his how i if in "
           "into is it its me my of on or our she should so than that the their them then there these they this those to "
           "up us was we were what when where which who whom why will with would you your please tell".split())


def tokens(q: str) -> str:
    t = [w for w in re.split(r"[\s\"'(),.:;?!\-/]+", q) if len(w) > 1 and w.lower() not in STOP]
    return " OR ".join(f'"{w}"' for w in t) or '""'


def add_version(key, title, text, valid_from, source="manual", status="approved", c=None):
    c = c or conn()
    c.execute("UPDATE law SET valid_to=? WHERE key=? AND valid_to IS NULL AND status='approved'", (valid_from, key))
    i = c.execute("INSERT INTO law(key,title,text,valid_from,source,status) VALUES(?,?,?,?,?,?)",
                  (key, title, text, valid_from, source, status)).lastrowid
    c.execute("INSERT INTO law_fts(body,law_id) VALUES(?,?)", (title + " " + text, i))
    c.commit()
    return i


def seed():
    c = conn()
    if not c.execute("SELECT 1 FROM law LIMIT 1").fetchone():
        for k, t, x, vf, _ in SEED:
            add_version(k, t, x, vf, source="seed-paraphrase", c=c)


def search(query: str, user: str, as_of: str | None = None, k=5, doc_id: int | None = None) -> list[dict]:
    """Hits tagged src=law|doc. Law filtered by validity date, docs by user.
    doc_id: None = keyword search over all the user's documents, 0 = law only, N = all clauses of document N."""
    c, as_of, q = conn(), as_of or date.today().isoformat(), tokens(query)
    out = []
    for r in c.execute("""SELECT l.id,l.title,l.text FROM law_fts f JOIN law l ON l.id=f.law_id
        WHERE law_fts MATCH ? AND l.status='approved' AND l.valid_from<=? AND (l.valid_to IS NULL OR l.valid_to>?)
        ORDER BY bm25(law_fts) LIMIT ?""", (q, as_of, as_of, k)):
        out.append({"id": f"law:{r['id']}", "title": r["title"], "text": r["text"]})
    if doc_id is None:
        rows = c.execute("""SELECT rowid,doc_id,body FROM chunks WHERE chunks MATCH ? AND user=?
            ORDER BY bm25(chunks) LIMIT ?""", (q, user, k))
    else:  # shortcut: whole document as context, capped at 40 clauses; retrieve within it for long contracts
        rows = c.execute("SELECT rowid,doc_id,body FROM chunks WHERE user=? AND doc_id=? LIMIT 40", (user, doc_id))
    for r in rows:
        out.append({"id": f"doc:{r['doc_id']}:{r['rowid']}", "title": "your document", "text": r["body"]})
    return out  # shortcut: BM25 only; add BGE-M3 dense + reranker when model downloads are feasible
