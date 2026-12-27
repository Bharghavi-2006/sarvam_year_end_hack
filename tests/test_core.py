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
