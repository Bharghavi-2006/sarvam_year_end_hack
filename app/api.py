import base64, json
from datetime import date
from fastapi import FastAPI, File, Form, UploadFile
from pydantic import BaseModel
from . import law, pipelines as p, sarvam as sv, feeds
from .db import conn

app = FastAPI(title="MSME compliance alert assistant")
law.seed()
# shortcut: user id is a plain string; replace with real login before any real data.


class Fields(BaseModel):
    fields: dict


class Ask(BaseModel):
    user: str
    question: str
    lang: str = "en-IN"
    as_of: str | None = None
    voice: bool = False


@app.post("/docs")
async def upload(user: str = Form(...), lang: str = Form("hi-IN"), file: UploadFile = File(...)):
    i = p.ingest(user, file.filename, await file.read(), lang)
    d = conn().execute("SELECT fields FROM docs WHERE id=?", (i,)).fetchone()
    return {"doc_id": i, "fields": json.loads(d["fields"])}


@app.post("/docs/{doc_id}/confirm")
def confirm(doc_id: int, body: Fields):
    p.confirm(doc_id, body.fields)
    return p.check_doc(doc_id)


@app.post("/ask")
def ask(a: Ask):
    r = p.ask(a.user, a.question, a.lang, a.as_of, a.voice)
    if r["audio"]:
        r["audio"] = base64.b64encode(r["audio"]).decode()
    return r


@app.post("/ask/voice")
async def ask_voice(user: str = Form(...), file: UploadFile = File(...)):
    t = sv.stt(await file.read())
    r = p.ask(user, t["text"], t["lang"], voice=True)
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
