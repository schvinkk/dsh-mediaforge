"""SQLite persistence for MediaForge's local-first MVP."""
from __future__ import annotations

import hashlib
import sqlite3
import json
import threading
import re
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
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
    source_type TEXT NOT NULL DEFAULT 'rss' CHECK (source_type IN ('rss','rsshub','manual')),
    base_url TEXT,
    last_success_at TEXT,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    last_http_status INTEGER,
    last_latency_ms INTEGER,
    total_fetches INTEGER NOT NULL DEFAULT 0,
    total_failures INTEGER NOT NULL DEFAULT 0,
    last_error_kind TEXT,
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
CREATE TABLE IF NOT EXISTS content_item_sources (
    content_item_id INTEGER NOT NULL REFERENCES content_items(id) ON DELETE CASCADE,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    author TEXT NOT NULL DEFAULT '',
    published_at TEXT,
    fetched_at TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    PRIMARY KEY(content_item_id, source_id)
);
CREATE INDEX IF NOT EXISTS idx_content_item_sources_source ON content_item_sources(source_id);
INSERT OR IGNORE INTO content_item_sources
    (content_item_id,source_id,title,url,summary,author,published_at,fetched_at,content_hash)
SELECT id,source_id,title,url,summary,author,published_at,fetched_at,content_hash
FROM content_items;
CREATE TABLE IF NOT EXISTS creator_profile (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    niche TEXT NOT NULL DEFAULT '',
    audience TEXT NOT NULL DEFAULT '',
    tone TEXT NOT NULL DEFAULT '',
    keywords_json TEXT NOT NULL DEFAULT '[]',
    excluded_keywords_json TEXT NOT NULL DEFAULT '[]',
    track_key TEXT NOT NULL DEFAULT '',
    primary_platform TEXT NOT NULL DEFAULT '',
    goals_json TEXT NOT NULL DEFAULT '[]',
    platforms_json TEXT NOT NULL DEFAULT '[]',
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
INSERT OR IGNORE INTO creator_profile(id) VALUES(1);
CREATE TABLE IF NOT EXISTS topic_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    content_item_id INTEGER NOT NULL UNIQUE REFERENCES content_items(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    suggested_angle TEXT NOT NULL,
    score INTEGER NOT NULL CHECK (score >= 0 AND score <= 100),
    score_breakdown_json TEXT NOT NULL,
    rationale TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'suggested',
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_topics_score ON topic_candidates(score DESC, created_at DESC);
CREATE TABLE IF NOT EXISTS topic_evidence (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_candidate_id INTEGER NOT NULL REFERENCES topic_candidates(id) ON DELETE CASCADE,
    content_item_id INTEGER NOT NULL REFERENCES content_items(id) ON DELETE CASCADE,
    UNIQUE(topic_candidate_id, content_item_id)
);
CREATE TABLE IF NOT EXISTS creator_articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    source_url TEXT NOT NULL DEFAULT '',
    platform TEXT NOT NULL DEFAULT '',
    content_text TEXT NOT NULL,
    content_hash TEXT NOT NULL UNIQUE,
    character_count INTEGER NOT NULL,
    imported_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_creator_articles_imported ON creator_articles(imported_at DESC);
CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER NOT NULL REFERENCES topic_candidates(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    body_markdown TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    status TEXT NOT NULL DEFAULT 'draft'
);
CREATE INDEX IF NOT EXISTS idx_drafts_created ON drafts(created_at DESC);
CREATE TABLE IF NOT EXISTS draft_variants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id INTEGER NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    platform TEXT NOT NULL,
    body_markdown TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_variants_draft ON draft_variants(draft_id, created_at DESC);
CREATE TABLE IF NOT EXISTS draft_revisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id INTEGER NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    body_markdown TEXT NOT NULL,
    saved_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_revisions_draft ON draft_revisions(draft_id, saved_at DESC);
CREATE TABLE IF NOT EXISTS creator_analytics (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    account_label TEXT NOT NULL DEFAULT '',
    published_date TEXT NOT NULL,
    post_id TEXT NOT NULL DEFAULT '',
    post_title TEXT NOT NULL DEFAULT '',
    metric_name TEXT NOT NULL,
    metric_value REAL NOT NULL CHECK(metric_value >= 0),
    metric_unit TEXT NOT NULL,
    source TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    record_hash TEXT NOT NULL UNIQUE,
    imported_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_creator_analytics_date
    ON creator_analytics(platform, published_date DESC, metric_name);
CREATE INDEX IF NOT EXISTS idx_creator_analytics_account
    ON creator_analytics(platform, account_label, published_date DESC);
CREATE TABLE IF NOT EXISTS calendar_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    scheduled_at TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'planned'
        CHECK (status IN ('planned','ready','published','cancelled')),
    notes TEXT NOT NULL DEFAULT '',
    topic_id INTEGER REFERENCES topic_candidates(id) ON DELETE SET NULL,
    draft_id INTEGER REFERENCES drafts(id) ON DELETE SET NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_calendar_schedule ON calendar_entries(scheduled_at,status);
CREATE TABLE IF NOT EXISTS research_analyses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic_id INTEGER NOT NULL REFERENCES topic_candidates(id) ON DELETE CASCADE,
    model TEXT NOT NULL DEFAULT '',
    source_observation_count INTEGER NOT NULL DEFAULT 0,
    claim_count INTEGER NOT NULL DEFAULT 0,
    result_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_research_analyses_topic
    ON research_analyses(topic_id,created_at DESC,id DESC);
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
        # Lightweight additive migration for databases created before evidence-linked drafts.
        with self.connection() as conn:
            columns = {row["name"] for row in conn.execute("PRAGMA table_info(drafts)")}
            if "research_analysis_id" not in columns:
                conn.execute(
                    "ALTER TABLE drafts ADD COLUMN research_analysis_id "
                    "INTEGER REFERENCES research_analyses(id) ON DELETE SET NULL"
                )
            profile_columns = {row["name"] for row in conn.execute("PRAGMA table_info(creator_profile)")}
            for name, ddl in (
                ("track_key", "TEXT NOT NULL DEFAULT ''"),
                ("primary_platform", "TEXT NOT NULL DEFAULT ''"),
                ("goals_json", "TEXT NOT NULL DEFAULT '[]'"),
                ("platforms_json", "TEXT NOT NULL DEFAULT '[]'"),
            ):
                if name not in profile_columns:
                    conn.execute(f"ALTER TABLE creator_profile ADD COLUMN {name} {ddl}")

            # Phase 2：来源健康度指标（增量迁移，老库逐列补齐，不删除已有数据）。
            source_columns = {row["name"] for row in conn.execute("PRAGMA table_info(sources)")}
            health_columns = (
                ("source_type", "TEXT NOT NULL DEFAULT 'rss'"),
                ("base_url", "TEXT"),
                ("last_success_at", "TEXT"),
                ("consecutive_failures", "INTEGER NOT NULL DEFAULT 0"),
                ("last_http_status", "INTEGER"),
                ("last_latency_ms", "INTEGER"),
                ("total_fetches", "INTEGER NOT NULL DEFAULT 0"),
                ("total_failures", "INTEGER NOT NULL DEFAULT 0"),
                ("last_error_kind", "TEXT"),
            )
            for name, ddl in health_columns:
                if name not in source_columns:
                    conn.execute(f"ALTER TABLE sources ADD COLUMN {name} {ddl}")

            # Phase 2：内容条目来源标记（手动导入 / 抓取），老库默认 feed。
            item_columns = {row["name"] for row in conn.execute("PRAGMA table_info(content_items)")}
            if "provenance" not in item_columns:
                conn.execute(
                    "ALTER TABLE content_items ADD COLUMN provenance TEXT NOT NULL DEFAULT 'feed'"
                )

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

    def add_source(self, name: str, url: str, kind: str = "rss",
                   source_type: str | None = None, base_url: str | None = None) -> dict:
        stype = source_type or kind
        if stype not in {"rss", "rsshub", "manual"}:
            raise ValueError("source_type 必须是 rss / rsshub / manual")
        with self.connection() as conn:
            try:
                cur = conn.execute(
                    "INSERT INTO sources(name,url,kind,source_type,base_url) VALUES(?,?,?,?,?)",
                    (name.strip(), url.strip(), kind, stype, base_url),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("A source with this URL already exists") from exc
            row = conn.execute("SELECT * FROM sources WHERE id=?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def record_source_success(self, source_id: int, *, fetched_at: str,
                             http_status: int | None, latency_ms: int | None) -> None:
        with self.connection() as conn:
            conn.execute(
                """UPDATE sources SET
                   last_fetched_at=?, last_success_at=?, consecutive_failures=0,
                   last_http_status=?, last_latency_ms=?,
                   total_fetches=total_fetches+1, last_error=NULL, last_error_kind=NULL
                   WHERE id=?""",
                (fetched_at, fetched_at, http_status, latency_ms, source_id),
            )

    def record_source_failure(self, source_id: int, *, fetched_at: str,
                             http_status: int | None, latency_ms: int | None,
                             error_kind: str, error: str | None) -> None:
        with self.connection() as conn:
            conn.execute(
                """UPDATE sources SET
                   last_fetched_at=?, consecutive_failures=consecutive_failures+1,
                   last_http_status=?, last_latency_ms=?,
                   total_fetches=total_fetches+1, total_failures=total_failures+1,
                   last_error=?, last_error_kind=? WHERE id=?""",
                (fetched_at, http_status, latency_ms, error, error_kind, source_id),
            )

    def list_sources(self, include_internal: bool = False) -> list[dict]:
        where = "" if include_internal else " WHERE kind <> 'manual'"
        with self.connection() as conn:
            return [dict(r) for r in conn.execute(
                "SELECT * FROM sources" + where + " ORDER BY id DESC"
            )]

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
        """Persist canonical content once while retaining each feed's provenance."""
        inserted = 0
        with self.connection() as conn:
            for item in items:
                values = (
                    item["title"], item["url"], item["canonical_url"],
                    item.get("summary", ""), item.get("author", ""),
                    item.get("published_at"), item["fetched_at"], item["content_hash"],
                )
                cur = conn.execute(
                    """INSERT OR IGNORE INTO content_items
                       (source_id,title,url,canonical_url,summary,author,published_at,
                        fetched_at,content_hash)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (source_id, *values),
                )
                inserted += cur.rowcount
                stored = conn.execute(
                    "SELECT id,source_id FROM content_items WHERE canonical_url=?",
                    (item["canonical_url"],),
                ).fetchone()
                if stored is None:
                    continue
                conn.execute(
                    """INSERT INTO content_item_sources
                       (content_item_id,source_id,title,url,summary,author,published_at,
                        fetched_at,content_hash)
                       VALUES(?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(content_item_id,source_id) DO UPDATE SET
                         title=excluded.title, url=excluded.url, summary=excluded.summary,
                         author=excluded.author,
                         published_at=COALESCE(excluded.published_at,
                                                content_item_sources.published_at),
                         fetched_at=excluded.fetched_at, content_hash=excluded.content_hash""",
                    (stored["id"], source_id, *values[:2], *values[3:]),
                )
                if stored["source_id"] == source_id:
                    conn.execute(
                        """UPDATE content_items SET title=?,url=?,summary=?,author=?,
                           published_at=COALESCE(?,published_at),fetched_at=?,content_hash=?
                           WHERE id=?""",
                        (item["title"], item["url"], item.get("summary", ""),
                         item.get("author", ""), item.get("published_at"),
                         item["fetched_at"], item["content_hash"], stored["id"]),
                    )
        return inserted

    def get_or_create_manual_import_source(self) -> dict:
        """内部人工导入源（source_type=manual，不参与抓取）。"""
        with self.connection() as conn:
            row = conn.execute(
                "SELECT id FROM sources WHERE url=?", ("manual://import",),
            ).fetchone()
            if row is None:
                cur = conn.execute(
                    """INSERT INTO sources(name,url,kind,source_type,enabled)
                       VALUES(?,?,?,?,0)""",
                    ("人工导入（手动提交）", "manual://import", "manual", "manual"),
                )
                source_id = cur.lastrowid
            else:
                source_id = int(row["id"])
            return dict(conn.execute("SELECT * FROM sources WHERE id=?",
                                     (source_id,)).fetchone())

    def import_manual_items(self, items: list[dict]) -> dict:
        """写入手动导入条目；按规范化 URL 去重，provenance=manual_import。

        ``items`` 已通过 URL 校验（http/https）。返回 imported / duplicated /
        每条记录的内部 item_id（用于选题候选）。
        """
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        source = self.get_or_create_manual_import_source()
        source_id = int(source["id"])
        imported: list[dict] = []
        duplicated: list[dict] = []
        with self.connection() as conn:
            for item in items:
                canonical = item["canonical_url"]
                existing = conn.execute(
                    "SELECT id FROM content_items WHERE canonical_url=?", (canonical,),
                ).fetchone()
                if existing is not None:
                    duplicated.append({"url": canonical, "item_id": int(existing["id"])})
                    continue
                cur = conn.execute(
                    """INSERT INTO content_items
                       (source_id,title,url,canonical_url,summary,author,published_at,
                        fetched_at,content_hash,provenance)
                       VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (source_id, item["title"], item["url"], canonical,
                     item.get("summary", ""), item.get("author", ""),
                     item.get("published_at"), now, item["content_hash"], "manual_import"),
                )
                item_id = int(cur.lastrowid)
                conn.execute(
                    """INSERT INTO content_item_sources
                       (content_item_id,source_id,title,url,summary,author,published_at,
                        fetched_at,content_hash)
                       VALUES(?,?,?,?,?,?,?,?,?)""",
                    (item_id, source_id, item["title"], item["url"],
                     item.get("summary", ""), item.get("author", ""),
                     item.get("published_at"), now, item["content_hash"]),
                )
                imported.append({"url": canonical, "item_id": item_id})
        return {"imported": imported, "duplicated": duplicated}

    def list_items(self, limit: int = 50, offset: int = 0,
                   query: str | None = None, source_id: int | None = None) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        offset = max(0, int(offset))
        with self.connection() as conn:
            base = """SELECT i.*, s.name AS source_name,
                         (SELECT group_concat(cis.source_id)
                          FROM content_item_sources cis
                          WHERE cis.content_item_id=i.id) AS _source_ids
                      FROM content_items i JOIN sources s ON s.id=i.source_id"""
            clauses, params = [], []
            if query:
                needle = "%" + query.strip()[:100] + "%"
                clauses.append("(i.title LIKE ? OR i.summary LIKE ?)")
                params.extend([needle, needle])
            if source_id is not None:
                clauses.append("i.source_id=?")
                params.append(int(source_id))
            where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
            rows = conn.execute(
                base + where + """ ORDER BY COALESCE(i.published_at, i.fetched_at) DESC, i.id DESC
                           LIMIT ? OFFSET ?""",
                (*params, limit, offset),
            )
            result = []
            for row in rows:
                item = dict(row)
                raw_ids = item.pop("_source_ids") or str(item["source_id"])
                item["source_ids"] = sorted({int(value) for value in raw_ids.split(",") if value})
                item["source_count"] = len(item["source_ids"])
                result.append(item)
            return result


    def dashboard_summary(self) -> dict:
        with self.connection() as conn:
            sources = conn.execute(
                "SELECT COUNT(*) AS total, SUM(CASE WHEN enabled=1 THEN 1 ELSE 0 END) AS enabled FROM sources"
            ).fetchone()
            items = conn.execute("SELECT COUNT(*) AS total, MAX(fetched_at) AS latest FROM content_items").fetchone()
            articles = conn.execute("SELECT COUNT(*) AS total FROM creator_articles").fetchone()
            drafts = conn.execute("SELECT COUNT(*) AS total FROM drafts").fetchone()
            topic_rows = conn.execute(
                "SELECT status, COUNT(*) AS count FROM topic_candidates GROUP BY status"
            ).fetchall()
            topic_counts = {row["status"]: row["count"] for row in topic_rows}
            return {
                "sources_total": sources["total"] or 0,
                "sources_enabled": sources["enabled"] or 0,
                "items_total": items["total"] or 0,
                "latest_item_fetched_at": items["latest"],
                "articles_imported": articles["total"] or 0,
                "drafts_saved": drafts["total"] or 0,
                "topics_by_status": topic_counts,
            }

    def get_profile(self) -> dict:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM creator_profile WHERE id=1").fetchone()
            result = dict(row)
            result["keywords"] = json.loads(result.pop("keywords_json"))
            result["excluded_keywords"] = json.loads(result.pop("excluded_keywords_json"))
            result["goals"] = json.loads(result.pop("goals_json", "[]") or "[]")
            result["platforms"] = json.loads(result.pop("platforms_json", "[]") or "[]")
            result.setdefault("track_key", "")
            result.setdefault("primary_platform", "")
            return result

    def update_profile(self, profile: dict) -> dict:
        current = self.get_profile()
        known = {"niche", "audience", "tone", "keywords", "excluded_keywords",
                 "track_key", "primary_platform", "goals", "platforms"}
        if not isinstance(profile, dict):
            raise ValueError("Profile must be an object")
        merged = {**current, **{k: v for k, v in profile.items() if k in known}}
        for field in ("niche", "audience", "tone", "track_key", "primary_platform"):
            if not isinstance(merged.get(field), str):
                raise ValueError(f"{field} must be a string")
            merged[field] = merged[field].strip()[:500 if field in {"niche", "audience", "tone"} else 80]
        for field in ("keywords", "excluded_keywords", "goals", "platforms"):
            values = merged.get(field, [])
            if not isinstance(values, list) or any(not isinstance(v, str) for v in values):
                raise ValueError(f"{field} must be a list of strings")
            merged[field] = list(dict.fromkeys(v.strip()[:80] for v in values if v.strip()))[:50]
        with self.connection() as conn:
            conn.execute(
                """UPDATE creator_profile SET niche=?, audience=?, tone=?,
                   keywords_json=?, excluded_keywords_json=?,
                   track_key=?, primary_platform=?, goals_json=?, platforms_json=?,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=1""",
                (merged["niche"], merged["audience"], merged["tone"],
                 json.dumps(merged["keywords"], ensure_ascii=False),
                 json.dumps(merged["excluded_keywords"], ensure_ascii=False),
                 merged["track_key"], merged["primary_platform"],
                 json.dumps(merged["goals"], ensure_ascii=False),
                 json.dumps(merged["platforms"], ensure_ascii=False)),
            )
        return self.get_profile()

    def save_topic_candidates(self, candidates: list[dict]) -> int:
        inserted = 0
        with self.connection() as conn:
            for item in candidates:
                cur = conn.execute(
                    """INSERT OR IGNORE INTO topic_candidates
                       (content_item_id,title,suggested_angle,score,
                        score_breakdown_json,rationale)
                       VALUES(?,?,?,?,?,?)""",
                    (item["content_item_id"], item["title"], item["suggested_angle"],
                     item["score"], json.dumps(item["score_breakdown"], ensure_ascii=False),
                     item["rationale"]),
                )
                inserted += cur.rowcount
                row = conn.execute(
                    "SELECT id FROM topic_candidates WHERE content_item_id=?",
                    (item["content_item_id"],),
                ).fetchone()
                if row:
                    evidence_ids = set(item.get("evidence_item_ids", []))
                    evidence_ids.add(item["content_item_id"])
                    for content_item_id in evidence_ids:
                        conn.execute(
                            """INSERT OR IGNORE INTO topic_evidence
                               (topic_candidate_id,content_item_id) VALUES(?,?)""",
                            (row["id"], content_item_id),
                        )
        return inserted

    def list_topics(self, limit: int = 50, status: str | None = None) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        if status is not None and status not in {"suggested", "saved", "in_progress", "done", "dismissed"}:
            raise ValueError("Unsupported topic status filter")
        with self.connection() as conn:
            query = """SELECT t.*, i.url AS source_url, i.published_at,
                          s.name AS source_name,
                          (SELECT COUNT(*) FROM topic_evidence e
                           WHERE e.topic_candidate_id=t.id) AS evidence_count,
                          (SELECT COUNT(DISTINCT cis.source_id)
                           FROM topic_evidence e
                           JOIN content_item_sources cis ON cis.content_item_id=e.content_item_id
                           WHERE e.topic_candidate_id=t.id) AS evidence_source_count,
                          (SELECT group_concat(DISTINCT es.name)
                           FROM topic_evidence e
                           JOIN content_item_sources cis ON cis.content_item_id=e.content_item_id
                           JOIN sources es ON es.id=cis.source_id
                           WHERE e.topic_candidate_id=t.id) AS evidence_sources
                   FROM topic_candidates t
                   JOIN content_items i ON i.id=t.content_item_id
                   JOIN sources s ON s.id=i.source_id"""
            if status:
                query += " WHERE t.status=?"
                rows = conn.execute(query + " ORDER BY t.score DESC, t.created_at DESC LIMIT ?",
                                    (status, limit))
            else:
                rows = conn.execute(query + " ORDER BY t.score DESC, t.created_at DESC LIMIT ?",
                                    (limit,))
            result = []
            for row in rows:
                item = dict(row)
                item["score_breakdown"] = json.loads(item.pop("score_breakdown_json"))
                result.append(item)
            return result

    def save_creator_articles(self, articles: list[dict]) -> int:
        inserted = 0
        with self.connection() as conn:
            for article in articles:
                cur = conn.execute(
                    """INSERT OR IGNORE INTO creator_articles
                       (title,source_url,platform,content_text,content_hash,character_count)
                       VALUES(?,?,?,?,?,?)""",
                    (article["title"], article.get("source_url", ""),
                     article.get("platform", ""), article["content_text"],
                     article["content_hash"], article["character_count"]),
                )
                inserted += cur.rowcount
        return inserted

    def list_creator_articles(self, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 500))
        with self.connection() as conn:
            rows = conn.execute(
                """SELECT id,title,source_url,platform,character_count,imported_at
                   FROM creator_articles ORDER BY imported_at DESC,id DESC LIMIT ?""",
                (limit,),
            )
            return [dict(row) for row in rows]

    def get_creator_article_texts(self, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 500))
        with self.connection() as conn:
            rows = conn.execute(
                """SELECT title,platform,content_text,character_count
                   FROM creator_articles ORDER BY imported_at DESC,id DESC LIMIT ?""",
                (limit,),
            )
            return [dict(row) for row in rows]

    def create_manual_topic(self, title: str, notes: str = "",
                            suggested_angle: str = "") -> dict:
        """Create a user-authored topic from the Quick Create form.

        Manual ideas reuse the regular topic/evidence tables so every existing
        writer, brief, draft and calendar flow works unchanged.  They live on a
        disabled internal source (kind=manual) which feed sync always skips.
        """
        clean_title = re.sub(r"\s+", " ", str(title or "")).strip()[:180]
        if len(clean_title) < 2:
            raise ValueError("Topic title is required")
        clean_notes = str(notes or "").strip()[:6000]
        clean_angle = str(suggested_angle or "").strip()[:1000] or "来自「快速创作」：把想法和素材整理成可发布的完整内容包。"
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        manual_url = f"manual://idea/{uuid.uuid4().hex[:12]}"
        content_hash = hashlib.sha256((clean_title + "\n" + clean_notes).encode("utf-8")).hexdigest()
        with self.connection() as conn:
            source = conn.execute(
                "SELECT id FROM sources WHERE url=?", ("manual://ideas",),
            ).fetchone()
            if source is None:
                cur = conn.execute(
                    """INSERT INTO sources(name,url,kind,enabled) VALUES(?,?,?,0)""",
                    ("我的灵感（手动输入）", "manual://ideas", "manual"),
                )
                source_id = cur.lastrowid
            else:
                source_id = int(source["id"])
            item = conn.execute(
                """INSERT INTO content_items
                   (source_id,title,url,canonical_url,summary,author,published_at,fetched_at,content_hash)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (source_id, clean_title, manual_url, manual_url, clean_notes,
                 "我的灵感", now, now, content_hash),
            )
            item_id = item.lastrowid
            conn.execute(
                """INSERT INTO content_item_sources
                   (content_item_id,source_id,title,url,summary,author,published_at,fetched_at,content_hash)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (item_id, source_id, clean_title, manual_url, clean_notes,
                 "我的灵感", now, now, content_hash),
            )
            breakdown = {
                "relevance": 0, "freshness": 0, "source_evidence": 60,
                "source_count": 1, "evidence_count": 1,
                "matched_keywords": [], "manual": True,
            }
            topic = conn.execute(
                """INSERT INTO topic_candidates
                   (content_item_id,title,suggested_angle,score,score_breakdown_json,rationale,status)
                   VALUES(?,?,?,?,?,?,?)""",
                (item_id, clean_title, clean_angle, 60,
                 json.dumps(breakdown, ensure_ascii=False),
                 "来自「快速创作」手动输入，不是热点抓取结果。", "in_progress"),
            )
            topic_id = topic.lastrowid
            conn.execute(
                "INSERT INTO topic_evidence(topic_candidate_id,content_item_id) VALUES(?,?)",
                (topic_id, item_id),
            )
        detail = self.get_topic_detail(int(topic_id))
        if detail is None:  # pragma: no cover - defensive, row was just inserted
            raise RuntimeError("Manual topic could not be loaded")
        return detail

    def get_topic_detail(self, topic_id: int) -> dict | None:
        with self.connection() as conn:
            row = conn.execute(
                """SELECT t.*, i.url AS source_url, i.published_at,
                          s.name AS source_name,
                          (SELECT COUNT(DISTINCT e.content_item_id)
                           FROM topic_evidence e WHERE e.topic_candidate_id=t.id) AS evidence_count,
                          (SELECT COUNT(DISTINCT cis.source_id)
                           FROM topic_evidence e
                           JOIN content_item_sources cis ON cis.content_item_id=e.content_item_id
                           WHERE e.topic_candidate_id=t.id) AS evidence_source_count
                   FROM topic_candidates t
                   JOIN content_items i ON i.id=t.content_item_id
                   JOIN sources s ON s.id=i.source_id
                   WHERE t.id=?""", (topic_id,)
            ).fetchone()
            if not row:
                return None
            topic = dict(row)
            topic["score_breakdown"] = json.loads(topic.pop("score_breakdown_json"))
            evidence = conn.execute(
                """SELECT i.id, cis.title, cis.url, cis.summary, cis.author,
                          cis.published_at, cis.fetched_at, s.name AS source_name,
                          cis.source_id
                   FROM topic_evidence e
                   JOIN content_items i ON i.id=e.content_item_id
                   JOIN content_item_sources cis ON cis.content_item_id=i.id
                   JOIN sources s ON s.id=cis.source_id
                   WHERE e.topic_candidate_id=?
                   ORDER BY COALESCE(cis.published_at, cis.fetched_at) DESC,
                            cis.source_id""",
                (topic_id,),
            ).fetchall()
            topic["evidence"] = [dict(item) for item in evidence]
            return topic

    def save_draft(self, topic_id: int, title: str, body_markdown: str, model: str,
                   research_analysis_id: int | None = None) -> dict:
        with self.connection() as conn:
            if research_analysis_id is not None:
                evidence = conn.execute(
                    "SELECT topic_id FROM research_analyses WHERE id=?",
                    (int(research_analysis_id),),
                ).fetchone()
                if evidence is None or int(evidence["topic_id"]) != int(topic_id):
                    raise ValueError("Research analysis must belong to the same topic as the draft")
            cur = conn.execute(
                """INSERT INTO drafts
                   (topic_id,title,body_markdown,model,research_analysis_id)
                   VALUES(?,?,?,?,?)""",
                (topic_id, title[:300], body_markdown, model[:160], research_analysis_id),
            )
            row = conn.execute("SELECT * FROM drafts WHERE id=?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def list_drafts(self, limit: int = 50) -> list[dict]:
        limit = max(1, min(int(limit), 200))
        with self.connection() as conn:
            rows = conn.execute(
                """SELECT id,topic_id,title,model,created_at,status
                   FROM drafts ORDER BY created_at DESC,id DESC LIMIT ?""", (limit,)
            )
            return [dict(row) for row in rows]

    def get_draft(self, draft_id: int) -> dict | None:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
            return dict(row) if row else None

    def save_draft_variant(self, draft_id: int, platform: str,
                           body_markdown: str, model: str) -> dict:
        with self.connection() as conn:
            cur = conn.execute(
                """INSERT INTO draft_variants(draft_id,platform,body_markdown,model)
                   VALUES(?,?,?,?)""",
                (draft_id, platform[:50], body_markdown, model[:160]),
            )
            row = conn.execute("SELECT * FROM draft_variants WHERE id=?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def list_draft_variants(self, draft_id: int) -> list[dict]:
        with self.connection() as conn:
            rows = conn.execute(
                """SELECT * FROM draft_variants WHERE draft_id=?
                   ORDER BY created_at DESC,id DESC""", (draft_id,)
            )
            return [dict(row) for row in rows]

    def update_draft(self, draft_id: int, title: str, body_markdown: str) -> dict | None:
        title = title.strip()[:300]
        if not title:
            raise ValueError("Draft title is required")
        if not isinstance(body_markdown, str) or not body_markdown.strip():
            raise ValueError("Draft body is required")
        if len(body_markdown) > 500_000:
            raise ValueError("Draft body exceeds the 500,000 character limit")
        with self.connection() as conn:
            current = conn.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
            if not current:
                return None
            conn.execute(
                "INSERT INTO draft_revisions(draft_id,title,body_markdown) VALUES(?,?,?)",
                (draft_id, current["title"], current["body_markdown"]),
            )
            conn.execute(
                "UPDATE drafts SET title=?, body_markdown=? WHERE id=?",
                (title, body_markdown, draft_id),
            )
            row = conn.execute("SELECT * FROM drafts WHERE id=?", (draft_id,)).fetchone()
            return dict(row)

    def list_draft_revisions(self, draft_id: int) -> list[dict]:
        with self.connection() as conn:
            rows = conn.execute(
                """SELECT id,draft_id,title,saved_at FROM draft_revisions
                   WHERE draft_id=? ORDER BY saved_at DESC,id DESC""", (draft_id,)
            )
            return [dict(row) for row in rows]

    def get_draft_variant(self, variant_id: int) -> dict | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM draft_variants WHERE id=?", (variant_id,)
            ).fetchone()
            return dict(row) if row else None

    def update_topic_status(self, topic_id: int, status: str) -> dict | None:
        allowed = {"suggested", "saved", "in_progress", "done", "dismissed"}
        if status not in allowed:
            raise ValueError("Unsupported topic status")
        with self.connection() as conn:
            cur = conn.execute("UPDATE topic_candidates SET status=? WHERE id=?",
                               (status, topic_id))
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM topic_candidates WHERE id=?",
                               (topic_id,)).fetchone()
            return dict(row)

    def set_source_enabled(self, source_id: int, enabled: bool) -> dict | None:
        with self.connection() as conn:
            cur = conn.execute("UPDATE sources SET enabled=? WHERE id=?",
                               (1 if enabled else 0, source_id))
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM sources WHERE id=?", (source_id,)).fetchone()
            return dict(row)

    def import_creator_analytics(self, records: list[dict]) -> dict:
        inserted = 0
        with self.connection() as conn:
            for record in records:
                cur = conn.execute(
                    """INSERT OR IGNORE INTO creator_analytics
                       (platform,account_label,published_date,post_id,post_title,
                        metric_name,metric_value,metric_unit,source,notes,record_hash)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (record["platform"], record["account_label"], record["published_date"],
                     record["post_id"], record["post_title"], record["metric_name"],
                     record["metric_value"], record["metric_unit"], record["source"],
                     record["notes"], record["record_hash"]),
                )
                inserted += cur.rowcount
            total = conn.execute("SELECT COUNT(*) FROM creator_analytics").fetchone()[0]
        return {"received": len(records), "inserted": inserted,
                "duplicates": len(records) - inserted, "total_records": total}

    def list_creator_analytics(self, *, platform: str | None = None,
                               account_label: str | None = None,
                               start_date: str | None = None,
                               end_date: str | None = None,
                               limit: int = 200) -> list[dict]:
        limit = max(1, min(int(limit), 1000))
        clauses, params = [], []
        for field, value in (("platform", platform), ("account_label", account_label),
                             ("published_date >= ", start_date), ("published_date <= ", end_date)):
            if value is not None:
                if field.endswith(" "):
                    clauses.append(field + "?")
                else:
                    clauses.append(field + "=?")
                params.append(value)
        query = "SELECT * FROM creator_analytics"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY published_date DESC,id DESC LIMIT ?"
        params.append(limit)
        with self.connection() as conn:
            return [dict(row) for row in conn.execute(query, params)]

    @staticmethod
    def _normalize_calendar_entry(values: dict) -> dict:
        title = values.get("title", "")
        if not isinstance(title, str) or not title.strip():
            raise ValueError("title is required")
        title = title.strip()[:300]

        scheduled_at = values.get("scheduled_at", "")
        if not isinstance(scheduled_at, str) or not scheduled_at.strip():
            raise ValueError("scheduled_at is required")
        try:
            parsed = datetime.fromisoformat(scheduled_at.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("scheduled_at must be a valid ISO 8601 datetime") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("scheduled_at must include a timezone offset")
        scheduled_at = parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

        platform = values.get("platform", "")
        if not isinstance(platform, str):
            raise ValueError("platform must be a string")
        platform = platform.strip().lower()
        if platform not in {"", "wechat", "xiaohongshu", "douyin", "weibo", "baijiahao", "zhihu", "toutiao"}:
            raise ValueError("Unsupported calendar platform")

        status = values.get("status", "planned")
        if not isinstance(status, str) or status not in {"planned", "ready", "published", "cancelled"}:
            raise ValueError("status must be planned, ready, published or cancelled")

        notes = values.get("notes", "")
        if not isinstance(notes, str):
            raise ValueError("notes must be a string")
        notes = notes.strip()[:3000]

        related = {}
        for field in ("topic_id", "draft_id"):
            value = values.get(field)
            if value in (None, ""):
                related[field] = None
            else:
                try:
                    related[field] = int(value)
                except (TypeError, ValueError) as exc:
                    raise ValueError(field + " must be an integer") from exc
                if related[field] <= 0:
                    raise ValueError(field + " must be a positive integer")
        return {
            "title": title, "scheduled_at": scheduled_at, "platform": platform,
            "status": status, "notes": notes,
            "topic_id": related["topic_id"], "draft_id": related["draft_id"],
        }

    def create_calendar_entry(self, values: dict) -> dict:
        normalized = self._normalize_calendar_entry(values)
        with self.connection() as conn:
            try:
                cur = conn.execute(
                    """INSERT INTO calendar_entries
                       (title,scheduled_at,platform,status,notes,topic_id,draft_id)
                       VALUES(?,?,?,?,?,?,?)""",
                    tuple(normalized[field] for field in (
                        "title", "scheduled_at", "platform", "status", "notes", "topic_id", "draft_id"
                    )),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("Linked topic_id or draft_id does not exist") from exc
            row = conn.execute("SELECT * FROM calendar_entries WHERE id=?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def list_calendar_entries(self, *, start_date: str | None = None,
                              end_date: str | None = None,
                              platform: str | None = None,
                              status: str | None = None,
                              limit: int = 300) -> list[dict]:
        limit = max(1, min(int(limit), 1000))
        clauses, params = [], []
        for field, value in (("start_date", start_date), ("end_date", end_date),
                             ("platform", platform), ("status", status)):
            if value is None:
                continue
            if field == "start_date":
                clauses.append("substr(scheduled_at,1,10)>=?")
            elif field == "end_date":
                clauses.append("substr(scheduled_at,1,10)<=?")
            else:
                clauses.append(field + "=?")
            params.append(value)
        query = "SELECT * FROM calendar_entries"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY scheduled_at ASC,id ASC LIMIT ?"
        params.append(limit)
        with self.connection() as conn:
            return [dict(row) for row in conn.execute(query, params)]

    def update_calendar_entry(self, entry_id: int, values: dict) -> dict | None:
        allowed = {"title", "scheduled_at", "platform", "status", "notes", "topic_id", "draft_id"}
        if not isinstance(values, dict) or not values or set(values) - allowed:
            raise ValueError("Provide one or more supported calendar fields")
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM calendar_entries WHERE id=?", (entry_id,)).fetchone()
            if row is None:
                return None
            merged = {**dict(row), **values}
            normalized = self._normalize_calendar_entry(merged)
            try:
                conn.execute(
                    """UPDATE calendar_entries SET title=?,scheduled_at=?,platform=?,status=?,
                       notes=?,topic_id=?,draft_id=?,updated_at=? WHERE id=?""",
                    tuple(normalized[field] for field in (
                        "title", "scheduled_at", "platform", "status", "notes", "topic_id", "draft_id"
                    )) + (datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), entry_id),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("Linked topic_id or draft_id does not exist") from exc
            updated = conn.execute("SELECT * FROM calendar_entries WHERE id=?", (entry_id,)).fetchone()
            return dict(updated)

    def delete_calendar_entry(self, entry_id: int) -> bool:
        with self.connection() as conn:
            cur = conn.execute("DELETE FROM calendar_entries WHERE id=?", (entry_id,))
            return cur.rowcount > 0

    def save_research_analysis(self, topic_id: int, model: str, result: dict) -> dict:
        if not isinstance(result, dict):
            raise ValueError("Research analysis result must be an object")
        claims = result.get("claims", [])
        source_count = result.get("source_observation_count", 0)
        if not isinstance(claims, list):
            raise ValueError("Research analysis claims must be a list")
        try:
            source_count = max(0, int(source_count))
        except (TypeError, ValueError) as exc:
            raise ValueError("Research analysis source count must be an integer") from exc
        serialized = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        if len(serialized.encode("utf-8")) > 2 * 1024 * 1024:
            raise ValueError("Research analysis exceeds the 2 MiB storage limit")
        with self.connection() as conn:
            try:
                cur = conn.execute(
                    """INSERT INTO research_analyses
                       (topic_id,model,source_observation_count,claim_count,result_json)
                       VALUES(?,?,?,?,?)""",
                    (int(topic_id), str(model or "")[:160], source_count, len(claims), serialized),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("Topic does not exist") from exc
            row = conn.execute(
                "SELECT id,topic_id,model,source_observation_count,claim_count,created_at "
                "FROM research_analyses WHERE id=?",
                (cur.lastrowid,),
            ).fetchone()
            return dict(row)

    def list_research_analyses(self, topic_id: int, limit: int = 20) -> list[dict]:
        limit = max(1, min(int(limit), 100))
        with self.connection() as conn:
            rows = conn.execute(
                """SELECT id,topic_id,model,source_observation_count,claim_count,created_at
                   FROM research_analyses WHERE topic_id=?
                   ORDER BY created_at DESC,id DESC LIMIT ?""",
                (int(topic_id), limit),
            )
            return [dict(row) for row in rows]

    def get_research_analysis(self, analysis_id: int) -> dict | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM research_analyses WHERE id=?", (int(analysis_id),)
            ).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["analysis"] = json.loads(result.pop("result_json"))
            return result

    def export_creator_articles(self, limit: int = 500) -> list[dict]:
        limit = max(1, min(int(limit), 100))
        with self.connection() as conn:
            rows = conn.execute(
                """SELECT id,title,source_url,platform,content_text,content_hash,
                          character_count,imported_at
                   FROM creator_articles ORDER BY imported_at DESC,id DESC LIMIT ?""",
                (limit,),
            )
            return [dict(row) for row in rows]

    # ---------- v0.4: 工作台增强查询 ----------
    def get_item(self, item_id: int) -> dict | None:
        with self.connection() as conn:
            row = conn.execute(
                """SELECT i.*, s.name AS source_name FROM content_items i
                   JOIN sources s ON s.id=i.source_id WHERE i.id=?""",
                (int(item_id),),
            ).fetchone()
            if row is None:
                return None
            item = dict(row)
            extra = conn.execute(
                "SELECT source_id FROM content_item_sources WHERE content_item_id=?",
                (int(item_id),),
            ).fetchall()
            ids = sorted({int(r["source_id"]) for r in extra} | {int(item["source_id"])})
            item["source_ids"] = ids
            item["source_count"] = len(ids)
            return item

    def count_items(self, query: str | None = None, source_id: int | None = None) -> int:
        with self.connection() as conn:
            sql = "SELECT COUNT(*) AS c FROM content_items i"
            clauses, params = [], []
            if source_id is not None:
                clauses.append("i.source_id=?")
                params.append(int(source_id))
            if query:
                needle = "%" + query.strip()[:100] + "%"
                clauses.append("(i.title LIKE ? OR i.summary LIKE ?)")
                params.extend([needle, needle])
            if clauses:
                sql += " WHERE " + " AND ".join(clauses)
            return int(conn.execute(sql, params).fetchone()["c"] or 0)

    def items_trend(self, days: int = 14) -> list[dict]:
        from datetime import date, timedelta
        days = max(1, min(int(days), 60))
        today = date.today()
        start = (today - timedelta(days=days - 1)).isoformat()
        with self.connection() as conn:
            rows = conn.execute(
                """SELECT substr(COALESCE(published_at, fetched_at), 1, 10) AS day, COUNT(*) AS count
                   FROM content_items
                   WHERE substr(COALESCE(published_at, fetched_at), 1, 10) >= ?
                   GROUP BY day ORDER BY day""", (start,),
            ).fetchall()
        by_day = {row["day"]: int(row["count"]) for row in rows}
        out = []
        for offset in range(days - 1, -1, -1):
            day = (today - timedelta(days=offset)).isoformat()
            out.append({"date": day, "count": by_day.get(day, 0)})
        return out

    def overview(self) -> dict:
        summary = self.dashboard_summary()
        with self.connection() as conn:
            pending = conn.execute(
                "SELECT COUNT(*) AS c FROM calendar_entries WHERE status IN ('planned','ready')"
            ).fetchone()["c"]
            upcoming = conn.execute(
                """SELECT id,title,platform,scheduled_at,status FROM calendar_entries
                   WHERE status IN ('planned','ready') ORDER BY scheduled_at ASC LIMIT 6"""
            ).fetchall()
            top_sources = conn.execute(
                """SELECT s.id, s.name, COUNT(i.id) AS item_count
                   FROM sources s LEFT JOIN content_items i ON i.source_id=s.id
                   GROUP BY s.id ORDER BY item_count DESC, s.name LIMIT 6"""
            ).fetchall()
            variants = conn.execute("SELECT COUNT(*) AS c FROM draft_variants").fetchone()["c"]
            analyses = conn.execute("SELECT COUNT(*) AS c FROM research_analyses").fetchone()["c"]
        return {
            **summary,
            "variants_total": variants or 0,
            "research_analyses_total": analyses or 0,
            "calendar_pending": pending or 0,
            "upcoming_calendar": [dict(r) for r in upcoming],
            "top_sources": [dict(r) for r in top_sources],
            "trend": self.items_trend(14),
            "recent_items": self.list_items(limit=6),
            "recent_topics": self.list_topics(limit=5),
        }

    def export_backup(self) -> dict:
        tables = [
            "sources", "content_items", "content_item_sources", "creator_profile",
            "creator_articles", "topic_candidates", "topic_evidence", "drafts",
            "draft_variants", "draft_revisions", "creator_analytics",
            "calendar_entries", "research_analyses",
        ]
        data: dict[str, list[dict]] = {}
        with self.connection() as conn:
            for table in tables:
                try:
                    data[table] = [dict(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()]
                except sqlite3.Error:
                    data[table] = []
        return {
            "app": "MediaForge",
            "format_version": 1,
            "exported_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "counts": {name: len(value) for name, value in data.items()},
            "data": data,
        }
