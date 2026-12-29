# NyaAI (Sarvam Year-End Hackathon)

Legal **information**, not legal advice. Data stored locally; page images, audio and excerpts are processed in Sarvam cloud.

Demo rule: pay micro/small suppliers within the agreed period (max 45 days) or 15 days without written agreement.

## Run
    python -m venv .venv && .venv\Scripts\pip install -r requirements.txt
    # put SARVAM_API_KEY in .env
    # to publish notices, also set ADMIN_USERS=yourname in the environment before starting the backend
    python smoke.py                         # one call per Sarvam service
    .venv\Scripts\uvicorn app.api:app       # backend :8000
    .venv\Scripts\streamlit run app/ui.py   # UI
    .venv\Scripts\python -m pytest -q       # offline tests
    .venv\Scripts\python -m app.ingest_law --valid-from YYYY-MM-DD   # PDFs in data/notices -> SQLite + Chroma

Pipelines: ingest (Document AI -> mask -> 105B extract -> user confirm -> index), QA (translate -> BM25 search with validity-date filter -> 105B cited answer, quotes verified -> max 2 query rewrites -> Translate back -> Bulbul), alerts (feed -> hash dedupe -> Prism -> 105B draft -> human approve -> new law version -> alerts).

Bharatiya Nyaya Sanhita (penal code) and Bharatiya Nagarik Suraksha Sanhita (criminal procedure, without its Schedules): `python -m app.ingest_bns path/to/act.pdf`, once per India Code PDF.

All other Acts: put PDFs named `India Law NN <Act> <year>.pdf` in one folder and run `python -m app.ingest_acts path/to/folder`. In-force dates are typed into `app/ingest_acts.py` and not verified.

Seed law text in `app/law.py` is a paraphrase; replace with official gazette text before real use.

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
