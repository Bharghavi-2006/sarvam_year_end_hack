import base64, json, requests
import streamlit as st

API = "http://127.0.0.1:8000"
st.set_page_config(page_title="NyaAI")
st.title("NyaAI")
st.caption("Legal information, not legal advice. Consult an advocate or CA for decisions. "
           "Stored locally, processed in Sarvam cloud.")
web = st.session_state.setdefault("web", requests.Session())  # holds the login cookie
if "user" not in st.session_state:
    name, password = st.text_input("Username"), st.text_input("Password", type="password")
    for label, path in (("Log in", "login"), ("Create account", "register")):
        if st.button(label):
            r = web.post(f"{API}/{path}", json={"username": name, "password": password})
            if r.ok:
                st.session_state["user"] = r.json()["user"]
                st.rerun()
            st.error(r.json()["detail"])
    st.stop()
st.sidebar.write(st.session_state["user"])
t1, t2, t3 = st.tabs(["Upload & check", "Ask (text / voice)", "Alerts"])

with t1:
    lang = st.selectbox("Document language", ["hi-IN", "en-IN", "bn-IN", "gu-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"])
    f = st.file_uploader("PDF (or ZIP of page images)", type=["pdf", "zip"])
    if f and st.button("Read document"):
        r = web.post(f"{API}/docs", data={"lang": lang}, files={"file": (f.name, f.getvalue())})
        st.session_state["doc"] = r.json()
    if d := st.session_state.get("doc"):
        st.warning("Handwriting accuracy is unknown. Confirm every value.")
        edited = st.text_area("Extracted fields (JSON)", json.dumps(d["fields"], indent=2, ensure_ascii=False), height=260)
        if st.button("Confirm & check"):
            v = web.post(f"{API}/docs/{d['doc_id']}/confirm", json={"fields": json.loads(edited)}).json()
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
        show(web.post(f"{API}/ask", json={"question": q, "lang": qlang, "voice": True}).json())
    a = st.audio_input("…or speak (under 30 s)")
    if a and st.button("Ask by voice"):
        r = web.post(f"{API}/ask/voice", files={"file": ("q.wav", a.getvalue())}).json()
        st.caption("Heard: " + r["heard"]); show(r)

with t3:
    txt = st.text_area("Paste a notice to replay as an alert")
    if txt and st.button("Triage notice"):
        st.session_state["draft"] = web.post(f"{API}/notices", data={"text": txt}).json()["draft"]
    if dr := st.session_state.get("draft"):
        st.json(dr)
        if st.button("Approve & alert"):
            web.post(f"{API}/notices/approve", json=dr); st.session_state.pop("draft")
    for a_ in web.get(f"{API}/alerts").json():
        st.warning(f"**{a_['title']}** ({a_['date']})\n\n“{a_['law_quote']}”\n\n{a_['doc_quote']}")
