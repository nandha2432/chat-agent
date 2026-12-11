"""Persistent, timestamped conversation memory (SQLite, stdlib only)."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Message:
    role: str      # "user" | "assistant"
    content: str
    ts: datetime   # timezone-aware, UTC

    def local(self) -> datetime:
        return self.ts.astimezone()


class Memory:
    def __init__(self, path: str = "memory.db"):
        self.db = sqlite3.connect(path)
        self.db.execute(
            """CREATE TABLE IF NOT EXISTS messages(
                 id INTEGER PRIMARY KEY AUTOINCREMENT,
                 role TEXT NOT NULL,
                 content TEXT NOT NULL,
                 ts TEXT NOT NULL)"""
        )
        self.db.commit()

    def add(self, role: str, content: str, ts: datetime | None = None) -> None:
        ts = ts or datetime.now(timezone.utc)
        self.db.execute(
            "INSERT INTO messages(role, content, ts) VALUES (?,?,?)",
            (role, content, ts.astimezone(timezone.utc).isoformat()),
        )
        self.db.commit()

    def _rows(self, sql: str, args=()) -> list[Message]:
        return [
            Message(r, c, datetime.fromisoformat(t))
            for r, c, t in self.db.execute(sql, args)
        ]

    def recent(self, n: int) -> list[Message]:
        """Last n messages, oldest first."""
        rows = self._rows(
            "SELECT role, content, ts FROM messages ORDER BY id DESC LIMIT ?", (n,)
        )
        return rows[::-1]

    def older_questions(self, skip_recent: int, limit: int = 200) -> list[Message]:
        """User questions that fell out of the recent window (most recent `limit`)."""
        rows = self._rows(
            """SELECT role, content, ts FROM messages WHERE role='user' AND id <
               COALESCE((SELECT id FROM messages ORDER BY id DESC LIMIT 1 OFFSET ?), 0)
               ORDER BY id DESC LIMIT ?""",
            (skip_recent - 1, limit),
        )
        return rows[::-1]

    def clear(self) -> None:
        self.db.execute("DELETE FROM messages")
        self.db.commit()
