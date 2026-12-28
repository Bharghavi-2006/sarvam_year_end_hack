import base64, json
from datetime import date
from typing import Literal
from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sarvamai.core.api_error import ApiError
from . import audit, law, pipelines as p, sarvam as sv, feeds
from .db import conn

app = FastAPI(title="NyaAI")
law.seed()

@app.exception_handler(ApiError)
def sarvam_failed(request, e: ApiError):
    return JSONResponse({"detail": f"The Sarvam service returned an error ({e.status_code})."}, 502)


# shortcut: user id is a plain string; replace with real login before any real data.


class Fields(BaseModel):
    fields: dict


class Ask(BaseModel):
    user: str
    question: str
    lang: str = "en-IN"
    as_of: str | None = None
    voice: bool = False
    doc_id: int | None = None


@app.post("/docs")
def upload(user: str = Form(...), lang: str = Form("auto"), file: UploadFile = File(...)):
    i = p.ingest(user, file.filename, file.file.read(), lang if lang == "auto" else _lang(lang))
    d = conn().execute("SELECT fields FROM docs WHERE id=?", (i,)).fetchone()
    return {"doc_id": i, "fields": json.loads(d["fields"])}


@app.post("/docs/{doc_id}/confirm")
def confirm(doc_id: int, body: Fields):
    p.confirm(doc_id, body.fields)
    return p.check_doc(doc_id)


def _lang(code: str) -> str:
    if code not in sv.LANGS:
        raise HTTPException(422, f"Unsupported language: {code}. Choose one in the Language list.")
    return code


@app.post("/ask")
def ask(a: Ask):
    lang = sv.detect(a.question) if a.lang == "auto" else _lang(a.lang)
    if not lang:
        raise HTTPException(422, "Could not tell which language that is. Choose it in the Language list.")
    r = p.ask(a.user, a.question, lang, a.as_of, a.voice, a.doc_id)
    if r["audio"]:
        r["audio"] = base64.b64encode(r["audio"]).decode()
    return r


@app.post("/ask/voice")
def ask_voice(user: str = Form(...), file: UploadFile = File(...), doc_id: int | None = Form(None),
              lang: str = Form("auto")):
    t = sv.stt(file.file.read(), "unknown" if lang == "auto" else _lang(lang))
    if not t["text"]:
        raise HTTPException(422, "No speech was heard. Check the microphone and speak again.")
    r = p.ask(user, t["text"], _lang(t["lang"]), voice=True, doc_id=doc_id)
    r["heard"] = t["text"]
    r["audio"] = base64.b64encode(r["audio"]).decode() if r["audio"] else None
    return r


@app.post("/notices")
def notice(text: str = Form(...), source: str = Form("manual")):
    return {"draft": p.process_notice(text, source)}


@app.post("/notices/approve")
def approve(draft: dict):
    return {"law_id": p.approve_notice(draft)}


@app.get("/feeds/rbi")
def rbi():
    return feeds.fetch()[:20]


@app.get("/alerts/{user}")
def alerts(user: str):
    return [dict(r) for r in conn().execute("SELECT * FROM alerts WHERE user=? ORDER BY id DESC", (user,))]


class Decision(BaseModel):
    decision: Literal["accept", "override"] | None = None
    verdict: Literal["conflicts", "penalty", "consistent", "not_covered", "needs_review"] | None = None
    note: str | None = None


def _state(doc_id: int) -> dict:
    s = audit.state(doc_id)
    if not s:
        raise HTTPException(404, "No confirmed document with that id.")
    return s


@app.get("/documents")  # /docs is FastAPI's Swagger page
def docs(user: str):
    return [dict(r) for r in conn().execute(
        "SELECT id,name,lang FROM docs WHERE user=? AND status='confirmed' ORDER BY id DESC", (user,))]


@app.post("/docs/{doc_id}/audit")
def start_audit(doc_id: int, bg: BackgroundTasks):
    _state(doc_id)
    if doc_id not in audit.RUNNING:
        audit.RUNNING.add(doc_id)
        bg.add_task(audit.run, doc_id)
    return {"status": "running"}


@app.get("/docs/{doc_id}/audit")
def get_audit(doc_id: int):
    return _state(doc_id)


@app.post("/findings/{finding_id}")
def decide(finding_id: int, d: Decision):
    if d.decision == "override" and not d.verdict:
        raise HTTPException(422, "Choose the verdict to override with.")
    if not audit.decide(finding_id, d.decision, d.verdict, d.note):
        raise HTTPException(404, "No such finding.")
    return {"ok": True}


@app.get("/docs/{doc_id}/report")
def report(doc_id: int):
    _state(doc_id)
    return audit.report(doc_id)


app.mount("/review", StaticFiles(directory="web", html=True))
