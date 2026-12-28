from datetime import date
from app.gazette import english, iso, merge_short, months, pdf_url


def test_helpers():
    assert pdf_url("CG-DL-E-12032026-270899") == "https://egazette.gov.in/WriteReadData/2026/270899.pdf"
    assert pdf_url("old-record") is None
    assert iso("21-Dec-2026") == "2026-12-21" and iso("") is None
    assert english("अधिसूचना\n 35 \nNOTIFICATION") == "NOTIFICATION"
    assert list(months(date(2026, 11, 5), date(2027, 1, 1))) == [(2026, 11), (2026, 12), (2027, 1)]
    assert merge_short(["35", "x" * 200, "end"]) == ["35\n" + "x" * 200, "end"]
