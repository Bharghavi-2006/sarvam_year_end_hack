"""Gazette of India -> docs/ + metadata.jsonl + Chroma collection "gazette".

    python -m app.gazette --from 2026-10-01 --to 2026-12-31                 # default keywords
    python -m app.gazette --from 2026-12-01 --to 2026-12-31 --ministry "Ministry of Micro, Small and Medium Enterprises"
"""
import argparse, base64, hashlib, json, re, time
from datetime import date, datetime, timezone
from pathlib import Path
from playwright.sync_api import Error as PlaywrightError, sync_playwright
from . import vectors

BASE = "https://egazette.gov.in"
DOCS = Path("docs")
META = DOCS / "metadata.jsonl"
DELAY = 3  # seconds before every request to the site
KEYWORDS = ["Micro, Small and Medium", "MSME", "micro and small enterprise", "Udyam", "Udyog Aadhaar",
            "delayed payment", "Khadi", "village industries", "public procurement", "industrial plot"]
CATEGORY = {"extraordinary": "extra ordinary", "weekly": "weekly"}
# in-page fetch: the server omits its intermediate certificate, the browser copes and TLS stays verified
FETCH = """async u => { const r = await fetch(u); const b = new Uint8Array(await r.arrayBuffer()); let s = '';
  for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768));
  return [r.status, btoa(s)] }"""
ROWS = """() => [...document.querySelectorAll('[id^=gvGazetteList_lbl_UGID_]')].map(e => {
  const n = e.id.split('_').pop(), t = k => (document.getElementById(`gvGazetteList_lbl_${k}_${n}`)?.innerText || '').trim();
  return {id: e.innerText.trim(), ministry: t('Ministry'), department: t('Department'), office: t('Office'),
    category: t('Category'), part_section: t('PartSection'), subject: t('Subject'), keywords_meta: t('metadata'),
    issue_date: t('IssueDate'), publish_date: t('PublishDate'),
    button: e.closest('tr').querySelector('input[type=image]')?.id} })"""


class Blocked(SystemExit):
    pass


def pdf_url(gid: str) -> str | None:
    m = re.search(r"-\d{4}(\d{4})-(\d+)$", gid)
    return f"{BASE}/WriteReadData/{m[1]}/{m[2]}.pdf" if m else None


def iso(s: str) -> str | None:
    return datetime.strptime(s, "%d-%b-%Y").date().isoformat() if s else None


def english(text: str) -> str:
    """Drop Devanagari lines (matras come out reordered) and the bare line/page numbers in bill margins."""
    return "\n".join(x for x in text.split("\n") if not re.search(r"[ऀ-ॿ]|^\s*\d+\s*$", x))


def merge_short(parts: list[str], n=200) -> list[str]:
    """Headings and page furniture are useless alone: glue short pieces onto what follows."""
    out, buf = [], ""
    for p in parts:
        buf = f"{buf}\n{p}".strip()
        if len(buf) >= n:
            out.append(buf)
            buf = ""
    return out + ([buf] if buf else [])


def months(a: date, b: date):
    for i in range(a.year * 12 + a.month - 1, b.year * 12 + b.month):
        yield i // 12, i % 12 + 1


def check_blocked(page, response=None):
    if (response and response.status in (403, 429)) or page.locator("[id*=aptcha i], [src*=aptcha i]").count():
        raise Blocked(f"STOPPED: site blocked the request or shows a CAPTCHA at {page.url}")


def submit(page, selector):
    time.sleep(DELAY)
    with page.expect_navigation(timeout=120000) as nav:
        page.click(selector)
    check_blocked(page, nav.value)


def open_search(page, button):
    time.sleep(DELAY)
    check_blocked(page, page.goto(f"{BASE}/default.aspx", timeout=90000))  # session URLs: always start at home
    submit(page, "#sgzt")
    submit(page, button)


def choose(page, selector, label):
    time.sleep(1)
    page.select_option(selector, label=label)
    page.wait_for_load_state("networkidle")


def search_keyword(page, keyword, a: date, b: date):
    open_search(page, "#btneSearch")
    page.fill("#txtGazetteText", keyword)
    for sel, d in (("#txtDateFrom", a), ("#txtDateTo", min(b, date.today()))):  # read-only boxes; site rejects future dates
        page.eval_on_selector(sel, "(e, v) => e.value = v", d.strftime("%d-%b-%Y"))
    submit(page, "#Img_SubmitText")


def search_ministry(page, ministry, year, month):
    open_search(page, "#btnMinistry")
    choose(page, "#ddlMinistry", ministry)
    page.check("#rdb_Option_0")  # month / year wise
    page.wait_for_load_state("networkidle")
    choose(page, "#ddlmonth", date(year, month, 1).strftime("%B"))
    choose(page, "#ddlyear", str(year))
    submit(page, "#ImgSubmitDetails")


def pages(page, label):
    """Yield the rows of each result page, then compare the count with the site's total."""
    total = re.search(r"Total (?:records|No\. of Gazettes)\s*:\s*(\d+)", page.inner_text("body"))
    total, seen, n = int(total[1]) if total else 0, 0, 1
    while True:
        rows = page.evaluate(ROWS)
        seen += len(rows)
        print(f"[{label}] page {n}: {len(rows)} rows, site total {total}")
        yield rows
        n += 1
        nxt = f"a[href*=\"'Page${n}'\"]"
        if not page.locator(nxt).count():
            break
        submit(page, nxt)
    if seen != total:
        print(f"WARNING [{label}]: read {seen} rows but site says {total}")


def download(page, row) -> tuple[bytes, str]:
    """Direct URL first; else press the row's button and take the URL it puts in the viewer frame."""
    url = pdf_url(row["id"])
    for attempt in range(3):
        try:
            if url:
                time.sleep(DELAY * 2 ** attempt)
                status, body = page.evaluate(FETCH, url)
                if status in (403, 429):
                    raise Blocked(f"STOPPED: HTTP {status} for {url}")
                data = base64.b64decode(body)
                if data.startswith(b"%PDF"):
                    return data, url
                print(f"{row['id']}: HTTP {status}, not a PDF at {url}")
            if row["button"]:
                time.sleep(DELAY)
                page.click("#" + row["button"])
                page.wait_for_selector("#framePDFDisplay", state="attached", timeout=60000)
                url = page.eval_on_selector("#framePDFDisplay", "e => e.src")
        except PlaywrightError as e:
            print(f"{row['id']}: attempt {attempt + 1} failed: {e.message.splitlines()[0]}")
    raise RuntimeError("no PDF after 3 attempts")


def index(rec: dict, path: Path, use_ocr: bool) -> int:
    from pypdf import PdfReader
    col = vectors.collection("gazette")
    if col.get(where={"id": rec["id"]}, limit=1)["ids"]:
        return 0
    text = english("\n".join(p.extract_text() for p in PdfReader(path).pages))
    if len(text.strip()) < 200:
        if not use_ocr:
            print(f"{rec['id']}: no text layer, rerun with --ocr (paid Sarvam call)")
            return 0
        from . import sarvam
        text = english(sarvam.ocr(str(path), "en-IN"))
    parts = merge_short(vectors.clauses(text))
    if not parts:
        return 0
    refs = sorted(set(re.findall(r"(?:S\.O\.|G\.S\.R\.)\s*\d+\s*\(E\)", text)))  # own number + amended ones
    meta = {k: v for k, v in rec.items() if v} | {"references": "; ".join(refs)}
    col.add(ids=[f"{rec['id']}:{n}" for n in range(len(parts))], documents=parts,
            embeddings=vectors.embed([f"{rec['subject']}\n{p}" for p in parts]),
            metadatas=[meta | {"chunk": n} for n in range(len(parts))])
    return len(parts)


def save(page, row, known: dict, query: str, use_ocr: bool):
    row = dict(row)
    gid = re.sub(r"[^\w-]", "_", row["id"])  # comes from the site and becomes a file name
    old = known.get(row["id"])
    if old and Path(old["path"]).exists() and hashlib.sha256(Path(old["path"]).read_bytes()).hexdigest() == old["sha256"]:
        rec = old
    else:
        data, url = download(page, row)
        row.pop("button")
        issued, published = iso(row.pop("issue_date")), iso(row.pop("publish_date"))
        path = DOCS / "gazette" / published[:4] / f"{gid}.pdf"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        rec = row | {"source": "egazette", "issue_date": issued, "publish_date": published, "url": url,
                     "path": path.as_posix(), "sha256": hashlib.sha256(data).hexdigest(), "matched": query,
                     "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
        with META.open("a", encoding="utf8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        known[rec["id"]] = rec
    n = index(rec, Path(rec["path"]), use_ocr)
    print(f"  {rec['id']}: {'indexed %d chunks' % n if n else 'already stored'} | {rec['subject'][:80]}")


def main():
    day = date.fromisoformat
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="a", required=True, type=day)
    ap.add_argument("--to", dest="b", required=True, type=day)
    ap.add_argument("--keyword", action="append", help="repeatable; default list if neither this nor --ministry")
    ap.add_argument("--ministry", action="append", default=[], help="repeatable; exact label on the site")
    ap.add_argument("--category", choices=["extraordinary", "weekly", "all"], default="all")
    ap.add_argument("--limit", type=int, help="stop after this many notices (for testing)")
    ap.add_argument("--ocr", action="store_true", help="OCR scanned PDFs with Sarvam (paid)")
    a = ap.parse_args()

    queries = [(k, search_keyword, (k, a.a, a.b)) for k in a.keyword or ([] if a.ministry else KEYWORDS)]
    queries += [(f"{m} {y}-{mo:02}", search_ministry, (m, y, mo)) for m in a.ministry for y, mo in months(a.a, a.b)]

    DOCS.mkdir(exist_ok=True)
    known = {r["id"]: r for r in map(json.loads, META.read_text("utf8").splitlines())} if META.exists() else {}
    done, failed, alerts = set(), [], []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.on("dialog", lambda d: (print("site alert:", d.message), alerts.append(d.message), d.accept()))
        for label, search, args in queries:
            if a.limit and len(done) >= a.limit:
                break
            for attempt in range(3):
                try:
                    alerts.clear()
                    search(page, *args)
                    refused = [m for m in alerts if not re.search("No Gazette Found|Text NOT found", m)]  # these mean zero results
                    if refused:  # otherwise a rejected form looks like zero results
                        failed.append(f"search: {label}: {refused[0]}")
                        break
                    for rows in pages(page, label):
                        for row in rows:
                            if a.limit and len(done) >= a.limit:
                                break
                            if row["id"] in done or CATEGORY.get(a.category, "") not in row["category"].lower() \
                                    or not a.a <= day(iso(row["publish_date"])) <= a.b:
                                continue
                            try:
                                save(page, row, known, label, a.ocr)
                                done.add(row["id"])
                            except Exception as e:  # one bad notice must not end the run
                                failed.append(row["id"])
                                print(f"FAILED {row['id']}: {e}")
                        if a.limit and len(done) >= a.limit:
                            break
                    break
                except PlaywrightError as e:
                    print(f"[{label}] attempt {attempt + 1} failed: {e.message.splitlines()[0]}")
                    time.sleep(10 * 2 ** attempt)
            else:
                failed.append(f"search: {label}")
        browser.close()
    print(f"{len(done)} notices stored, failed: {failed or 'none'}")


if __name__ == "__main__":
    main()
