from fastapi.testclient import TestClient
from app import api, db


def test_login_history_and_isolation(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "PATH", str(tmp_path / "t.db"))
    monkeypatch.setattr(api.p, "ask", lambda *a, **k: {"answer": "ok", "quotes": [], "lang": "en-IN", "audio": None})
    alice, bob = TestClient(api.app), TestClient(api.app)
    assert alice.get("/documents").status_code == 401
    assert alice.post("/register", json={"username": "alice", "password": "short"}).status_code == 422
    assert alice.post("/register", json={"username": "Alice", "password": "password-1"}).json() == {"user": "alice"}
    assert "httponly" in alice.post("/login", json={"username": "alice", "password": "password-1"}).headers["set-cookie"].lower()
    assert bob.post("/register", json={"username": "alice", "password": "password-2"}).status_code == 409
    bob.post("/register", json={"username": "bob", "password": "password-2"})

    chat = alice.post("/ask", json={"question": "my PAN is ABCDE1234F", "lang": "en-IN"}).json()["chat"]
    assert alice.get("/chats").json()[0]["chat"] == chat
    assert "ABCDE1234F" not in alice.get(f"/chats/{chat}").json()[0]["question"]  # stored masked
    assert bob.get("/chats").json() == [] and bob.get(f"/chats/{chat}").json() == []

    c = db.conn()
    doc = c.execute("INSERT INTO docs(user,name,status) VALUES('alice','a.pdf','confirmed')").lastrowid
    c.commit()
    assert bob.get(f"/docs/{doc}/audit").status_code == 404
    assert bob.get(f"/docs/{doc}/report").status_code == 404
    assert bob.post("/ask", json={"question": "x", "lang": "en-IN", "doc_id": doc}).status_code == 404
    assert bob.post("/notices/approve", json={}).status_code == 403

    c.execute("INSERT INTO findings(doc_id,n) VALUES(?,1)", (doc,))
    c.commit()
    monkeypatch.setattr(api.p.vectors, "collection", lambda n: type("Col", (), {"delete": lambda self, **k: None})())
    assert bob.delete(f"/docs/{doc}").status_code == 404
    assert alice.delete(f"/docs/{doc}").json() == {"ok": True}
    assert alice.get("/documents").json() == []
    assert not c.execute("SELECT 1 FROM findings WHERE doc_id=?", (doc,)).fetchone()

    alice.post("/logout")
    assert alice.get("/chats").status_code == 401
    for _ in range(5):
        assert alice.post("/login", json={"username": "alice", "password": "wrong-password"}).status_code == 401
    assert alice.post("/login", json={"username": "alice", "password": "password-1"}).status_code == 429


def test_follow_up_sees_earlier_turns_of_own_chat_only(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "PATH", str(tmp_path / "t.db"))
    seen, prompts = [], []
    real_ask = api.p.ask
    monkeypatch.setattr(api.p, "ask", lambda *a: seen.append(a[-1]) or {"answer": f"re {a[1]}", "quotes": [], "audio": None})
    alice, bob = TestClient(api.app), TestClient(api.app)
    alice.post("/register", json={"username": "alice", "password": "password-1"})
    bob.post("/register", json={"username": "bob", "password": "password-2"})

    chat = None
    for q in ["q1", "q2", "q3", "q4", "q5"]:
        chat = alice.post("/ask", json={"question": q, "chat": chat}).json()["chat"]
    bob.post("/ask", json={"question": "x", "chat": chat})
    assert seen[0] == [] and seen[4] == [("q2", "re q2"), ("q3", "re q3"), ("q4", "re q4")]
    assert seen[5] == []  # another user's chat id gives nothing

    # the pipeline routes the rewritten question, not the bare follow-up
    monkeypatch.setattr(api.p.sv, "chat", lambda system, user, **k: prompts.append(user) or (
        "What is the penalty for theft?" if system == api.p.FOLLOWUP_SYS else "Hello."))
    routed = []
    monkeypatch.setattr(api.p, "_route", lambda q: routed.append(q) or ("chat", "Hello."))
    real_ask("alice", "and the penalty?", history=[("What is theft?", "Theft is ...")])
    assert "What is theft?" in prompts[0] and routed == ["What is the penalty for theft?"]
