from datetime import date
import os
os.environ["DB_PATH"] = "data/test.db"
from app.mask import mask, verhoeff_ok
from app.rules import check_payment
from app import law
from app.db import conn


def test_aadhaar_pan_masked():
    assert verhoeff_ok("234123412346")
    assert "XXXX-XXXX-2346" in mask("id 2341 2341 2346 ok")
    assert "2341 2341 2347" in mask("id 2341 2341 2347")  # bad checksum kept
    assert "[PAN]" in mask("PAN ABCDE1234F")


def test_payment_rule():
    d = date(2026, 1, 1)
    assert check_payment(d, 60, "small", False, today=date(2026, 3, 1))["days_allowed"] == 45
    assert check_payment(d, None, "micro", False, today=date(2026, 1, 20))["verdict"] == "possible issue"
    assert check_payment(d, 30, "micro", False, paid_date=date(2026, 1, 20))["verdict"] == "looks consistent"
    assert check_payment(d, 30, "medium", False)["verdict"] == "not applicable"
    assert check_payment(d, 30, "micro", None)["verdict"] == "not enough information"
    assert check_payment(d, 30, "micro", True)["verdict"] == "not applicable"


def test_law_versioning_and_search():
    if os.path.exists("data/test.db"):
        os.remove("data/test.db")
    law.seed()
    assert any("fifteen" in h["text"] for h in law.search("payment within 15 days micro supplier", "u"))
    law.add_version("msmed-15", "new", "payment limit changed to thirty days", "2027-01-01")
    old = law.search("payment micro supplier", "u", as_of="2026-12-01")
    new = law.search("payment limit thirty days", "u", as_of="2027-06-01")
    assert any("forty-five" in h["text"] for h in old)
    assert not any("forty-five" in h["text"] for h in law.search("forty-five days", "u", as_of="2027-06-01"))
    assert any("thirty" in h["text"] for h in new)


def test_search_scoped_to_one_document():
    from app.db import conn
    c = conn()
    c.execute("DELETE FROM chunks WHERE user='scope'")
    for body, doc in (("first clause", 901), ("second clause", 901), ("other paper", 902)):
        c.execute("INSERT INTO chunks(body,user,doc_id) VALUES(?,?,?)", (body, "scope", doc))
    c.commit()
    docs = lambda i: [h for h in law.search("unrelated", "scope", doc_id=i) if h["id"].startswith("doc:")]
    assert [h["text"] for h in docs(901)] == ["first clause", "second clause"]
    assert len({h["id"] for h in docs(901)}) == 2 and docs(0) == []


def test_stt_drops_silence_and_noise(monkeypatch):
    import io, wave
    from types import SimpleNamespace as NS
    from app import sarvam as sv

    def wav(sample):
        out = io.BytesIO()
        with wave.open(out, "wb") as w:
            w.setparams((1, 2, 16000, 0, "NONE", ""))
            w.writeframes(sample * 1600)
        return out.getvalue()

    def heard(audio, text, prob, hint="unknown"):
        r = NS(transcript=text, language_code="ta-IN", language_probability=prob)
        monkeypatch.setattr(sv, "client", lambda: NS(speech_to_text=NS(transcribe=lambda **kw: r)))
        return sv.stt(audio, hint)["text"]

    loud, muted = wav(b"\x00\x20"), wav(b"\x00\x00")
    assert heard(muted, "ஆமாம்.", None, "ta-IN") == ""
    assert heard(loud, "ஆமாம்.", 0.13) == ""
    assert heard(loud, " When is payment due? ", 1.0) == "When is payment due?"


def test_every_language_is_spoken_or_says_why(monkeypatch):
    from app import sarvam as sv
    said = []
    monkeypatch.setattr(sv, "tts", lambda text, lang: said.append(lang) or b"x")
    monkeypatch.setattr(sv, "translate", lambda *a: "hindi")
    assert len(sv.LANGS) == 23
    for lang in sv.LANGS:
        audio, note = sv.speak("t", lang, "en")
        assert audio and bool(note) == (lang not in sv.BULBUL)


def test_small_talk_skips_law_and_topics_are_told_apart(monkeypatch):
    from app import pipelines as p
    reply = {}
    monkeypatch.setattr(p.sv, "chat", lambda *a, **k: reply["v"])
    for reply["v"], want in (("LAW", "law"), ("**LAW**", "law"), ("", "law"),
                             ("MSME.", "msme"), ("ABOUT", "about")):
        assert p._route("x") == (want, None)
    reply["v"] = "Hello! Lawfully here to help."
    assert p._route("hi") == ("chat", reply["v"])


def test_about_questions_use_product_facts_without_law_search(monkeypatch):
    from app import pipelines as p
    prompts = []
    monkeypatch.setattr(p.sv, "translate", lambda text, *_: text)
    monkeypatch.setattr(p, "_route", lambda _: ("about", None))
    monkeypatch.setattr(p.sv, "chat", lambda system, user, **_: prompts.append((system, user)) or
                        "NyaAI compares document clauses with loaded law and shows source quotes.")
    monkeypatch.setattr(p, "legal_hits", lambda *a, **k: (_ for _ in ()).throw(AssertionError("law search called")))

    result = p.ask("alice", "How do you work?")

    assert result["answer_en"].startswith("NyaAI compares")
    assert result["quotes"] == [] and result["checked"] is False
    assert prompts[0][0] == p.ABOUT_SYS and "does not mean a clause is lawful" in prompts[0][1]


def test_document_clauses_and_kind():
    from app import pipelines as p, vectors
    text = "Intro line\n\n5. Probation\n\nSix months, which may be\nextended once.\n\n6. Hours\nEleven hours a day."
    assert vectors.doc_clauses(text) == ["Intro line", "5. Probation\nSix months, which may be\nextended once.", "6. Hours\nEleven hours a day."]
    assert p.kind({"doc_type": "employment"}) == "employment" and p.kind({"agreed_days": 60}) == "msme_payment"
    assert p.kind({"buyer": None}) == "other"


def test_keyword_query_drops_filler_words():
    from app import law
    assert law.tokens("so what can I do if a person insults me") == '"person" OR "insults"'
    assert law.tokens("what is it") == '""'


def test_fusion_and_relevance_filter(monkeypatch):
    from app import pipelines as p
    a, b, c = ({"id": i, "title": i, "text": i} for i in ("a", "b", "c"))
    assert [h["id"] for h in p._fuse([[a, b], [b, c]])] == ["b", "a", "c"]  # found by both ranks first
    monkeypatch.setattr(p.sv, "chat_json", lambda *x, **k: {"ids": ["b"]})
    assert p._relevant("q", [a, b]) == [b]
    monkeypatch.setattr(p.sv, "chat_json", lambda *x, **k: {})  # broken grader: keep everything
    assert p._relevant("q", [a, b]) == [a, b]
