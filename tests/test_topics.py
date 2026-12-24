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

    def test_generation_is_idempotent(self):
        engine = TopicEngine(self.db)
        self.assertEqual(engine.generate()["inserted"], 1)
        self.assertEqual(engine.generate()["inserted"], 0)

    def test_similar_stories_cluster_and_retain_multiple_sources(self):
        source = self.db.add_source("Second AI News", "https://another.example/feed.xml")
        self.db.save_items(source["id"], [{
            "title": "OpenAI 新一代 GPT 模型正式发布",
            "url": "https://another.example/story",
            "canonical_url": "https://another.example/story",
            "summary": "大模型和 Agent 能力更新",
            "author": "Reporter",
            "published_at": "2026-12-25T11:00:00Z",
            "fetched_at": "2026-12-25T11:00:00Z",
            "content_hash": "c",
        }])
        result = TopicEngine(self.db).generate()
        self.assertEqual(result["generated"], 1)
        topic = self.db.list_topics()[0]
        self.assertEqual(topic["evidence_count"], 2)
        self.assertEqual(topic["evidence_source_count"], 2)
        self.assertIn("2 个来源", topic["rationale"])


if __name__ == "__main__":
    unittest.main()
