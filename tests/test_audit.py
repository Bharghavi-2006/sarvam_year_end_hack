import os
os.environ["DB_PATH"] = "data/test.db"
from app import audit

HITS = [{"id": "law:1", "title": "s.15", "text": "Payment period shall not exceed forty-five days."}]


def test_judge_guards(monkeypatch):
    reply = {}
    monkeypatch.setattr(audit.sv, "chat_json", lambda *a, **k: reply)
    reply.update(verdict="conflicts", id="law:9", explanation="x")
    assert audit.judge("pay in 90 days", HITS)["verdict"] == "needs_review"  # invented source
    reply.update(id="law:1")
    got = audit.judge("pay in 90 days", HITS)
    assert got["verdict"] == "conflicts" and got["law"]["quote"] in HITS[0]["text"]
    reply.update(verdict="legal")
    assert audit.judge("pay in 90 days", HITS)["verdict"] == "needs_review"
    assert audit.judge("anything", [])["verdict"] == "not_covered"


def test_quote_is_the_operative_sentence():
    from app import law
    why = "The clause sets a 60-day payment period, but the MSMED Act 2006 s.15 caps the agreed period at 45 days, making this clause non-compliant."
    assert "exceed forty-five days" in audit.cut_quote(law.SEED[0][2], why)
