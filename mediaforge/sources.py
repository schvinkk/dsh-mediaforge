"""Public-feed fetching with SSRF and resource-exhaustion safeguards."""
from __future__ import annotations

import ipaddress
import socket
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

from .feeds import MAX_FEED_BYTES


class FeedFetchError(RuntimeError):
    pass


_RATE_LOCK = threading.Lock()
_HOST_LOCKS: dict[str, threading.Lock] = {}
_LAST_REQUEST: dict[str, float] = {}


def _respect_host_rate_limit(host: str, minimum_interval: float = 10.0) -> None:
    """Allow at most six requests/minute per host across this process."""
    with _RATE_LOCK:
        host_lock = _HOST_LOCKS.setdefault(host, threading.Lock())
    with host_lock:
        now = time.monotonic()
        wait = minimum_interval - (now - _LAST_REQUEST.get(host, 0.0))
        if wait > 0:
            time.sleep(wait)
        _LAST_REQUEST[host] = time.monotonic()


def validate_public_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"}:
        raise ValueError("Only HTTP and HTTPS feed URLs are allowed")
    if not parts.hostname or parts.username or parts.password:
        raise ValueError("Feed URL must have a hostname and must not contain credentials")
    if parts.port and parts.port not in ({80, 443}):
        raise ValueError("Non-standard ports are not allowed for remote feeds")
    host = parts.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        raise ValueError("Localhost feed URLs are blocked")
    try:
        addresses = {ipaddress.ip_address(host)}
    except ValueError:
        try:
            addresses = {ipaddress.ip_address(row[4][0])
                         for row in socket.getaddrinfo(host, parts.port or
                             (443 if parts.scheme == "https" else 80), type=socket.SOCK_STREAM)}
        except socket.gaierror as exc:
            raise ValueError("Feed hostname could not be resolved") from exc
    if not addresses:
        raise ValueError("Feed hostname resolved to no addresses")
    for address in addresses:
        if not address.is_global:
            raise ValueError("Private, loopback, link-local and reserved IPs are blocked")
    return url


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urljoin(req.full_url, newurl)
        validate_public_url(target)
        return super().redirect_request(req, fp, code, msg, headers, target)


def fetch_feed(url: str, *, etag: str | None = None,
               last_modified: str | None = None, timeout: float = 8.0) -> dict:
    validate_public_url(url)
    _respect_host_rate_limit(urlsplit(url).hostname or "")
    headers = {"User-Agent": "DSH-MediaForge/0.2 (+https://github.com/schvinkk/dsh-mediaforge)",
               "Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml"}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    request = urllib.request.Request(url, headers=headers)
    opener = urllib.request.build_opener(SafeRedirectHandler())
    try:
        with opener.open(request, timeout=timeout) as response:
            content_type = response.headers.get("Content-Type", "").lower()
            if not any(kind in content_type for kind in
                       ("xml", "rss", "atom", "text/plain", "octet-stream")):
                raise FeedFetchError(f"Unexpected feed content type: {content_type or 'unknown'}")
            body = response.read(MAX_FEED_BYTES + 1)
            if len(body) > MAX_FEED_BYTES:
                raise FeedFetchError("Feed exceeds the 2 MiB safety limit")
            return {"status": response.status, "body": body,
                    "etag": response.headers.get("ETag"),
                    "last_modified": response.headers.get("Last-Modified"),
                    "fetched_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            return {"status": 304, "body": b"", "etag": etag,
                    "last_modified": last_modified,
                    "fetched_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")}
        raise FeedFetchError(f"Feed server returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FeedFetchError(f"Unable to fetch feed: {exc}") from exc
