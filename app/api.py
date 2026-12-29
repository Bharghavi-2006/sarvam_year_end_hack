import base64, json, uuid
from datetime import date
from typing import Literal
from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sarvamai.core.api_error import ApiError
from . import audit, auth, law, pipelines as p, sarvam as sv, feeds
from .auth import admin, current_user
from .db import conn
from .mask import mask

app = FastAPI(title="NyaAI")
law.seed()
app.include_router(auth.router)


@app.middleware("http")
async def revalidate_pages(request, call_next):
    r = await call_next(request)
    if request.url.path.startswith("/review"):
        r.headers["Cache-Control"] = "no-cache"
    return r

@app.exception_handler(ApiError)
def sarvam_failed(request, e: ApiError):
    return JSONResponse({"detail": f"The Sarvam service returned an error ({e.status_code})."}, 502)


def owned(doc_id: int, user: str = Depends(current_user)) -> int:
    if not conn().execute("SELECT 1 FROM docs WHERE id=? AND user=?", (doc_id, user)).fetchone():
        raise HTTPException(404, "No document with that id.")
    return doc_id


def _remember(user: str, chat: str | None, doc_id: int | None, question: str, r: dict) -> dict:
    """Store the turn (question masked, no audio) and tell the client which chat it went to."""
    r["chat"] = chat or uuid.uuid4().hex
    reply = {k: r[k] for k in ("answer", "quotes", "lang", "checked", "voice_note") if k in r}
    c = conn()
    c.execute("INSERT INTO messages(user,chat,doc_id,question,reply) VALUES(?,?,?,?,?)",
              (user, r["chat"], doc_id or None, mask(question), json.dumps(reply, ensure_ascii=False)))
    c.commit()
    return r


def _history(user: str, chat: str | None, turns=3) -> list[tuple[str, str]]:
    """The last few (question, answer) pairs of this user's chat, oldest first."""
    rows = conn().execute("SELECT question,reply FROM messages WHERE user=? AND chat=? ORDER BY id DESC LIMIT ?",
                          (user, chat, turns)).fetchall()
    return [(r["question"], json.loads(r["reply"]).get("answer", "")) for r in reversed(rows)]


@app.get("/chats")
def chats(user: str = Depends(current_user)):
    return [dict(r) for r in conn().execute(
        """SELECT m.chat, m.question AS title, m.doc_id FROM messages m
        JOIN (SELECT MIN(id) first, MAX(id) last FROM messages WHERE user=? GROUP BY chat) g ON m.id=g.first
        ORDER BY g.last DESC""", (user,))]


@app.get("/chats/{chat}")
def chat_history(chat: str, user: str = Depends(current_user)):
    return [{"question": r["question"], **json.loads(r["reply"])} for r in conn().execute(
        "SELECT question,reply FROM messages WHERE user=? AND chat=? ORDER BY id", (user, chat))]


class Fields(BaseModel):
    fields: dict


class Ask(BaseModel):
    question: str
    chat: str | None = None
    lang: str = "en-IN"
    as_of: str | None = None
    voice: bool = False
    doc_id: int | None = None


@app.post("/docs")
def upload(user: str = Depends(current_user), lang: str = Form("auto"), file: UploadFile = File(...)):
    i = p.ingest(user, file.filename, file.file.read(), lang if lang == "auto" else _lang(lang))
    fields = json.loads(conn().execute("SELECT fields FROM docs WHERE id=?", (i,)).fetchone()["fields"])
    p.confirm(i, fields)  # no confirmation step: what was read is used as is
    return {"doc_id": i, "fields": fields}


@app.delete("/docs/{doc_id}")
def delete_doc(doc_id: int = Depends(owned)):
    if doc_id in audit.RUNNING:  # the running check would write its findings back
        raise HTTPException(409, "This document is still being checked. Delete it when the check finishes.")
    p.delete(doc_id)
    return {"ok": True}


@app.post("/docs/{doc_id}/confirm")
def confirm(body: Fields, doc_id: int = Depends(owned)):
    p.confirm(doc_id, body.fields)
    return p.check_doc(doc_id)


def _lang(code: str) -> str:
    if code not in sv.LANGS:
        raise HTTPException(422, f"Unsupported language: {code}. Choose one in the Language list.")
    return code


@app.post("/ask")
def ask(a: Ask, user: str = Depends(current_user)):
    if a.doc_id:
        owned(a.doc_id, user)
    lang = sv.detect(a.question) if a.lang == "auto" else _lang(a.lang)
    if not lang:
        raise HTTPException(422, "Could not tell which language that is. Choose it in the Language list.")
    r = p.ask(user, a.question, lang, a.as_of, a.voice, a.doc_id, _history(user, a.chat))
    if r["audio"]:
        r["audio"] = base64.b64encode(r["audio"]).decode()
    return _remember(user, a.chat, a.doc_id, a.question, r)


@app.post("/ask/voice")
def ask_voice(user: str = Depends(current_user), chat: str | None = Form(None), file: UploadFile = File(...), doc_id: int | None = Form(None),
              lang: str = Form("auto"), voice: bool = Form(True)):
    if doc_id:
        owned(doc_id, user)
    t = sv.stt(file.file.read(), "unknown" if lang == "auto" else _lang(lang))
    if not t["text"]:
        raise HTTPException(422, "No speech was heard. Check the microphone and speak again.")
    r = p.ask(user, t["text"], _lang(t["lang"]), voice=voice, doc_id=doc_id, history=_history(user, chat))
    r["heard"] = t["text"]
    r["audio"] = base64.b64encode(r["audio"]).decode() if r["audio"] else None
    return _remember(user, chat, doc_id, t["text"], r)


@app.post("/notices", dependencies=[Depends(admin)])
def notice(text: str = Form(...), source: str = Form("manual")):
    return {"draft": p.process_notice(text, source)}


@app.post("/notices/approve", dependencies=[Depends(admin)])
def approve(draft: dict):
    return {"law_id": p.approve_notice(draft)}


@app.get("/feeds/rbi")
def rbi():
    return feeds.fetch()[:20]


@app.get("/alerts")
def alerts(user: str = Depends(current_user)):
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
def docs(user: str = Depends(current_user)):
    return [{**dict(r), **audit.summary(r["id"])} for r in conn().execute(
        "SELECT id,name,lang FROM docs WHERE user=? AND status='confirmed' ORDER BY id DESC", (user,))]


@app.post("/docs/{doc_id}/audit")
def start_audit(bg: BackgroundTasks, doc_id: int = Depends(owned)):
    _state(doc_id)
    if doc_id not in audit.RUNNING:
        audit.RUNNING.add(doc_id)
        bg.add_task(audit.run, doc_id)
    return {"status": "running"}


@app.get("/docs/{doc_id}/audit")
def get_audit(doc_id: int = Depends(owned)):
    return _state(doc_id)


@app.post("/findings/{finding_id}")
def decide(finding_id: int, d: Decision, user: str = Depends(current_user)):
    if not conn().execute("SELECT 1 FROM findings f JOIN docs d ON d.id=f.doc_id WHERE f.id=? AND d.user=?",
                          (finding_id, user)).fetchone():
        raise HTTPException(404, "No such finding.")
    if d.decision == "override" and not d.verdict:
        raise HTTPException(422, "Choose the verdict to override with.")
    if not audit.decide(finding_id, d.decision, d.verdict, d.note):
        raise HTTPException(404, "No such finding.")
    return {"ok": True}


@app.get("/docs/{doc_id}/report")
def report(doc_id: int = Depends(owned)):
    _state(doc_id)
    return audit.report(doc_id)


app.mount("/review", StaticFiles(directory="web", html=True))
