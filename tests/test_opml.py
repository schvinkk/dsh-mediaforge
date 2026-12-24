import unittest

from mediaforge.feeds import parse_opml, render_opml


OPML = b"""<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0"><body>
<outline text="News" title="News" type="rss" xmlUrl="https://example.org/feed.xml"/>
<outline text="Duplicate" xmlUrl="https://example.org/feed.xml"/>
<outline text="Invalid" xmlUrl="file:///etc/passwd"/>
<outline text="Nested"><outline text="Tech" xmlUrl="https://tech.example/feed"/></outline>
</body></opml>"""


class OPMLTests(unittest.TestCase):
    def test_imports_unique_http_feeds_and_ignores_invalid_urls(self):
        feeds = parse_opml(OPML)
        self.assertEqual(len(feeds), 2)
        self.assertEqual(feeds[0]["name"], "News")
        self.assertEqual(feeds[1]["url"], "https://tech.example/feed")

    def test_export_round_trip(self):
        original = [{"name": "News & Tech", "url": "https://example.org/feed.xml"}]
        xml = render_opml(original)
        parsed = parse_opml(xml)
        self.assertEqual(parsed, original)

    def test_malformed_opml_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_opml("<opml>")


if __name__ == "__main__":
    unittest.main()
