"""Public-feed fetching with SSRF and resource-exhaustion safeguards.

DNS results are validated and the actual socket is pinned to one of those
validated numeric addresses. This avoids a second DNS lookup at connect time
(the common DNS-rebinding gap in validate-then-fetch implementations).
"""
from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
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


def _validated_addresses(url: str) -> tuple[str, list[str]]:
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    if scheme not in {"http", "https"}:
        raise ValueError("Only HTTP and HTTPS feed URLs are allowed")
    if not parts.hostname or parts.username or parts.password:
        raise ValueError("Feed URL must have a hostname and must not contain credentials")
    try:
        explicit_port = parts.port
    except ValueError as exc:
        raise ValueError("Feed URL contains an invalid port") from exc
    expected_port = 443 if scheme == "https" else 80
    if explicit_port is not None and explicit_port != expected_port:
        raise ValueError("Only the default HTTP or HTTPS port is allowed")

    host = parts.hostname.rstrip(".").lower()
    if not host or host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost"):
        raise ValueError("Localhost feed URLs are blocked")
    try:
        literal = ipaddress.ip_address(host)
        addresses = [str(literal)]
    except ValueError:
        try:
            rows = socket.getaddrinfo(host, expected_port, type=socket.SOCK_STREAM)
        except socket.gaierror as exc:
            raise ValueError("Feed hostname could not be resolved") from exc
        addresses = list(dict.fromkeys(row[4][0] for row in rows))

    if not addresses:
        raise ValueError("Feed hostname resolved to no addresses")
    for raw_address in addresses:
        try:
            address = ipaddress.ip_address(raw_address.split("%", 1)[0])
        except ValueError as exc:
            raise ValueError("Feed hostname returned an invalid IP address") from exc
        if not address.is_global:
            raise ValueError("Private, loopback, link-local and reserved IPs are blocked")
    return host, addresses


def validate_public_url(url: str) -> str:
    """Validate URL syntax and ensure every DNS answer is globally routable."""
    _validated_addresses(url)
    return url.strip()


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host: str, addresses: list[str], **kwargs):
        super().__init__(host, **kwargs)
        self._validated_addresses = addresses

    def connect(self) -> None:
        if self._tunnel_host:
            raise OSError("HTTP proxies are disabled for feed fetching")
        last_error = None
        for address in self._validated_addresses:
            try:
                self.sock = socket.create_connection(
                    (address, self.port), self.timeout, self.source_address
                )
                return
            except OSError as exc:
                last_error = exc
        if last_error:
            raise last_error
        raise OSError("No validated address is available")


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, addresses: list[str], **kwargs):
        super().__init__(host, **kwargs)
        self._validated_addresses = addresses

    def connect(self) -> None:
        if self._tunnel_host:
            raise OSError("HTTPS proxies are disabled for feed fetching")
        raw_socket = None
        last_error = None
        for address in self._validated_addresses:
            try:
                raw_socket = socket.create_connection(
                    (address, self.port), self.timeout, self.source_address
                )
                break
            except OSError as exc:
                last_error = exc
        if raw_socket is None:
            if last_error:
                raise last_error
            raise OSError("No validated address is available")
        context = self._context or ssl.create_default_context()
        try:
            self.sock = context.wrap_socket(
                raw_socket,
                server_hostname=self.host if context.check_hostname else None,
            )
        except Exception:
            raw_socket.close()
            raise


class _PinnedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        _, addresses = _validated_addresses(req.full_url)
        factory = lambda host, **kwargs: _PinnedHTTPConnection(host, addresses, **kwargs)
        return self.do_open(factory, req)


class _PinnedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        _, addresses = _validated_addresses(req.full_url)
        factory = lambda host, **kwargs: _PinnedHTTPSConnection(host, addresses, **kwargs)
        return self.do_open(
            factory, req, context=self._context, check_hostname=self._check_hostname
        )


class SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urljoin(req.full_url, newurl)
        validate_public_url(target)
        return super().redirect_request(req, fp, code, msg, headers, target)


def fetch_feed(url: str, *, etag: str | None = None,
               last_modified: str | None = None, timeout: float = 8.0) -> dict:
    host, _ = _validated_addresses(url)
    _respect_host_rate_limit(host)
    headers = {
        "User-Agent": "DSH-MediaForge/0.2 (+https://github.com/schvinkk/dsh-mediaforge)",
        "Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml",
    }
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified
    request = urllib.request.Request(url, headers=headers)
    # Disable environment-configured HTTP(S) proxies: otherwise the proxy, not
    # our pinned socket, would resolve and connect to the destination.
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        _PinnedHTTPHandler(),
        _PinnedHTTPSHandler(context=ssl.create_default_context()),
        SafeRedirectHandler(),
    )
    try:
        with opener.open(request, timeout=timeout) as response:
            content_type = response.headers.get("Content-Type", "").lower()
            if not any(kind in content_type for kind in
                       ("xml", "rss", "atom", "text/plain", "octet-stream")):
                raise FeedFetchError(
                    f"Unexpected feed content type: {content_type or 'unknown'}"
                )
            body = response.read(MAX_FEED_BYTES + 1)
            if len(body) > MAX_FEED_BYTES:
                raise FeedFetchError("Feed exceeds the 2 MiB safety limit")
            return {
                "status": response.status,
                "body": body,
                "etag": response.headers.get("ETag"),
                "last_modified": response.headers.get("Last-Modified"),
                "fetched_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            }
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            return {
                "status": 304, "body": b"", "etag": etag,
                "last_modified": last_modified,
                "fetched_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            }
        raise FeedFetchError(f"Feed server returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FeedFetchError(f"Unable to fetch feed: {exc}") from exc
