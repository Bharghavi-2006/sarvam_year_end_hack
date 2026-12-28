"""ChromaDB store. Everything is embedded in English; SQLite stays the source of truth for law."""
import os, re
from datetime import date
from . import sarvam as sv
from .db import conn

MODEL = "BAAI/bge-large-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
MAX_CHARS = 1800  # under the translate input limit and about the embedder's 512 tokens
_START = re.compile(r"^[\s#*>]*(\d+[.)]\s|\([0-9a-z]{1,4}\)\s|(clause|section|article|धारा)\s*\d+)", re.I)
_model = None


def clauses(text: str, n=MAX_CHARS, by_line=False) -> list[str]:
    """One chunk per numbered clause or blank-line paragraph; over-long ones are cut at a space.
    by_line: OCR of user documents gives one block per line, often with no blank lines or numbers."""
    parts, cur = [], []
    for line in text.split("\n") + [""]:
        if cur and (by_line or not line.strip() or _START.match(line)):
            parts.append("\n".join(cur)); cur = []
        if line.strip():
            cur.append(line.strip())
    out, head = [], ""
    for p in parts:
        if re.fullmatch(r"#+ .{0,80}", p):  # a bare heading belongs to the next clause
            head += p + "\n"
            continue
        p, head = head + p, ""
        while len(p) > n:
            cut = p.rfind(" ", 0, n)
            cut = cut if cut > 0 else n
            out.append(p[:cut]); p = p[cut:].strip()
        out.append(p)
    return out + ([head.strip()] if head else [])


def to_english(parts: list[str], lang: str) -> list[str]:
    return [sv.translate(p, lang, "en-IN") for p in parts]


def embed(texts: list[str]) -> list[list[float]]:
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        _model = SentenceTransformer(os.getenv("EMBED_MODEL", MODEL))
    return _model.encode(texts, normalize_embeddings=True).tolist()


def collection(name: str):
    import chromadb
    from chromadb.config import Settings
    client = chromadb.PersistentClient(path=os.getenv("CHROMA_PATH", "data/chroma"),
                                       settings=Settings(anonymized_telemetry=False))
    return client.get_or_create_collection(name, metadata={"hnsw:space": "cosine"}, embedding_function=None)


def _day(s: str | None) -> int:
    return int(s.replace("-", "")) if s else 99991231


def sync_law() -> int:
    """Mirror approved SQLite law rows into Chroma. Embeds only new rows; refreshes validity dates on all."""
    rows = conn().execute("SELECT * FROM law WHERE status='approved'").fetchall()
    col = collection("law")
    have = set(col.get(include=[])["ids"])
    meta = lambda r: {"title": r["title"], "source": r["source"],
                      "valid_from": _day(r["valid_from"]), "valid_to": _day(r["valid_to"])}
    new = [r for r in rows if str(r["id"]) not in have]
    if new:
        col.add(ids=[str(r["id"]) for r in new], documents=[r["text"] for r in new],
                metadatas=[meta(r) for r in new],
                embeddings=embed([f"{r['title']}\n{r['text']}" for r in new]))
    old = [r for r in rows if str(r["id"]) in have]
    if old:
        col.update(ids=[str(r["id"]) for r in old], metadatas=[meta(r) for r in old])
    return len(new)


def search_law(query: str, as_of: str | None = None, k=5) -> list[dict]:
    d = _day(as_of or date.today().isoformat())
    r = collection("law").query(query_embeddings=embed([QUERY_PREFIX + query]), n_results=k,
                                where={"$and": [{"valid_from": {"$lte": d}}, {"valid_to": {"$gt": d}}]})
    return [{"id": f"law:{i}", "title": m["title"], "text": t, "distance": x}
            for i, t, m, x in zip(r["ids"][0], r["documents"][0], r["metadatas"][0], r["distances"][0])]


def index_doc(doc_id: int, user: str, lang: str, originals: list[str], english: list[str]):
    col = collection("user_clauses")
    col.delete(where={"doc_id": doc_id})
    if english:
        col.add(ids=[f"{doc_id}:{n}" for n in range(len(english))], documents=english, embeddings=embed(english),
                metadatas=[{"doc_id": doc_id, "user": user, "lang": lang, "clause": n, "original": o}
                           for n, o in enumerate(originals)])
