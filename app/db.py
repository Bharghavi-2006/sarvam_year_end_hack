"""SQLite store: documents, chunks (FTS5), versioned law provisions, alerts, seen-hashes."""
import sqlite3, os

PATH = os.getenv("DB_PATH", "data/app.db")
SCHEMA = """
CREATE TABLE IF NOT EXISTS docs(id INTEGER PRIMARY KEY, user TEXT, name TEXT, hash TEXT, lang TEXT,
  status TEXT DEFAULT 'needs_confirm', fields TEXT, text TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5(body, user UNINDEXED, doc_id UNINDEXED, tokenize='unicode61');
CREATE TABLE IF NOT EXISTS law(id INTEGER PRIMARY KEY, key TEXT, title TEXT, text TEXT, valid_from TEXT,
  valid_to TEXT, source TEXT, status TEXT DEFAULT 'approved');
CREATE VIRTUAL TABLE IF NOT EXISTS law_fts USING fts5(body, law_id UNINDEXED, tokenize='unicode61');
CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY, user TEXT, title TEXT, law_quote TEXT, doc_quote TEXT, date TEXT);
CREATE TABLE IF NOT EXISTS seen(hash TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS audits(doc_id INTEGER PRIMARY KEY, total INTEGER, error TEXT);
CREATE TABLE IF NOT EXISTS picks(doc_id INTEGER PRIMARY KEY, blocks TEXT);
CREATE TABLE IF NOT EXISTS findings(id INTEGER PRIMARY KEY, doc_id INTEGER, n INTEGER, original TEXT, english TEXT,
  verdict TEXT, explanation TEXT, law_title TEXT, law_quote TEXT, valid_from TEXT, decision TEXT, final_verdict TEXT,
  note TEXT, UNIQUE(doc_id, n));
CREATE TABLE IF NOT EXISTS profiles(user TEXT PRIMARY KEY, state TEXT, size TEXT, sector TEXT);
CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, salt TEXT, hash TEXT);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user TEXT, expires REAL);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, user TEXT, chat TEXT, doc_id INTEGER, question TEXT,
  reply TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
"""


def conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(PATH) or ".", exist_ok=True)
    c = sqlite3.connect(PATH)
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c
