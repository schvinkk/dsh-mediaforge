import unittest

from mediaforge.content_review import diagnose_content, validate_source_urls


class ContentReviewTests(unittest.TestCase):
    def test_flags_unsupported_claims_and_sensational_copy(self):
        result = diagnose_content({
            "title": "史上最强 AI 工具",
            "body": "2026年12月发布，效率提升 300%。\n\n来源：https://example.org/report",
            "platform": "wechat",
        })
        codes = {item["code"] for item in result["issues"]}
        self.assertIn("unsupported_superlative", codes)
        self.assertIn("claim_needs_source_check", codes)
        self.assertNotIn("no_visible_sources", codes)
        self.assertEqual(result["platform_label"], "微信公众号")

    def test_flags_missing_title_and_unstructured_long_body(self):
        result = diagnose_content({"body": "这是一段内容。" * 100})
        codes = {item["code"] for item in result["issues"]}
        self.assertIn("missing_title", codes)
        self.assertIn("missing_paragraph_breaks", codes)

    def test_rejects_empty_and_unsupported_platform(self):
        with self.assertRaises(ValueError):
            diagnose_content({})
        with self.assertRaises(ValueError):
            diagnose_content({"title": "标题", "platform": "unknown"})

    def test_source_urls_are_validated_without_fetching(self):
        self.assertEqual(
            validate_source_urls(["https://example.org/a", "https://example.org/a"]),
            ["https://example.org/a"],
        )
        for value in (["file:///etc/passwd"], ["https://user:pass@example.org"]):
            with self.assertRaises(ValueError):
                validate_source_urls(value)


    def test_douyin_caption_does_not_require_separate_article_title_or_long_body(self):
        result = diagnose_content({
            "title": "",
            "body": "一条简短但准确的抖音图文说明。",
            "platform": "douyin",
        })
        codes = {item["code"] for item in result["issues"]}
        self.assertNotIn("missing_title", codes)
        self.assertNotIn("body_may_be_underdeveloped", codes)

if __name__ == "__main__":
    unittest.main()
