"""End-to-end on a SYNTHETIC Hindi doc (never real customer files). Spends a little credit."""
import os, json
os.environ["DB_PATH"] = "data/e2e.db"
if os.path.exists("data/e2e.db"): os.remove("data/e2e.db")
from datetime import date
from PIL import Image, ImageDraw, ImageFont
from app import law, pipelines as p, sarvam as sv

LINES = ["क्रय अनुबंध (नमूना)", "क्रेता: श्री राम ट्रेडर्स", "आपूर्तिकर्ता: सीता लघु उद्योग (लघु उद्यम, निर्माता)",
         "बिल राशि: 50000 रुपये", "माल स्वीकृति की तारीख: 01-09-2026", "भुगतान की अवधि: 60 दिन (लिखित सहमति)",
         "भुगतान अभी तक नहीं किया गया"]
img = Image.new("RGB", (1000, 120 + 70 * len(LINES)), "white")
f = ImageFont.truetype("C:/Windows/Fonts/Nirmala.ttc", 36)
d = ImageDraw.Draw(img)
for i, t in enumerate(LINES): d.text((40, 40 + 70 * i), t, font=f, fill="black")
os.makedirs("data", exist_ok=True); img.save("data/synthetic.pdf")

law.seed()
doc = p.ingest("demo", "synthetic.pdf", open("data/synthetic.pdf", "rb").read(), "hi-IN")
fields = json.loads(__import__("app.db", fromlist=["x"]).conn().execute("SELECT fields FROM docs").fetchone()[0])
print("extracted:", fields)
p.confirm(doc, fields)
print("verdict:", p.check_doc(doc, today=date(2026, 12, 26)))
r = p.ask("demo", "मुझे छोटे आपूर्तिकर्ता को कितने दिनों में भुगतान करना चाहिए?", "hi-IN", voice=True)
print("answer:", r["answer"], "\nquotes:", [q["id"] for q in r["quotes"]], "audio bytes:", len(r["audio"] or b""))
print("stt round-trip:", sv.stt(r["audio"]))
dr = p.process_notice(law.DEMO_NOTICE, "egazette S.O. 5575(E)")
print("notice draft:", dr)
