import unittest

from mediaforge.storage import Database
from mediaforge.topics import TopicEngine


class TopicEngineTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        source = self.db.add_source("AI News", "https://example.org/feed.xml")
        self.db.update_profile({
            "niche": "AI",
            "audience": "AI 工具使用者",
            "tone": "直接、实用",
            "keywords": ["大模型", "Agent"],
            "excluded_keywords": ["博彩"],
        })
        self.db.save_items(source["id"], [
            {"title": "AI 大模型发布新功能", "url": "https://example.org/a",
             "canonical_url": "https://example.org/a", "summary": "Agent 工具更新",
             "author": "Editor", "published_at": "2026-12-25T10:00:00Z",
             "fetched_at": "2026-12-25T10:00:00Z", "content_hash": "a"},
            {"title": "博彩广告新闻", "url": "https://example.org/b",
             "canonical_url": "https://example.org/b", "summary": "博彩",
             "author": "", "published_at": None,
             "fetched_at": "2026-12-25T10:00:00Z", "content_hash": "b"},
        ])

    def test_profile_round_trip(self):
        profile = self.db.get_profile()
        self.assertEqual(profile["niche"], "AI")
        self.assertEqual(profile["keywords"], ["大模型", "Agent"])

    def test_topic_generation_is_explainable_and_excludes_terms(self):
        result = TopicEngine(self.db).generate()
        self.assertEqual(result["generated"], 1)
        self.assertEqual(result["inserted"], 1)
        self.assertEqual(result["skipped_excluded"], 1)
        topic = self.db.list_topics()[0]
        self.assertIn("AI 工具使用者", topic["suggested_angle"])
        self.assertIn("matched_keywords", topic["score_breakdown"])
        self.assertIn("单一来源", topic["rationale"])

    def test_topic_lifecycle_status_and_filter(self):
        TopicEngine(self.db).generate()
        topic_id = self.db.list_topics()[0]["id"]
        updated = self.db.update_topic_status(topic_id, "saved")
        self.assertEqual(updated["status"], "saved")
        self.assertEqual(len(self.db.list_topics(status="saved")), 1)
        self.assertEqual(len(self.db.list_topics(status="suggested")), 0)
        with self.assertRaises(ValueError):
            self.db.update_topic_status(topic_id, "unknown")

    def test_generation_is_idempotent(self):
        engine = TopicEngine(self.db)
        self.assertEqual(engine.generate()["inserted"], 1)
        self.assertEqual(engine.generate()["inserted"], 0)

    def test_similar_stories_cluster_and_retain_multiple_sources(self):
        db = Database(":memory:")
        first = db.add_source("First AI News", "https://first.example/feed.xml")
        second = db.add_source("Second AI News", "https://second.example/feed.xml")
        db.update_profile({"niche": "AI", "keywords": ["GPT", "模型"]})
        db.save_items(first["id"], [{
            "title": "OpenAI 发布新一代 GPT 模型",
            "url": "https://first.example/story",
            "canonical_url": "https://first.example/story",
            "summary": "新模型介绍",
            "author": "Reporter",
            "published_at": "2026-12-25T10:00:00Z",
            "fetched_at": "2026-12-25T10:00:00Z",
            "content_hash": "a",
        }])
        db.save_items(second["id"], [{
            "title": "OpenAI 新一代 GPT 模型正式发布",
            "url": "https://second.example/story",
            "canonical_url": "https://second.example/story",
            "summary": "GPT 模型发布说明",
            "author": "Editor",
            "published_at": "2026-12-25T11:00:00Z",
            "fetched_at": "2026-12-25T11:00:00Z",
            "content_hash": "b",
        }])
        result = TopicEngine(db).generate()
        self.assertEqual(result["generated"], 1)
        topic = db.list_topics()[0]
        self.assertEqual(topic["evidence_count"], 2)
        self.assertEqual(topic["evidence_source_count"], 2)
        self.assertIn("2 个来源", topic["rationale"])


    def test_same_canonical_item_retains_all_feed_sources(self):
        db = Database(":memory:")
        first = db.add_source("First publisher", "https://first.example/feed.xml")
        second = db.add_source("Second publisher", "https://second.example/feed.xml")
        db.update_profile({"niche": "AI", "keywords": ["GPT"]})
        first_item = {
            "title": "OpenAI GPT model announcement",
            "url": "https://news.example/story?utm_source=first",
            "canonical_url": "https://news.example/story",
            "summary": "First feed excerpt",
            "author": "Reporter A",
            "published_at": "2026-12-25T10:00:00Z",
            "fetched_at": "2026-12-25T10:05:00Z",
            "content_hash": "same-canonical-first",
        }
        second_item = {
            **first_item,
            "title": "OpenAI announces new GPT model",
            "url": "https://news.example/story?utm_source=second",
            "summary": "Second feed excerpt",
            "author": "Reporter B",
            "fetched_at": "2026-12-25T10:06:00Z",
            "content_hash": "same-canonical-second",
        }
        self.assertEqual(db.save_items(first["id"], [first_item]), 1)
        self.assertEqual(db.save_items(second["id"], [second_item]), 0)
        items = db.list_items()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["source_count"], 2)
        self.assertEqual(set(items[0]["source_ids"]), {first["id"], second["id"]})
        TopicEngine(db).generate()
        topic = db.list_topics()[0]
        self.assertEqual(topic["evidence_count"], 1)
        self.assertEqual(topic["evidence_source_count"], 2)
        self.assertEqual(topic["score_breakdown"]["source_count"], 2)

if __name__ == "__main__":
    unittest.main()
