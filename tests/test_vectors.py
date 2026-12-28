import os
os.environ["DB_PATH"] = "data/test.db"
from app import vectors, law, db


def test_clauses_split_and_cap():
    got = vectors.clauses("## Terms\n\n1. Pay in 90 days.\n2. No interest.\n\nधारा 3 कोई ब्याज नहीं\n" + "word " * 800)
    assert got[0] == "## Terms\n1. Pay in 90 days."
    assert got[1] == "2. No interest."
    assert got[2].startswith("धारा 3")
    assert len(got) > 3 and all(len(p) <= vectors.MAX_CHARS for p in got)


def test_law_sync_respects_validity(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "PATH", str(tmp_path / "t.db"))
    monkeypatch.setenv("CHROMA_PATH", str(tmp_path / "chroma"))
    monkeypatch.setattr(vectors, "embed", lambda ts: [[1.0, float(len(t) % 7)] for t in ts])
    law.add_version("k", "old", "forty-five days", "2006-01-01")
    assert vectors.sync_law() == 1
    law.add_version("k", "new", "thirty days", "2027-01-01")
    assert vectors.sync_law() == 1
    assert [h["title"] for h in vectors.search_law("days", "2026-06-01")] == ["old"]
    assert [h["title"] for h in vectors.search_law("days", "2027-06-01")] == ["new"]
