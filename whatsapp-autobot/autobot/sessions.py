"""Conversation state per customer, kept in SQLite so restarts lose nothing."""
import json
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Session:
    phone: str
    state: str = "NEW"
    data: dict = field(default_factory=dict)
    paused: bool = False


class SessionStore:
    def __init__(self, path: Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS sessions (phone TEXT PRIMARY KEY, state TEXT, "
                "data TEXT, paused INTEGER DEFAULT 0, updated_at REAL)"
            )
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS processed (msg_id TEXT PRIMARY KEY, at REAL)"
            )

    def get(self, phone: str) -> Session:
        with self._lock:
            row = self._db.execute(
                "SELECT state, data, paused FROM sessions WHERE phone = ?", (phone,)
            ).fetchone()
        if not row:
            return Session(phone=phone)
        return Session(phone=phone, state=row[0], data=json.loads(row[1] or "{}"),
                       paused=bool(row[2]))

    def save(self, s: Session) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO sessions (phone, state, data, paused, updated_at) VALUES (?,?,?,?,?) "
                "ON CONFLICT(phone) DO UPDATE SET state=excluded.state, data=excluded.data, "
                "paused=excluded.paused, updated_at=excluded.updated_at",
                (s.phone, s.state, json.dumps(s.data, ensure_ascii=False), int(s.paused), time.time()),
            )

    def first_time(self, msg_id: str) -> bool:
        """Record a WhatsApp message id. False if we already handled it (Meta retries)."""
        if not msg_id:
            return True
        with self._lock, self._db:
            cur = self._db.execute(
                "INSERT OR IGNORE INTO processed (msg_id, at) VALUES (?, ?)", (msg_id, time.time())
            )
            # Keep the table small: forget ids older than 3 days.
            self._db.execute("DELETE FROM processed WHERE at < ?", (time.time() - 3 * 86400,))
            return cur.rowcount == 1
