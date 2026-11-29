"""Opt-in local chat evidence; never a training, PostgreSQL or cloud writer."""

import hashlib
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

PATH = Path("state/chat_history.sqlite3")


def owner_key(code, scope):
    if not isinstance(code, str) or not 16 <= len(code) <= 128:
        raise ValueError("Use a private history code of 16–128 characters")
    return hashlib.sha256((code + "\0" + scope).encode()).hexdigest()


@contextmanager
def connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    if os.name != "nt":
        path.chmod(0o600)
    db.executescript("""CREATE TABLE IF NOT EXISTS chat_turn (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, question TEXT NOT NULL,
        answer TEXT NOT NULL, result TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS chat_owner ON chat_turn(owner,created_at);
        CREATE TABLE IF NOT EXISTS chat_feedback (
        turn_id TEXT PRIMARY KEY REFERENCES chat_turn(id), positive INTEGER NOT NULL
        CHECK(positive IN (0,1)), correction TEXT NOT NULL, updated_at TEXT NOT NULL);""")
    db.execute("PRAGMA foreign_keys=ON")
    try:
        with db:
            yield db
    finally:
        db.close()


def save_turn(code, scope, question, result, *, turn_id=None, path=PATH):
    owner = owner_key(code, scope)
    answer = result.get("answer", "")
    if not isinstance(question, str) or not isinstance(answer, str) or not 1 <= len(question.strip()) <= 2000 or not 1 <= len(answer) <= 16000:
        raise ValueError("Chat text exceeds local history limits")
    payload = json.dumps(result, ensure_ascii=False, sort_keys=True)
    if len(payload.encode()) > 131072:
        raise ValueError("Evidence packet exceeds history limit")
    identifier = turn_id or str(uuid4())
    with connect(path) as db:
        old = db.execute("SELECT owner,question,answer,result FROM chat_turn WHERE id=?", (identifier,)).fetchone()
        expected = (owner, question, answer, payload)
        if old:
            if old != expected:
                raise ValueError("History identity collision")
            return identifier
        if db.execute("SELECT count(*) FROM chat_turn WHERE owner=?", (owner,)).fetchone()[0] >= 1000:
            raise ValueError("History is full; existing records were preserved")
        db.execute("INSERT INTO chat_turn VALUES(?,?,?,?,?,?)",
                   (identifier, *expected, datetime.now(UTC).isoformat()))
    return identifier


def load_turns(code, scope, *, path=PATH):
    owner = owner_key(code, scope)
    if not Path(path).exists():
        return []
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        rows = db.execute("SELECT id,question,result FROM chat_turn WHERE owner=? ORDER BY created_at DESC,id DESC LIMIT 6", (owner,)).fetchall()
    return [{"id": r[0], "question": r[1], "result": json.loads(r[2])} for r in reversed(rows)]


def save_feedback(code, scope, turn_id, positive, correction="", *, path=PATH):
    owner = owner_key(code, scope)
    if type(positive) is not bool or len(correction) > 2000:
        raise ValueError("Invalid feedback")
    with connect(path) as db:
        if not db.execute("SELECT 1 FROM chat_turn WHERE id=? AND owner=?", (turn_id, owner)).fetchone():
            raise PermissionError("History access denied")
        db.execute("""INSERT INTO chat_feedback VALUES(?,?,?,?) ON CONFLICT(turn_id)
                   DO UPDATE SET positive=excluded.positive,correction=excluded.correction,updated_at=excluded.updated_at""",
                   (turn_id, int(positive), correction, datetime.now(UTC).isoformat()))
