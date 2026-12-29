from app import ingest_bns


def test_sections_ignore_inner_lists_and_headings():
    text = ("1. Short title.––(1) This Act.\n1. a list item\n2. another\nCHAPTER II\nOF PUNISHMENTS\n"
            "2. Punishment for\ntheft.—Whoever steals.\nOf other things\n")
    got = ingest_bns.sections(text, total=2)
    assert [(n, h) for n, h, _ in got] == [(1, "Short title"), (2, "Punishment for theft")]
    assert got[0][2].endswith("2. another")
    assert got[1][2].endswith("Whoever steals.")


def test_lettered_sub_heading_is_not_part_of_the_section():
    text = "1. Short title.—(1) This Act.\nB.—Warrant of arrest\n2. Form.—Every warrant.\n"
    assert ingest_bns.sections(text, total=2)[0][2].endswith("This Act.")


def test_generic_acts_keep_all_text_and_skip_inner_numbers():
    from app import ingest_acts
    text = ("Be it enacted as follows:\n1. Short title.-This Act.\n2. Words.—In this Act,—\n1. a.—inner item\n"
            "124. Guarantee.—A contract.\n124A. Added.—More text.\n" + "filler\n" * 40 + "THE SCHEDULE\nORDER I\n1. Who may join.—All persons.\n")
    got = ingest_acts.parts(text)
    assert [k for k, *_ in got] == ["pre", "1", "2", "124", "124A", "sch0", "sch1"]
    assert "inner item" in got[2][2] and got[-1][1] == "Schedule, ORDER I"


def test_audit_accepts_bare_id_and_quotes_from_the_whole_section(monkeypatch):
    from app import audit
    monkeypatch.setattr(audit.sv, "chat_json", lambda *a, **k: {"verdict": "conflicts", "id": "[1]", "explanation": "Deductions are capped at 50 per cent."})
    hits = [{"id": "law:1", "title": "W s.18", "text": "Deductions are listed here."},
            {"id": "law:2", "title": "W s.18", "text": "Total deductions shall not exceed fifty per cent."}]
    got = audit.judge("x", hits)
    assert got["verdict"] == "conflicts" and "fifty per cent" in got["law"]["quote"]
