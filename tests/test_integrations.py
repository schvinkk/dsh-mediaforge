import unittest

from mediaforge.integrations import get_platform_integration, list_platform_integrations


class PlatformIntegrationCatalogTests(unittest.TestCase):
    def test_catalog_covers_all_current_output_platforms_without_claiming_live_connectors(self):
        integrations = list_platform_integrations()
        self.assertEqual(
            {item["id"] for item in integrations},
            {"wechat", "xiaohongshu", "douyin", "weibo", "baijiahao", "zhihu", "toutiao"},
        )
        self.assertTrue(all(item["connector_status"] == "not_implemented" for item in integrations if item["id"] not in {"douyin", "wechat"}))
        self.assertEqual(next(item for item in integrations if item["id"] == "douyin")["connector_status"], "account_and_image_text_publish_implemented")
        self.assertEqual(next(item for item in integrations if item["id"] == "wechat")["connector_status"], "direct_api_draft_publish_status_implemented")
        self.assertTrue(all(isinstance(item["docs"], list) for item in integrations))

    def test_toutiao_article_publish_is_not_claimed(self):
        toutiao = get_platform_integration("toutiao")
        self.assertEqual(toutiao["publish"], "video_only_documented")
        self.assertIn("不支持头条文章", toutiao["notes"])

    def test_unknown_platform_is_rejected(self):
        with self.assertRaises(ValueError):
            get_platform_integration("unknown")


if __name__ == "__main__":
    unittest.main()
