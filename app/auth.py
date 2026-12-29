"""Accounts and sessions: scrypt password hashes, random session token in an HttpOnly cookie (only its hash is stored)."""
import hashlib, hmac, os, re, secrets, sqlite3, time
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from .db import conn

COOKIE, TTL = "session", 7 * 86400
router = APIRouter()
_fails: dict[str, list[float]] = {}  # shortcut: per process; use a shared store if more than one worker


class Login(BaseModel):
    username: str
    password: str


def _hash(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(request: Request) -> str:
    r = conn().execute("SELECT user FROM sessions WHERE token=? AND expires>?",
                       (_token_hash(request.cookies.get(COOKIE, "")), time.time())).fetchone()
    if not r:
        raise HTTPException(401, "Please log in.")
    return r["user"]


def admin(user: str = Depends(current_user)) -> str:
    """Law is shared by everyone, so only named accounts may change it."""
    if user not in os.getenv("ADMIN_USERS", "").lower().split(","):
        raise HTTPException(403, "Only an administrator can do this.")
    return user


def _start(user: str, request: Request, response: Response) -> dict:
    token = secrets.token_urlsafe(32)
    c = conn()
    c.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
    c.execute("INSERT INTO sessions VALUES(?,?,?)", (_token_hash(token), user, time.time() + TTL))
    c.commit()
    response.set_cookie(COOKIE, token, max_age=TTL, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https")
    return {"user": user}


@router.post("/register")
def register(a: Login, request: Request, response: Response):
    name = a.username.strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9._@-]{2,63}", name):
        raise HTTPException(422, "Username: 3 to 64 letters, digits, dot, dash, underscore or @.")
    if not 8 <= len(a.password) <= 128:
        raise HTTPException(422, "Password: 8 to 128 characters.")
    salt = secrets.token_bytes(16)
    c = conn()
    try:
        c.execute("INSERT INTO users VALUES(?,?,?)", (name, salt.hex(), _hash(a.password, salt)))
    except sqlite3.IntegrityError:
        c.rollback()  # otherwise the failed insert keeps the database locked
        raise HTTPException(409, "That username is taken.")
    c.commit()
    return _start(name, request, response)


@router.post("/login")
def login(a: Login, request: Request, response: Response):
    name = a.username.strip().lower()
    recent = [t for t in _fails.get(name, []) if time.time() - t < 300]
    if len(recent) >= 5:
        raise HTTPException(429, "Too many failed attempts. Wait five minutes.")
    r = conn().execute("SELECT salt,hash FROM users WHERE name=?", (name,)).fetchone()
    # hash even for an unknown name, so timing does not reveal which accounts exist
    got = _hash(a.password[:128], bytes.fromhex(r["salt"]) if r else bytes(16))
    if not r or not hmac.compare_digest(got, r["hash"]):
        _fails[name] = recent + [time.time()]
        raise HTTPException(401, "Wrong username or password.")
    _fails.pop(name, None)
    return _start(name, request, response)


@router.post("/logout")
def logout(request: Request, response: Response):
    c = conn()
    c.execute("DELETE FROM sessions WHERE token=?", (_token_hash(request.cookies.get(COOKIE, "")),))
    c.commit()
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me")
def me(user: str = Depends(current_user)):
    return {"user": user}
