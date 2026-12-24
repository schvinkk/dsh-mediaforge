import unittest

from mediaforge.briefs import ResearchBriefBuilder
from mediaforge.storage import Database
from mediaforge.topics import TopicEngine


class ResearchBriefTests(unittest.TestCase):
    def test_brief_keeps_source_provenance_and_caveats(self):
        db = Database(":memory:")
        source = db.add_source("Official feed", "https://example.org/feed.xml")
        db.update_profile({"niche": "AI", "keywords": ["GPT"]})
        db.save_items(source["id"], [{
            "title": "GPT model release notes",
            "url": "https://example.org/gpt",
            "canonical_url": "https://example.org/gpt",
            "summary": "A short feed excerpt.",
            "author": "Publisher",
            "published_at": "2026-12-25T10:00:00Z",
            "fetched_at": "2026-12-25T10:00:00Z",
            "content_hash": "brief-test",
        }])
        TopicEngine(db).generate()
        topic = db.list_topics()[0]
        builder = ResearchBriefBuilder(db)
        brief = builder.build(topic["id"])
        self.assertEqual(brief["source_count"], 1)
        self.assertIn("单一来源", brief["evidence_status"])
        self.assertEqual(brief["sources"][0]["url"], "https://example.org/gpt")
        markdown = builder.to_markdown(brief)
        self.assertIn("https://example.org/gpt", markdown)
        self.assertIn("发布前核查清单", markdown)
        self.assertIn("不是阅读量", markdown)

    def test_unknown_topic_returns_key_error(self):
        with self.assertRaises(KeyError):
            ResearchBriefBuilder(Database(":memory:")).build(999)


    def test_brief_lists_each_source_for_one_canonical_item(self):
        db = Database(":memory:")
        first = db.add_source("Publisher One", "https://one.example/feed.xml")
        second = db.add_source("Publisher Two", "https://two.example/feed.xml")
        db.update_profile({"niche": "AI", "keywords": ["GPT"]})
        shared = {
            "title": "GPT release",
            "url": "https://example.org/gpt",
            "canonical_url": "https://example.org/gpt",
            "summary": "Model release excerpt",
            "author": "Editor",
            "published_at": "2026-12-25T10:00:00Z",
            "fetched_at": "2026-12-25T10:00:00Z",
            "content_hash": "same-story",
        }
        db.save_items(first["id"], [shared])
        db.save_items(second["id"], [{**shared, "content_hash": "same-story-second"}])
        TopicEngine(db).generate()
        topic = db.list_topics()[0]
        brief = ResearchBriefBuilder(db).build(topic["id"])
        self.assertEqual(brief["source_count"], 2)
        self.assertEqual(brief["evidence_count"], 1)
        self.assertEqual(len(brief["sources"]), 2)
        self.assertEqual(
            {source["source_name"] for source in brief["sources"]},
            {"Publisher One", "Publisher Two"},
        )
        self.assertIn("2 个来源", brief["evidence_status"])

    def test_brief_counts_distinct_sources_even_when_names_match(self):
        db = Database(":memory:")
        first = db.add_source("Syndication", "https://one.example/feed.xml")
        second = db.add_source("Syndication", "https://two.example/feed.xml")
        db.update_profile({"niche": "AI", "keywords": ["GPT"]})
        shared = {
            "title": "GPT update",
            "url": "https://example.org/gpt",
            "canonical_url": "https://example.org/gpt",
            "summary": "Feed excerpt",
            "author": "Editor",
            "published_at": "2026-12-25T10:00:00Z",
            "fetched_at": "2026-12-25T10:00:00Z",
            "content_hash": "same-url-a",
        }
        db.save_items(first["id"], [shared])
        db.save_items(second["id"], [{**shared, "content_hash": "same-url-b"}])
        TopicEngine(db).generate()
        topic = db.list_topics()[0]
        brief = ResearchBriefBuilder(db).build(topic["id"])
        self.assertEqual(brief["source_count"], 2)
        self.assertEqual(len(brief["sources"]), 2)
        self.assertEqual({s["source_name"] for s in brief["sources"]}, {"Syndication"})
        self.assertIn("2 个来源", brief["evidence_status"])

if __name__ == "__main__":
    unittest.main()
