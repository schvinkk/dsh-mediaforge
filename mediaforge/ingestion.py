"""Orchestrate feed synchronization, health metrics and persistence."""
from __future__ import annotations

import ipaddress
import socket
import ssl
import time
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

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


def validate_rsshub_base_url(base_url: str) -> str:
    """校验 RSSHub 自建实例地址：只允许 http/https，不硬编码任何第三方域名。"""
    parts = urlsplit((base_url or "").strip())
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        raise ValueError("RSSHub 实例地址必须是 http/https 绝对 URL")
    if parts.username or parts.password:
        raise ValueError("实例地址不得包含凭据")
    return base_url.strip().rstrip("/")


def assemble_rsshub_url(base_url: str, route: str) -> str:
    """把用户自建实例 base_url 与路由路径拼接成最终 Feed 地址。"""
    clean_base = validate_rsshub_base_url(base_url)
    clean_route = (route or "").strip()
    if not clean_route:
        raise ValueError("RSSHub 路由路径不能为空")
    if clean_route.startswith("http://") or clean_route.startswith("https://"):
        raise ValueError("路由路径必须是路径形式，不能是完整 URL")
    return urljoin(clean_base + "/", clean_route.lstrip("/"))


def classify_fetch_error(exc: BaseException) -> tuple[str, int | None]:
    """把抓取/解析异常归类到 error_kind，返回 (kind, http_status)。"""
    http_status: int | None = None
    current: BaseException | None = exc
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        if isinstance(current, socket.gaierror):
            return "dns", http_status
        if isinstance(current, ssl.SSLError):
            return "tls", http_status
        if isinstance(current, (TimeoutError, socket.timeout)):
            return "timeout", http_status
        if isinstance(current, ValueError) and "Invalid RSS/Atom XML" in str(current):
            return "parse_error", http_status
        status = getattr(current, "code", None)
        if isinstance(status, int):
            http_status = status
            if status in (401, 403):
                return "auth", status
            if status == 429:
                return "rate_limit", status
            if status == 404:
                return "route_not_found", status
            return "http", status
        reason = getattr(current, "reason", None)
        if isinstance(reason, (socket.gaierror, ssl.SSLError, TimeoutError, socket.timeout)):
            return classify_fetch_error(reason)
        current = current.__cause__ or current.__context__
    message = str(exc).lower()
    if "timeout" in message:
        return "timeout", http_status
    if "ssl" in message or "certificate" in message:
        return "tls", http_status
    if "resolv" in message or "dns" in message:
        return "dns", http_status
    return "http", http_status


class IngestionService:
    def __init__(self, database: Database, fetcher=fetch_feed):
        self.db = database
        self.fetcher = fetcher

    def add_source(self, name: str, url: str, source_type: str = "rss",
                   base_url: str | None = None) -> dict:
        if not name or not name.strip():
            raise ValueError("Source name is required")
        source_type = source_type or "rss"
        if source_type not in {"rss", "rsshub", "manual"}:
            raise ValueError("source_type 必须是 rss / rsshub / manual")
        if source_type == "manual":
            return self.db.add_source(name.strip()[:160], url, kind="manual",
                                     source_type="manual")
        if source_type == "rsshub":
            if not base_url:
                raise ValueError("RSSHub 源需要提供自建实例 base_url")
            assembled = assemble_rsshub_url(base_url, url)
            validate_feed_address(assembled)
            return self.db.add_source(name.strip()[:160], assembled, kind="rsshub",
                                     source_type="rsshub", base_url=base_url.strip())
        validate_feed_address(url)
        return self.db.add_source(name.strip()[:160], url, kind="rss", source_type="rss")

    def sync_source(self, source_id: int) -> dict:
        source = self.db.get_source(source_id)
        if source is None:
            raise KeyError(f"Source {source_id} does not exist")
        if not source["enabled"]:
            raise ValueError("Source is disabled")
        source_type = source.get("source_type") or source.get("kind") or "rss"
        if source_type == "manual":
            raise ValueError("Manual source does not participate in fetching")

        started = time.monotonic()
        fetched_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        try:
            fetched = self.fetcher(source["url"], etag=source.get("etag"),
                                   last_modified=source.get("last_modified"))
        except Exception as exc:
            latency_ms = int((time.monotonic() - started) * 1000)
            error_kind, http_status = classify_fetch_error(exc)
            self.db.record_source_failure(
                source_id, fetched_at=fetched_at, http_status=http_status,
                latency_ms=latency_ms, error_kind=error_kind, error=str(exc)[:500],
            )
            raise

        latency_ms = int((time.monotonic() - started) * 1000)
        http_status = fetched.get("status")
        if fetched["status"] == 304:
            self.db.record_source_success(
                source_id, fetched_at=fetched_at, http_status=http_status,
                latency_ms=latency_ms,
            )
            self.db.update_source_fetch(
                source_id, etag=fetched.get("etag"),
                last_modified=fetched.get("last_modified"),
                fetched_at=fetched_at, error=None,
            )
            return {"source_id": source_id, "status": "not_modified", "inserted": 0}

        try:
            items = parse_feed(fetched["body"], source["url"], fetched_at)
        except Exception as exc:
            error_kind, _ = classify_fetch_error(exc)
            self.db.record_source_failure(
                source_id, fetched_at=fetched_at, http_status=http_status,
                latency_ms=latency_ms, error_kind=error_kind, error=str(exc)[:500],
            )
            raise

        inserted = self.db.save_items(source_id, items)
        self.db.record_source_success(
            source_id, fetched_at=fetched_at, http_status=http_status,
            latency_ms=latency_ms,
        )
        self.db.update_source_fetch(
            source_id, etag=fetched.get("etag"),
            last_modified=fetched.get("last_modified"),
            fetched_at=fetched_at, error=None,
        )
        return {"source_id": source_id, "status": "ok",
                "discovered": len(items), "inserted": inserted}

    def sync_all(self) -> list[dict]:
        results = []
        for source in self.db.list_sources(include_internal=True):
            if not source["enabled"]:
                continue
            source_type = source.get("source_type") or source.get("kind") or "rss"
            if source_type == "manual":
                continue
            try:
                results.append(self.sync_source(source["id"]))
            except Exception as exc:
                results.append({"source_id": source["id"], "status": "error",
                                "error": str(exc)[:500]})
        return results
