"""Phase 2：来源健康度 / 人工导入 / RSSHub 适配测试（全部离线，不联网）。"""
from __future__ import annotations

import threading
import json
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from mediaforge.__main__ import Handler
from mediaforge.feeds import canonicalize_url
from mediaforge.ingestion import (
    IngestionService, assemble_rsshub_url, classify_fetch_error,
)
from mediaforge.manual_import import import_items, ManualImportError
from mediaforge.source_health import source_health_record
from mediaforge.storage import Database

RSS = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>Example</title>
<item><title>First story</title><link>https://example.org/story</link>
<description>Summary</description><pubDate>Thu, 25 Dec 2026 10:00:00 GMT</pubDate></item>
</channel></rss>"""

BAD_XML = b"<rss><channel><not-well-formed"


class FakeFetcher:
    def __init__(self, body: bytes = RSS, error: Exception | None = None):
        self.body = body
        self.error = error
        self.calls = 0

    def __call__(self, url, **kwargs):
        self.calls += 1
        if self.error is not None:
            raise self.error
        return {"status": 200, "body": self.body, "etag": '"v1"',
                "last_modified": None,
                "fetched_at": "2026-12-25T11:00:00Z"}


class _HTTPError(Exception):
    def __init__(self, code: int, message: str = ""):
        self.code = code
        self.message = message
        super().__init__(message)


class SourceHealthTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.fetcher = FakeFetcher()
        self.service = IngestionService(self.db, self.fetcher)
        self.source = self.service.add_source("Example", "https://example.org/feed.xml")

    def _health(self):
        return source_health_record(self.db.get_source(self.source["id"]))

    def test_never_fetched_is_not_ok(self):
        record = self._health()
        self.assertEqual(record["health"], "never_fetched")
        self.assertEqual(record["total_fetches"], 0)
        self.assertNotEqual(record["health"], "ok")

    def test_success_records_incrementing_metrics(self):
        self.service.sync_source(self.source["id"])
        record = self._health()
        self.assertEqual(record["health"], "ok")
        self.assertEqual(record["total_fetches"], 1)
        self.assertEqual(record["total_failures"], 0)
        self.assertEqual(record["consecutive_failures"], 0)
        self.assertIsNotNone(record["last_success_at"])
        self.assertEqual(record["last_http_status"], 200)

        self.service.sync_source(self.source["id"])
        record = self._health()
        self.assertEqual(record["total_fetches"], 2)
        self.assertEqual(record["health"], "ok")

    def test_three_consecutive_failures_mark_failing(self):
        for _ in range(3):
            self.fetcher.error = _HTTPError(500, "boom")
            with self.assertRaises(_HTTPError):
                self.service.sync_source(self.source["id"])
        record = self._health()
        self.assertEqual(record["health"], "failing")
        self.assertEqual(record["consecutive_failures"], 3)
        self.assertEqual(record["total_failures"], 3)

    def test_bad_xml_classified_parse_error(self):
        self.fetcher.body = BAD_XML
        with self.assertRaises(Exception):
            self.service.sync_source(self.source["id"])
        record = self._health()
        self.assertEqual(record["last_error_kind"], "parse_error")
        self.assertEqual(record["health"], "degraded")

    def test_404_classified_route_not_found(self):
        self.fetcher.error = _HTTPError(404, "not found")
        with self.assertRaises(_HTTPError):
            self.service.sync_source(self.source["id"])
        record = self._health()
        self.assertEqual(record["last_error_kind"], "route_not_found")
        self.assertEqual(record["last_http_status"], 404)
        self.assertIn("路由", record["reason"])

    def test_classify_error_kinds(self):
        import socket
        import ssl
        cases = [
            (socket.gaierror("dns"), "dns"),
            (ssl.SSLError("tls"), "tls"),
            (TimeoutError("timeout"), "timeout"),
            (_HTTPError(401, "auth"), "auth"),
            (_HTTPError(429, "rate"), "rate_limit"),
            (_HTTPError(404, "x"), "route_not_found"),
            (_HTTPError(500, "x"), "http"),
        ]
        for exc, expected in cases:
            kind, _ = classify_fetch_error(exc)
            self.assertEqual(kind, expected, str(exc))


class ManualImportTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")

    def _import(self, items):
        return import_items(self.db, {"items": items})

    def test_import_and_dedupe(self):
        items = [
            {"title": "Alpha", "url": "https://example.org/a?utm_source=x",
             "summary": "note", "source_name": "手工"},
            {"title": "Beta", "url": "https://example.org/b"},
        ]
        first = self._import(items)
        self.assertEqual(first["counts"]["imported"], 2)
        self.assertEqual(first["counts"]["duplicated"], 0)
        second = self._import([{"title": "Alpha again", "url": "https://example.org/a"}])
        self.assertEqual(second["counts"]["imported"], 0)
        self.assertEqual(second["counts"]["duplicated"], 1)

    def test_invalid_urls_rejected_with_reason(self):
        result = self._import([
            {"title": "JS", "url": "javascript:alert(1)"},
            {"title": "File", "url": "file:///etc/passwd"},
            {"title": "NoUrl"},
            {"title": "Ok", "url": "https://example.org/ok"},
        ])
        self.assertEqual(result["counts"]["imported"], 1)
        self.assertEqual(result["counts"]["rejected"], 3)
        reasons = [r["reason"] for r in result["rejected"]]
        self.assertTrue(reasons)
        self.assertTrue(all(reasons))

    def test_over_limit_rejected_as_whole(self):
        with self.assertRaises(ManualImportError):
            self._import([{"title": f"t{i}", "url": f"https://example.org/{i}"}
                          for i in range(201)])

    def test_imported_items_visible_with_provenance(self):
        result = self._import([{"title": "Imported note", "url": "https://example.org/note"}])
        self.assertEqual(result["counts"]["imported"], 1)
        items = self.db.list_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["provenance"], "manual_import")
        self.assertEqual(items[0]["title"], "Imported note")

    def test_canonical_url_stable(self):
        result = self._import([
            {"title": "A", "url": "https://example.org/p?utm_campaign=x#frag"},
        ])
        self.assertEqual(result["imported"][0]["url"], canonicalize_url("https://example.org/p?utm_campaign=x#frag"))


class RssHubAdapterTests(unittest.TestCase):
    def test_assemble_url_joins_base_and_route(self):
        url = assemble_rsshub_url("https://rsshub.example.com/", "/news/tmt")
        self.assertEqual(url, "https://rsshub.example.com/news/tmt")

    def test_non_http_base_rejected(self):
        for bad in ("javascript:alert(1)", "file:///etc/passwd", "ftp://example.com", ""):
            with self.assertRaises(ValueError):
                assemble_rsshub_url(bad, "/news/tmt")

    def test_route_must_be_path(self):
        with self.assertRaises(ValueError):
            assemble_rsshub_url("https://rsshub.example.com", "https://other.example/x")

    def test_add_rsshub_source_stores_base_url(self):
        db = Database(":memory:")
        service = IngestionService(db, FakeFetcher())
        source = service.add_source(
            "TMT", "/news/tmt", source_type="rsshub",
            base_url="https://rsshub.example.com")
        self.assertEqual(source["source_type"], "rsshub")
        self.assertEqual(source["base_url"], "https://rsshub.example.com")
        self.assertEqual(source["url"], "https://rsshub.example.com/news/tmt")

    def test_rsshub_requires_base_url(self):
        db = Database(":memory:")
        service = IngestionService(db, FakeFetcher())
        with self.assertRaises(ValueError):
            service.add_source("X", "/news/tmt", source_type="rsshub")

    def test_manual_source_does_not_participate_in_fetch(self):
        db = Database(":memory:")
        service = IngestionService(db, FakeFetcher())
        manual = service.add_source("手动", "manual://ideas", source_type="manual")
        with self.assertRaises(ValueError):
            service.sync_source(manual["id"])
        self.assertEqual(service.sync_all(), [])


class ManualImportHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class _Server(ThreadingHTTPServer):
            daemon_threads = True
        cls.server = _Server(("127.0.0.1", 0), Handler)
        cls.server.service = IngestionService(Database(":memory:"))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def _post(self, path: str, payload: dict):
        body = json.dumps(payload).encode()
        req = Request(self.base + path, data=body, method="POST",
                      headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode())
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode() or "{}")

    def test_import_endpoint_returns_breakdown(self):
        status, data = self._post("/api/sources/import", {"items": [
            {"title": "Web note", "url": "https://example.org/web"},
            {"title": "Bad", "url": "file:///etc/passwd"},
        ]})
        self.assertEqual(status, 201)
        self.assertEqual(data["counts"]["imported"], 1)
        self.assertEqual(data["counts"]["rejected"], 1)
        self.assertTrue(data["rejected"][0]["reason"])

    def test_health_endpoint_reports_never_fetched(self):
        status, data = self._post("/api/sources", {"name": "H", "url": "https://example.org/h"})
        self.assertEqual(status, 201)
        with urlopen(self.base + "/api/sources/health", timeout=5) as resp:
            body = json.loads(resp.read().decode())
        record = next(r for r in body["sources"] if r["name"] == "H")
        self.assertEqual(record["health"], "never_fetched")
        self.assertIn("summary", body)


if __name__ == "__main__":
    unittest.main()
