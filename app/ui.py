import base64, json, requests
import streamlit as st

API = "http://127.0.0.1:8000"
st.set_page_config(page_title="NyaAI")
st.title("NyaAI")
st.caption("Legal information, not legal advice. Consult an advocate or CA for decisions. "
           "Stored locally, processed in Sarvam cloud.")
user = st.sidebar.text_input("Business id", "demo-msme")
t1, t2, t3 = st.tabs(["Upload & check", "Ask (text / voice)", "Alerts"])

with t1:
    lang = st.selectbox("Document language", ["hi-IN", "en-IN", "bn-IN", "gu-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"])
    f = st.file_uploader("PDF (or ZIP of page images)", type=["pdf", "zip"])
    if f and st.button("Read document"):
        r = requests.post(f"{API}/docs", data={"user": user, "lang": lang}, files={"file": (f.name, f.getvalue())})
        st.session_state["doc"] = r.json()
    if d := st.session_state.get("doc"):
        st.warning("Handwriting accuracy is unknown. Confirm every value.")
        edited = st.text_area("Extracted fields (JSON)", json.dumps(d["fields"], indent=2, ensure_ascii=False), height=260)
        if st.button("Confirm & check"):
            v = requests.post(f"{API}/docs/{d['doc_id']}/confirm", json={"fields": json.loads(edited)}).json()
            (st.error if v["verdict"] == "possible issue" else st.info)(f"{v['verdict']}: {v['why']}")

def show(r):
    st.write(r["answer"])
    for q in r["quotes"]:
        st.caption(f"[{q['id']}] “{q['quote']}”")
    if r.get("audio"):
        st.audio(base64.b64decode(r["audio"]), format="audio/wav")

with t2:
    qlang = st.selectbox("Language", ["en-IN", "hi-IN"])
    q = st.text_input("Question")
    if q and st.button("Ask"):
        show(requests.post(f"{API}/ask", json={"user": user, "question": q, "lang": qlang, "voice": True}).json())
    a = st.audio_input("…or speak (under 30 s)")
    if a and st.button("Ask by voice"):
        r = requests.post(f"{API}/ask/voice", data={"user": user}, files={"file": ("q.wav", a.getvalue())}).json()
        st.caption("Heard: " + r["heard"]); show(r)

with t3:
    txt = st.text_area("Paste a notice to replay as an alert")
    if txt and st.button("Triage notice"):
        st.session_state["draft"] = requests.post(f"{API}/notices", data={"text": txt}).json()["draft"]
    if dr := st.session_state.get("draft"):
        st.json(dr)
        if st.button("Approve & alert"):
            requests.post(f"{API}/notices/approve", json=dr); st.session_state.pop("draft")
    for a_ in requests.get(f"{API}/alerts/{user}").json():
        st.warning(f"**{a_['title']}** ({a_['date']})\n\n“{a_['law_quote']}”\n\n{a_['doc_quote']}")
