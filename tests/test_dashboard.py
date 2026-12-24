import unittest

from mediaforge.storage import Database


class DashboardStorageTests(unittest.TestCase):
    def test_summary_counts_and_item_search(self):
        db = Database(":memory:")
        source = db.add_source("Tech", "https://example.org/feed")
        db.save_items(source["id"], [
            {
                "title": "AI model launch", "url": "https://example.org/ai",
                "canonical_url": "https://example.org/ai", "summary": "New agent tools",
                "author": "", "published_at": None, "fetched_at": "2026-12-25T10:00:00Z",
                "content_hash": "dash-1",
            },
            {
                "title": "Cooking guide", "url": "https://example.org/cook",
                "canonical_url": "https://example.org/cook", "summary": "Kitchen basics",
                "author": "", "published_at": None, "fetched_at": "2026-12-25T09:00:00Z",
                "content_hash": "dash-2",
            },
        ])
        db.save_creator_articles([{
            "title": "Imported", "source_url": "", "platform": "wechat",
            "content_text": "AI article", "content_hash": "article-hash",
            "character_count": 10,
        }])
        summary = db.dashboard_summary()
        self.assertEqual(summary["sources_total"], 1)
        self.assertEqual(summary["sources_enabled"], 1)
        self.assertEqual(summary["items_total"], 2)
        self.assertEqual(summary["articles_imported"], 1)
        self.assertEqual([item["title"] for item in db.list_items(query="agent")], ["AI model launch"])


if __name__ == "__main__":
    unittest.main()
