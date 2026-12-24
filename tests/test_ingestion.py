import unittest
from unittest.mock import patch, Mock

from mediaforge.feeds import canonicalize_url, parse_feed
from mediaforge.ingestion import IngestionService
from mediaforge.sources import validate_public_url, _PinnedHTTPConnection, SafeRedirectHandler
from mediaforge.storage import Database


RSS = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>Example</title>
<item><title>First story</title><link>https://example.org/story?utm_source=x</link>
<description>A useful summary</description><pubDate>Thu, 25 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>Duplicate</title><link>https://example.org/story</link></item>
</channel></rss>"""

ATOM = b"""<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Atom story</title><link href="/posts/1" />
<summary>Atom summary</summary><updated>2026-12-25T10:00:00Z</updated></entry>
</feed>"""


class FeedParserTests(unittest.TestCase):
    def test_rss_normalization_and_dedupe(self):
        items = parse_feed(RSS, "https://example.org/feed.xml",
                           "2026-12-25T11:00:00Z")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["canonical_url"], "https://example.org/story")
        self.assertEqual(items[0]["title"], "First story")
        self.assertEqual(items[0]["published_at"], "2026-12-25T10:00:00Z")

    def test_atom_relative_link(self):
        items = parse_feed(ATOM, "https://example.org/feed.xml")
        self.assertEqual(items[0]["canonical_url"], "https://example.org/posts/1")

    def test_tracking_parameters_removed(self):
        self.assertEqual(canonicalize_url(
            "https://example.org/a?utm_campaign=test&ref=home#top"),
            "https://example.org/a?ref=home")

    def test_oversized_feed_rejected(self):
        with self.assertRaises(ValueError):
            parse_feed(b"x" * (2 * 1024 * 1024 + 1), "https://example.org/feed")


class FakeFetcher:
    def __init__(self):
        self.calls = 0

    def __call__(self, url, **kwargs):
        self.calls += 1
        return {"status": 200, "body": RSS, "etag": '"v1"',
                "last_modified": None, "fetched_at": "2026-12-25T11:00:00Z"}


class IngestionTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.fetcher = FakeFetcher()
        self.service = IngestionService(self.db, self.fetcher)
        self.source = self.service.add_source("Example feed", "https://example.org/feed.xml")

    def test_sync_persists_and_deduplicates(self):
        first = self.service.sync_source(self.source["id"])
        second = self.service.sync_source(self.source["id"])
        self.assertEqual(first["inserted"], 1)
        self.assertEqual(second["inserted"], 0)
        self.assertEqual(len(self.db.list_items()), 1)
        self.assertEqual(self.db.get_source(self.source["id"])["etag"], '"v1"')

    def test_unsafe_source_addresses_are_rejected_before_persistence(self):
        for url in ("http://127.0.0.1/feed", "http://192.168.1.5/feed",
                    "http://localhost/feed", "https://example.org:80/feed",
                    "https://example.org:99999/feed"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                self.service.add_source("Unsafe", url)
        self.assertEqual(self.db.list_sources(), [])

    def test_missing_source(self):
        with self.assertRaises(KeyError):
            self.service.sync_source(999)


class SSRFGuardTests(unittest.TestCase):
    def test_localhost_blocked(self):
        for url in ("http://localhost/feed", "http://127.0.0.1/feed",
                    "http://169.254.169.254/latest/meta-data"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_public_url(url)

    def test_non_http_and_credentials_blocked(self):
        for url in ("file:///etc/passwd", "ftp://example.org/feed",
                    "https://user:pass@example.org/feed"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_public_url(url)

    @patch("mediaforge.sources.socket.getaddrinfo")
    def test_hostname_resolving_to_private_ip_is_blocked(self, resolver):
        resolver.return_value = [(None, None, None, None, ("10.0.0.8", 0))]
        with self.assertRaises(ValueError):
            validate_public_url("https://private.example/feed")


if __name__ == "__main__":
    unittest.main()
