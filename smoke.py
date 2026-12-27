"""One call per Sarvam service. Run after pasting key into .env: python smoke.py"""
from app import sarvam as sv

def step(name, fn):
    try:
        print(f"OK   {name}: {str(fn())[:80]!r}")
    except Exception as e:
        print(f"FAIL {name}: {type(e).__name__}: {str(e)[:200]}")

r = sv.client().chat.completions(model="sarvam-105b-conversations",
                                  messages=[{"role": "user", "content": "Say hello in one short line."}])
print("chat:", r.choices[0].message.content)
step("105B json", lambda: sv.chat_json("Return JSON {\"ok\": true}", "go"))
step("translate", lambda: sv.translate("भुगतान 45 दिनों के भीतर करें", "hi-IN", "en-IN"))
step("bulbul", lambda: len(sv.tts("नमस्ते", "hi-IN")))
step("prism", lambda: sv.prism_relevant("MSME payment rules amended", "payments to MSMEs"))
