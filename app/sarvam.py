"""Thin wrappers over the six Sarvam services. Key comes from env only."""
import base64, io, json, os, re, tempfile, zipfile
from dotenv import load_dotenv
from sarvamai import SarvamAI

load_dotenv()
LLM = "sarvam-105b"
PRISM = "sarvam-prism"
_client = None


def client() -> SarvamAI:
    global _client
    key = os.getenv("SARVAM_API_KEY")
    if not key:
        raise RuntimeError("SARVAM_API_KEY missing: paste it into .env")
    _client = _client or SarvamAI(api_subscription_key=key)
    return _client


def _clean(t: str) -> str:
    return re.sub(r"<think>.*?</think>", "", t or "", flags=re.S).strip()


def chat(system: str, user: str, json_out=False, model=LLM, effort="low") -> str:
    kw = {"response_format": {"type": "json_object"}} if json_out else {}
    r = client().chat.completions(
        model=model, reasoning_effort=effort, temperature=0.1, max_tokens=2000,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **kw)
    return _clean(r.choices[0].message.content)


def chat_json(system: str, user: str) -> dict:
    t = chat(system, user, json_out=True)
    m = re.search(r"\{.*\}", t, re.S)
    return json.loads(m.group(0) if m else t)  # JSONDecodeError is a ValueError


def translate(text: str, src: str, tgt: str) -> str:
    if not text or src == tgt:
        return text
    return client().text.translate(input=text, source_language_code=src, target_language_code=tgt,
                                   model="sarvam-translate:v1", mode="formal").translated_text


def stt(audio: bytes, lang="unknown") -> dict:
    r = client().speech_to_text.transcribe(file=("q.wav", audio), model="saaras:v4",
                                           mode="transcribe", language_code=lang)
    return {"text": r.transcript, "lang": getattr(r, "language_code", None) or "hi-IN"}


BULBUL = {"hi-IN", "en-IN", "bn-IN", "gu-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"}


def tts(text: str, lang: str) -> bytes | None:
    if lang not in BULBUL:
        return None  # Bulbul has 11 languages; others get text only
    r = client().text_to_speech.convert(text=text[:2400], language_code=lang, model="bulbul:v3",
                                        speaker="priya", output_audio_codec="wav")
    return base64.b64decode(r.audios[0])


def ocr(path: str, lang: str) -> str:
    """Document AI Parse job (doc_ai API): returns markdown text. Handwriting sets content_type=mixed."""
    import time, httpx
    c = client().doc_ai
    name = os.path.basename(path)
    job = c.parse(file=[(name, open(path, "rb").read())], language=lang, output_format="md", content_type="mixed")
    t0 = time.time()
    while True:
        st = c.get_status(job.job_id)
        if st.status in ("completed", "partially_completed"):
            break
        if st.status in ("failed", "rejected") or time.time() - t0 > 600:
            raise RuntimeError(f"Document AI job {st.status}: {st.error}")
        time.sleep(2)
    d = c.get_download_url(job.job_id)
    r = httpx.request(d.method, d.url, headers=d.headers or {}, timeout=300)
    r.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        return chr(10).join(z.read(n).decode("utf8", "ignore") for n in sorted(z.namelist()) if n.endswith(".md"))


def prism_relevant(text: str, topic: str) -> bool:
    """Prism /v2/systemone yes/no. Unsure or error counts as relevant (weak on Indian languages)."""
    import httpx
    try:
        r = httpx.post("https://api.sarvam.ai/v2/systemone", timeout=60,
                       headers={"api-subscription-key": os.environ["SARVAM_API_KEY"]},
                       json={"model": PRISM, "state": text[:6000],
                             "questions": {"q1": {"type": "noul", "instructions": f"Is this notice about: {topic}?"}}})
        r.raise_for_status()
        return float(r.json()["answers"]["q1"]["noul"]) >= 0.3
    except Exception:
        return True
