# NyaAI

NyaAI helps accountants and chartered accountants review agreements, invoices, and other business documents for Indian MSME clients. It checks clauses against the government law text loaded into the project, shows cited evidence, and lets the reviewer record a ruling and prepare a client report.

NyaAI provides legal information, not legal advice. A professional must review the findings. A clause marked **Not covered** means the loaded law did not cover it; it does not mean the clause is lawful.

## What it does

- Accepts PDFs for OCR and document review in supported Indian languages.
- Extracts document fields and clauses, translates clauses for comparison, then runs a clause-by-clause check against the indexed law corpus.
- Shows the clause in its original language, its English translation, the finding, the cited provision, and the provision's effective date when available. Quotes are selected from stored law text by code.
- Lets a reviewer accept or override findings and add client-facing notes. The review screen can prepare a printable report; unreviewed findings are left out.
- Provides text and voice legal-information Q&A, including questions about the open document. Answers are grounded in retrieved sources and show evidence quotes.
- Provides manual government-notice triage. An administrator can submit notice text, inspect the generated draft, and approve it as a new law version. Approval can create alerts for uploaded documents.
- Includes an MSME payment-deadline check based on dates and supplier details extracted from the document.

The main web review app is served at `/review/`. Upload, general Q&A, and alerts also have a Streamlit interface in `app/ui.py`.

## Current product limits

- The web upload endpoint currently saves extracted values and starts review without an edit-and-confirm screen. The payment check therefore uses automatically read values; check them against the document before relying on the result. This differs from the intended human-confirmation flow in `PRODUCT.md` and should be fixed before client use.
- Checks and Q&A can only use law text that has been loaded. Retrieval and model output can be incomplete; findings need professional review.
- The RBI feed endpoint is available, but there is no general notice scraper or automatic approval. Notice review and approval are manual.
- User accounts and document ownership exist, but law data is shared across accounts. Uploaded originals are stored locally without encryption. Document page images, audio, and text excerpts are sent to Sarvam services; configure the provider's retention and model-training settings before sending sensitive client material.
- Seed text in `app/law.py` includes a paraphrase. Replace it with verified official text before relying on that provision. In-force dates in `app/ingest_acts.py` are manually maintained and not verified by the importer.
- The payment rule used for the demo is: micro and small suppliers are paid within the agreed period (up to 45 days), or within 15 days when there is no written agreement. Confirm applicability and current law independently.

See [PRODUCT.md](PRODUCT.md) for users, principles, constraints, and available demo evidence.

## Requirements

- Python 3.10 or newer
- A Sarvam API key with access to the services used by the pipelines
- Windows commands below assume PowerShell and a virtual environment at `.venv`

## Setup and run

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Create a `.env` file in the project root with:

```dotenv
SARVAM_API_KEY=your_key_here
```

To allow a named account to review and approve notices, set `ADMIN_USERS` before starting the backend (comma-separated usernames):

```powershell
$env:ADMIN_USERS = "yourname"
```

Start the backend and UI in separate terminals:

```powershell
.venv\Scripts\python -m uvicorn app.api:app --reload
```

```powershell
.venv\Scripts\streamlit run app/ui.py
```

The FastAPI backend runs on port 8000 by default. Its interactive API docs are at `/docs`; the clause-review web app is at `/review/`. Register an account in the UI. Notice management requires a username listed in `ADMIN_USERS`.

## Law corpus ingestion

The demo app needs law provisions in its local SQLite and ChromaDB stores. Ingestion scripts take source PDFs; verify source text and effective dates before using the resulting corpus.

```powershell
# Seed / ingest the law PDFs placed in data/notices
.venv\Scripts\python -m app.ingest_law --valid-from YYYY-MM-DD

# Import Bharatiya Nyaya Sanhita or Bharatiya Nagarik Suraksha Sanhita PDFs
.venv\Scripts\python -m app.ingest_bns path\to\act.pdf

# Import supported Acts named "India Law NN <Act> <year>.pdf"
.venv\Scripts\python -m app.ingest_acts path\to\folder
```

The BNS importer omits the BNSS schedules. Review importer output and law records before treating them as authoritative.

## Smoke check

`smoke.py` makes a call to each configured Sarvam service, so it requires a valid key and may incur API usage:

```powershell
.venv\Scripts\python smoke.py
```

The repository also contains `e2e.py` for a synthetic document pipeline run and offline tests under `tests/`. These are development checks, not evidence of legal accuracy. The README's previous verification note recorded successful service smoke checks and a synthetic Hindi-document flow on 26 Dec 2026.

## Main components

| Path | Role |
| --- | --- |
| `app/api.py` | FastAPI routes, account-protected document and Q&A endpoints, review API |
| `app/pipelines.py` | OCR ingestion, extraction, retrieval-grounded Q&A, notice triage |
| `app/audit.py` | Clause audit, reviewer decisions, report data |
| `app/law.py`, `app/vectors.py` | Law text storage and keyword / vector retrieval |
| `app/rules.py` | Deterministic payment-deadline rule |
| `app/ui.py` | Streamlit application |
| `web/` | Browser-based clause review and printable report |
| `demo/` | Synthetic demo agreement and notice |

## Product changes we would prioritize

1. Add the missing extraction confirmation step before checks and reports; make uncertain values visible and editable.
2. Protect client data: encrypt originals, add retention and deletion controls, and document Sarvam data handling for deployment.
3. Make law provenance and effective dates auditable, then replace paraphrased seed text with official, reviewed text.
4. Add per-firm / per-client workspaces and stronger user administration before handling multiple professional practices.
5. Build a test and evaluation set for OCR, extraction, retrieval, citations, and verdicts across supported languages; report failure cases as well as successes.
6. Add a real notice ingestion workflow with source links, deduplication, reviewer history, and alerts tied to affected clauses.

## Demo materials

`demo/hindi_purchase_agreement.pdf` and `demo/notice.txt` are synthetic demo inputs. The project has no real client documents, customer testimonials, or measured accuracy figures; do not present synthetic results as production evidence.

## Verified (26 Dec 2026, synthetic data only)
`smoke.py` passes for 105B, Translate, Bulbul, Prism (`/v2/systemone`). `e2e.py`: synthetic Hindi PDF -> Document AI (`doc_ai`) -> extraction -> rule -> cited Hindi answer -> Bulbul -> Saaras round-trip OK.
Quotes shown to users are cut from stored law text by code, never model-written. Do not upload real documents until Sarvam model-training opt-out and retention are set.

## Deploy (EC2)
Instance: Ubuntu 24.04, t3.medium, 30 GB disk. Ports 80 and 443 open, port 22 from your IP only. Point a domain at its IP.

1. Put the law PDFs in `laws/`, named `India Law NN <Act> <year>.pdf`. Only numbers 0-29 listed in `app/ingest_acts.py` (and 1, 2 for BNS, BNSS) are loaded; others are reported as SKIPPED. To add an Act, add its line with the in-force date to `ACTS`.
2. From your PC:

       scp -i key.pem -r laws .env ubuntu@SERVER_IP:~

3. On the server:

       git clone REPO_URL nyaai && cd nyaai
       mv ~/laws ~/.env . && chmod 600 .env
       nano .env        # add DOMAIN=your.domain.com and ADMIN_USERS=yourname
       bash deploy.sh

Anyone can register and spend Sarvam credits: before sharing the link, enable `basic_auth` in `Caddyfile`, then run `sudo docker compose restart caddy`.

Update code: `git pull && bash deploy.sh`. Logs: `sudo docker compose logs -f app`. Back up `data/`.
