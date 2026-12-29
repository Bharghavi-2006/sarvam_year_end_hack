import os
os.environ["DB_PATH"] = "data/test.db"
from app import audit, indiacode


def test_only_named_blocks_are_dropped(monkeypatch):
    monkeypatch.setattr(audit.sv, "chat_json", lambda *a, **k: {"skip": [1, 9]})
    assert audit.legal_clauses(["Dear Candidate,", "Pay is monthly."]) == ["Pay is monthly."]
    monkeypatch.setattr(audit.sv, "chat_json", lambda *a, **k: {})  # unreadable reply keeps everything
    assert audit.legal_clauses(["a", "b"]) == ["a", "b"]


def test_model_cannot_drop_a_real_clause(monkeypatch):
    monkeypatch.setattr(audit.sv, "chat_json", lambda *a, **k: {"skip": [1, 2, 3]})
    blocks = ["19. Unions\nNo joining.", "You shall not join a union.", "Date: 3 May 2026"]
    assert audit.legal_clauses(blocks) == blocks[:2]


def test_letter_furniture_is_dropped_without_the_model(monkeypatch):
    monkeypatch.setattr(audit.sv, "chat_json", lambda *a, **k: {"skip": []})
    noise = ["ACME PRIVATE LIMITED\nPune", "Date: 28 December 2026", "For Acme Private Limited", "Sample only. Page 2"]
    assert audit.legal_clauses(noise + ["Salary is paid monthly."]) == ["Salary is paid monthly."]


def test_summary_counts_the_reviewers_verdict(monkeypatch):
    findings = [{"verdict": "conflicts", "final_verdict": "consistent", "decision": "override"},
                {"verdict": "penalty", "final_verdict": None, "decision": None}]
    monkeypatch.setattr(audit, "state", lambda i: {"status": "done", "total": 2, "findings": findings})
    got = audit.summary(1)
    assert (got["counts"]["conflicts"], got["counts"]["consistent"], got["counts"]["penalty"], got["reviewed"]) == (0, 1, 1, 1)


def test_in_force_date():
    item = lambda **m: {"metadata": {f"dc.date.{k}": [{"value": v}] for k, v in m.items()}}
    assert indiacode.in_force(item(enforcement_date="10-09-2018", enact_date="2017-04-20")) == "2018-09-10"
    assert indiacode.in_force(item(enforcement_date="22nd June, 2017 (some)", enact_date="2017-04-12")) == "2017-04-12"


def test_site_failure_never_stops_the_check(monkeypatch):
    monkeypatch.setattr(indiacode.sv, "chat_json", lambda *a, **k: {"queries": ["x"]})
    monkeypatch.setattr(indiacode, "search", lambda q: 1 / 0)
    assert indiacode.fetch("clause") is None
