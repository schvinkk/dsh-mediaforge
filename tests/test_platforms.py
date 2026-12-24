import unittest

from mediaforge.platforms import get_platform_profile, list_platform_profiles
from mediaforge.storage import Database
from mediaforge.topics import TopicEngine


class PlatformProfileTests(unittest.TestCase):
    def test_expected_platforms_are_registered(self):
        platforms = list_platform_profiles()
        ids = {item["id"] for item in platforms}
        self.assertTrue({"wechat", "xiaohongshu", "douyin", "weibo",
                         "baijiahao", "zhihu", "toutiao"}.issubset(ids))

    def test_xiaohongshu_contract_contains_card_structure(self):
        profile = get_platform_profile("xiaohongshu")
        self.assertIn("图卡脚本", profile["structure"])
        self.assertEqual(profile["label"], "小红书")

    def test_unknown_platform_is_rejected(self):
        with self.assertRaises(ValueError):
            get_platform_profile("unknown-platform")

    def test_variant_is_persisted_against_draft(self):
        db = Database(":memory:")
        source = db.add_source("feed", "https://example.org/feed")
        db.save_items(source["id"], [{
            "title": "GPT news", "url": "https://example.org/a",
            "canonical_url": "https://example.org/a", "summary": "GPT model update",
            "author": "", "published_at": None, "fetched_at": "2026-12-25T00:00:00Z",
            "content_hash": "platform-test",
        }])
        TopicEngine(db).generate()
        topic = db.list_topics()[0]
        draft = db.save_draft(topic["id"], "Draft", "Draft body", "mock-model")
        variant = db.save_draft_variant(draft["id"], "xiaohongshu", "Card copy", "mock-model")
        self.assertEqual(variant["platform"], "xiaohongshu")
        self.assertEqual(db.list_draft_variants(draft["id"])[0]["body_markdown"], "Card copy")


if __name__ == "__main__":
    unittest.main()
