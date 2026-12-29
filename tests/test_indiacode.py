import os
os.environ["DB_PATH"] = "data/test.db"
from app import audit, indiacode


def test_only_named_blocks_are_dropped(monkeypatch):
    monkeypatch.setattr(audit.sv, "chat_json", lambda *a, **k: {"skip": [1, 9]})
    assert audit.legal_clauses(["Dear Candidate,", "Pay is monthly."]) == ["Pay is monthly."]
    monkeypatch.setattr(audit.sv, "chat_json", lambda *a, **k: {})  # unreadable reply keeps everything
    assert audit.legal_clauses(["a", "b"]) == ["a", "b"]


def test_in_force_date():
    item = lambda **m: {"metadata": {f"dc.date.{k}": [{"value": v}] for k, v in m.items()}}
    assert indiacode.in_force(item(enforcement_date="10-09-2018", enact_date="2017-04-20")) == "2018-09-10"
    assert indiacode.in_force(item(enforcement_date="22nd June, 2017 (some)", enact_date="2017-04-12")) == "2017-04-12"


def test_site_failure_never_stops_the_check(monkeypatch):
    monkeypatch.setattr(indiacode.sv, "chat_json", lambda *a, **k: {"queries": ["x"]})
    monkeypatch.setattr(indiacode, "search", lambda q: 1 / 0)
    assert indiacode.fetch("clause") is None
