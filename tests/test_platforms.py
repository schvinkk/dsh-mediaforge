import unittest

from mediaforge.platforms import get_platform_profile, list_platform_profiles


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


if __name__ == "__main__":
    unittest.main()
