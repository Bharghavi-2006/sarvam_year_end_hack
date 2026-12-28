"""Thin wrappers over the six Sarvam services. Key comes from env only."""
import array, base64, io, json, os, re, tempfile, wave, zipfile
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
        model=model, reasoning_effort=effort, temperature=0.1, max_tokens=4000,  # reasoning tokens count against this
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}], **kw)
    return _clean(r.choices[0].message.content)


def chat_json(system: str, user: str, json_mode=True, effort="low") -> dict:
    # JSON mode can make the model skip reasoning and return empty fields; turn it off for judgement calls
    t = chat(system, user, json_out=json_mode, effort=effort)
    m = re.search(r"\{.*\}", t, re.S)
    return json.loads(m.group(0) if m else t)  # JSONDecodeError is a ValueError


def translate(text: str, src: str, tgt: str) -> str:
    if not text or src == tgt:
        return text
    out = client().text.translate(input=text, source_language_code=src, target_language_code=tgt,
                                  model="sarvam-translate:v1", mode="formal").translated_text
    # the model sometimes prefixes its own commentary and adds markdown bold
    return re.sub(r"^\s*Here is the translation[^\n]*:\s*", "", out).replace("**", "").strip()


# English plus the 22 scheduled languages: what Saaras v4 and sarvam-translate:v1 accept
LANGS = dict(x.split(":") for x in (
    "en-IN:English hi-IN:Hindi bn-IN:Bengali gu-IN:Gujarati kn-IN:Kannada ml-IN:Malayalam mr-IN:Marathi od-IN:Odia "
    "pa-IN:Punjabi ta-IN:Tamil te-IN:Telugu as-IN:Assamese brx-IN:Bodo doi-IN:Dogri kok-IN:Konkani ks-IN:Kashmiri "
    "mai-IN:Maithili mni-IN:Manipuri ne-IN:Nepali sa-IN:Sanskrit sat-IN:Santali sd-IN:Sindhi ur-IN:Urdu").split())


def _silent(audio: bytes) -> bool:
    """A muted microphone. With a language hint Saaras invents a word for it and reports no probability."""
    try:
        with wave.open(io.BytesIO(audio)) as w:
            pcm = array.array("h", w.readframes(w.getnframes())) if w.getsampwidth() == 2 else None
    except (wave.Error, EOFError):
        return False  # not WAV: let the service judge it
    return pcm is not None and max(map(abs, pcm), default=0) < 300


def stt(audio: bytes, lang="unknown") -> dict:
    if _silent(audio):
        return {"text": "", "lang": lang}
    r = client().speech_to_text.transcribe(file=("q.wav", audio), model="saaras:v4",
                                           mode="transcribe", language_code=lang)
    # auto-detect gives noise a low probability (0.13); clear speech scores 0.99+, rarer languages from about 0.45
    p = getattr(r, "language_probability", None)
    text = "" if p is not None and p < 0.3 else (r.transcript or "").strip()
    return {"text": text, "lang": lang if lang != "unknown" else getattr(r, "language_code", None) or "hi-IN"}


def detect(text: str) -> str | None:
    """Language of typed text. Sarvam's text-lid knows only 11 languages, so ask 105B (21 of 22 right in testing)."""
    out = chat("Identify the language of the user's text. Many Indian languages share a script, so decide by grammar "
               "and function words. Reply with the code only, one of: " + ", ".join(f"{k} ({v})" for k, v in LANGS.items()),
               text[:500]).strip()
    return out if out in LANGS else None


BULBUL = {"hi-IN", "en-IN", "bn-IN", "gu-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"}
# No Bulbul voice of their own, but another language's voice reads their script intelligibly (checked through Saaras)
READ_AS = {"as-IN": "bn-IN", **dict.fromkeys(["brx-IN", "doi-IN", "kok-IN", "mai-IN", "ne-IN", "sa-IN", "sd-IN", "ur-IN"], "hi-IN")}


def tts(text: str, lang: str) -> bytes | None:
    voice = READ_AS.get(lang, lang)
    if voice not in BULBUL:
        return None  # Kashmiri, Manipuri, Santali: no voice can read the script
    r = client().text_to_speech.convert(text=text[:2400], language_code=voice, model="bulbul:v3",
                                        speaker="priya", output_audio_codec="wav")
    return base64.b64decode(r.audios[0])


def speak(text: str, lang: str, text_en: str) -> tuple[bytes | None, str]:
    """(audio, note). The note tells the user when the voice is not a native one."""
    name = LANGS.get(lang, lang)
    if lang in BULBUL:
        return tts(text, lang), ""
    if lang in READ_AS:
        return tts(text, lang), f"Sarvam has no {name} voice yet; a {LANGS[READ_AS[lang]]} voice is reading it."
    return (tts(translate(text_en, "en-IN", "hi-IN"), "hi-IN"),
            f"Sarvam has no {name} voice yet; the answer is spoken in Hindi. The text above is in {name}.")


def ocr(path: str, lang: str) -> str:
    """Document AI Parse job (doc_ai API): returns markdown text. Handwriting sets content_type=mixed."""
    import time, httpx
    c = client().doc_ai
    name = os.path.basename(path)
    hint = {} if lang == "auto" else {"language": lang}  # without one Document AI reads as "indic"
    job = c.parse(file=[(name, open(path, "rb").read())], output_format="md", content_type="mixed", **hint)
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
