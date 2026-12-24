"""Orchestrate feed synchronization and persistence."""
from __future__ import annotations

from datetime import datetime, timezone
import ipaddress
from urllib.parse import urlsplit

from .feeds import parse_feed
from .sources import fetch_feed
from .storage import Database


def validate_feed_address(url: str) -> str:
    """Validate source URL syntax before saving; DNS/IP checks run again at fetch time."""
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError("Source URL must be an absolute HTTP(S) URL")
    if parts.username or parts.password:
        raise ValueError("Source URL must not contain credentials")
    try:
        port = parts.port
    except ValueError as exc:
        raise ValueError("Source URL contains an invalid port") from exc
    expected_port = 443 if scheme == "https" else 80
    if port is not None and port != expected_port:
        raise ValueError("Only the default HTTP or HTTPS port is allowed")
    host = parts.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        raise ValueError("Localhost feed URLs are blocked")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise ValueError("Private, loopback, link-local and reserved IPs are blocked")
    return url.strip()


class IngestionService:
    def __init__(self, database: Database, fetcher=fetch_feed):
        self.db = database
        self.fetcher = fetcher

    def add_source(self, name: str, url: str) -> dict:
        if not name or not name.strip():
            raise ValueError("Source name is required")
        return self.db.add_source(name.strip()[:160], validate_feed_address(url))

    def sync_source(self, source_id: int) -> dict:
        source = self.db.get_source(source_id)
        if source is None:
            raise KeyError(f"Source {source_id} does not exist")
        if not source["enabled"]:
            raise ValueError("Source is disabled")
        try:
            fetched = self.fetcher(source["url"], etag=source.get("etag"),
                                   last_modified=source.get("last_modified"))
        except Exception as exc:
            failed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            self.db.update_source_fetch(
                source_id, etag=source.get("etag"),
                last_modified=source.get("last_modified"),
                fetched_at=failed_at, error=str(exc)[:500],
            )
            raise
        fetched_at = fetched["fetched_at"]
        if fetched["status"] == 304:
            self.db.update_source_fetch(
                source_id, etag=fetched.get("etag"),
                last_modified=fetched.get("last_modified"),
                fetched_at=fetched_at, error=None,
            )
            return {"source_id": source_id, "status": "not_modified", "inserted": 0}
        items = parse_feed(fetched["body"], source["url"], fetched_at)
        inserted = self.db.save_items(source_id, items)
        self.db.update_source_fetch(
            source_id, etag=fetched.get("etag"),
            last_modified=fetched.get("last_modified"),
            fetched_at=fetched_at, error=None,
        )
        return {"source_id": source_id, "status": "ok",
                "discovered": len(items), "inserted": inserted}

    def sync_all(self) -> list[dict]:
        results = []
        for source in self.db.list_sources():
            if not source["enabled"]:
                continue
            try:
                results.append(self.sync_source(source["id"]))
            except Exception as exc:
                timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                self.db.update_source_fetch(
                    source["id"], etag=source.get("etag"),
                    last_modified=source.get("last_modified"),
                    fetched_at=timestamp, error=str(exc)[:500],
                )
                results.append({"source_id": source["id"], "status": "error",
                                "error": str(exc)[:500]})
        return results
