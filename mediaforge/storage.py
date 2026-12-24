"""SQLite persistence for MediaForge's local-first MVP."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL DEFAULT 'rss',
    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    etag TEXT,
    last_modified TEXT,
    last_fetched_at TEXT,
    last_error TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE TABLE IF NOT EXISTS content_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    canonical_url TEXT NOT NULL UNIQUE,
    summary TEXT NOT NULL DEFAULT '',
    author TEXT NOT NULL DEFAULT '',
    published_at TEXT,
    fetched_at TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    FOREIGN KEY(source_id) REFERENCES sources(id)
);
CREATE INDEX IF NOT EXISTS idx_items_published ON content_items(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_items_source ON content_items(source_id);
"""


class Database:
    """Small SQLite unit-of-work wrapper; one connection per operation."""

    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        self._memory_lock = threading.RLock()
        self._memory_connection = sqlite3.connect(":memory:", check_same_thread=False) if self.path == ":memory:" else None
        if self._memory_connection is not None:
            self._memory_connection.row_factory = sqlite3.Row
            self._memory_connection.executescript(SCHEMA)
        else:
            with self.connection() as conn:
                conn.executescript(SCHEMA)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        is_memory = self._memory_connection is not None
        if is_memory:
            self._memory_lock.acquire()
        conn = self._memory_connection if is_memory else sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            if not is_memory:
                conn.close()
            else:
                self._memory_lock.release()

    def add_source(self, name: str, url: str, kind: str = "rss") -> dict:
        with self.connection() as conn:
            cur = conn.execute(
                "INSERT INTO sources(name,url,kind) VALUES(?,?,?)",
                (name.strip(), url.strip(), kind),
            )
            row = conn.execute("SELECT * FROM sources WHERE id=?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def list_sources(self) -> list[dict]:
        with self.connection() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM sources ORDER BY id DESC")]

    def get_source(self, source_id: int) -> dict | None:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone()
            return dict(row) if row else None

    def update_source_fetch(self, source_id: int, *, etag: str | None,
                            last_modified: str | None, fetched_at: str,
                            error: str | None = None) -> None:
        with self.connection() as conn:
            conn.execute(
                """UPDATE sources SET etag=?, last_modified=?, last_fetched_at=?,
                   last_error=? WHERE id=?""",
                (etag, last_modified, fetched_at, error, source_id),
            )

    def save_items(self, source_id: int, items: list[dict]) -> int:
        inserted = 0
        with self.connection() as conn:
            for item in items:
                cur = conn.execute(
                    """INSERT OR IGNORE INTO content_items
                       (source_id,title,url,canonical_url,summary,author,published_at,
                        fetched_at,content_hash)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (source_id, item["title"], item["url"], item["canonical_url"],
                     item.get("summary", ""), item.get("author", ""),
                     item.get("published_at"), item["fetched_at"], item["content_hash"]),
                )
                inserted += cur.rowcount
        return inserted

    def list_items(self, limit: int = 50, offset: int = 0) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        offset = max(0, int(offset))
        with self.connection() as conn:
            rows = conn.execute(
                """SELECT i.*, s.name AS source_name FROM content_items i
                   JOIN sources s ON s.id=i.source_id
                   ORDER BY COALESCE(i.published_at, i.fetched_at) DESC, i.id DESC
                   LIMIT ? OFFSET ?""", (limit, offset),
            )
            return [dict(r) for r in rows]
