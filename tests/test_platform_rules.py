"""平台规则库与规则校验器测试（P0-E）。

未回填权威官方来源的规则必须保持 ``trusted=False / needs_verification=True``；
校验器 issue 结构固定，边界逻辑用注入的临时规则验证，不把经验值当成官方限制。
"""
from __future__ import annotations

import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mediaforge import platform_rules
from mediaforge.__main__ import Handler
from mediaforge.platform_rules import (
    get_platform_rule,
    list_platform_rules,
    validate_against_rules,
)


class PlatformRuleLibraryTests(unittest.TestCase):
    def test_all_seven_platforms_have_rules(self):
        rules = {r["platform_id"] for r in list_platform_rules()}
        self.assertEqual(rules, {"wechat", "xiaohongshu", "douyin", "weibo",
                                "baijiahao", "zhihu", "toutiao"})

    def test_default_rules_are_untrusted_and_flagged_for_review(self):
        trusted = {r["platform_id"] for r in list_platform_rules() if r["trusted"]}
        # 本次仅回填了可直接核对官方文档的两个平台，其余保持待复核。
        self.assertEqual(trusted, {"wechat", "douyin"})
        for rule in list_platform_rules():
            if rule["trusted"]:
                self.assertIsNotNone(rule["source_url"])
                self.assertIsNotNone(rule["verified_date"])
                self.assertFalse(rule["needs_verification"])
            else:
                self.assertFalse(rule["trusted"], rule["platform_id"])
                self.assertTrue(rule["needs_verification"])
                self.assertIsNone(rule["source_url"])
                self.assertIn("verified_date", rule)
                self.assertIsInstance(rule["account_types"], list)
                self.assertIsInstance(rule["notes"], str)

    def test_trusted_rules_have_complete_source_metadata(self):
        """可信规则必须同时具备 source_url 与 verified_date，防止以后瞎填。"""
        for rule in list_platform_rules():
            if rule["trusted"]:
                self.assertTrue(rule["source_url"].startswith("http"), rule["platform_id"])
                self.assertRegex(rule["verified_date"], r"^\d{4}-\d{2}-\d{2}$")

    def test_untrusted_rule_never_emits_error(self):
        """trusted=False 的规则即使超限，也只能产出 warning，不得产出 error。"""
        untrusted = next(r for r in list_platform_rules() if not r["trusted"])
        rule = dict(untrusted)
        rule["constraints"] = {
            "title": {"min_chars": None, "max_chars": 5},
            "body": {"min_chars": None, "max_chars": None},
            "images": {"min_count": None, "max_count": 2, "max_width": None,
                       "max_height": None, "max_bytes": None, "allowed_formats": []},
            "hashtags": {"max_count": None},
            "external_links": {"allowed": False, "note": ""},
        }
        result = validate_against_rules(untrusted["platform_id"], {
            "title": "这是一个远远超过五个字的标题",
            "body": "正文",
            "images": [{"format": "gif"}, {"format": "png"}, {"format": "png"}],
            "external_links": ["https://example.com"],
        }, rule)
        levels = {issue["level"] for issue in result["issues"]}
        self.assertNotIn("error", levels)
        self.assertIn("warning", levels)

    def test_trusted_rule_over_limit_can_emit_error(self):
        """trusted=True 且确实超限，允许产出 error。"""
        trusted = get_platform_rule("wechat")
        long_title = "这是一个非常非常非常非常非常非常非常非常非常非常非常非常非常非常非常长的标题"
        result = validate_against_rules(trusted["platform_id"], {
            "title": long_title,
            "body": "正文",
        })
        codes = {issue["code"] for issue in result["issues"]}
        self.assertIn("title_too_long", codes)
        title_issue = next(i for i in result["issues"] if i["code"] == "title_too_long")
        self.assertEqual(title_issue["level"], "error")

    def test_trusted_wechat_constraints_match_official_doc(self):
        wechat = get_platform_rule("wechat")
        self.assertEqual(wechat["constraints"]["title"]["max_chars"], 32)
        self.assertEqual(wechat["constraints"]["body"]["max_chars"], 20000)
        douyin = get_platform_rule("douyin")
        self.assertEqual(douyin["constraints"]["images"]["max_count"], 30)
        self.assertEqual(douyin["constraints"]["images"]["max_bytes"], 20 * 1024 * 1024)

    def test_unknown_platform_rejected(self):
        with self.assertRaises(ValueError):
            get_platform_rule("bilibili")
        with self.assertRaises(ValueError):
            validate_against_rules("bilibili", {})

    def test_validator_returns_fixed_issue_schema(self):
        result = validate_against_rules("wechat", {"title": "标题", "body": "正文内容"})
        self.assertIn("issues", result)
        self.assertIn("summary", result)
        self.assertIn("limitations", result)
        self.assertEqual(result["platform"], "wechat")
        for issue in result["issues"]:
            self.assertIn("level", issue)
            self.assertIn("field", issue)
            self.assertIn("code", issue)
            self.assertIn("message", issue)
            self.assertIn("suggestion", issue)
            self.assertIn("rule_trusted", issue)

    def test_missing_title_and_body_are_flagged(self):
        result = validate_against_rules("wechat", {})
        codes = {issue["code"] for issue in result["issues"]}
        self.assertIn("title_missing", codes)
        self.assertIn("body_missing", codes)

    def test_injected_title_limit_triggers_boundary(self):
        rule = {
            "platform_id": "wechat", "label": "微信公众号", "account_types": ["订阅号"],
            "source_url": None, "verified_date": "2027-01-02", "trusted": False,
            "needs_verification": True, "notes": "",
            "constraints": {
                "title": {"min_chars": 2, "max_chars": 10},
                "body": {"min_chars": None, "max_chars": None},
                "images": {"min_count": None, "max_count": None, "max_width": None,
                            "max_height": None, "allowed_formats": []},
                "hashtags": {"max_count": None},
                "external_links": {"allowed": None, "note": ""},
            },
        }
        long_title = validate_against_rules("wechat", {"title": "这是一个远远超过十个字的标题"}, rule)
        codes = {issue["code"] for issue in long_title["issues"]}
        self.assertIn("title_too_long", codes)
        short_title = validate_against_rules("wechat", {"title": "短", "body": "正文"}, rule)
        self.assertIn("title_too_short", {i["code"] for i in short_title["issues"]})

    def test_injected_image_count_and_format(self):
        rule = {
            "platform_id": "xiaohongshu", "label": "小红书", "account_types": [],
            "source_url": None, "verified_date": "2027-01-02", "trusted": False,
            "needs_verification": True, "notes": "",
            "constraints": {
                "title": {"min_chars": None, "max_chars": None},
                "body": {"min_chars": None, "max_chars": None},
                "images": {"min_count": None, "max_count": 2, "max_width":  None,
                            "max_height": None, "allowed_formats": ["jpg", "png"]},
                "hashtags": {"max_count": None},
                "external_links": {"allowed": None, "note": ""},
            },
        }
        result = validate_against_rules("xiaohongshu", {
            "title": "标题", "body": "正文",
            "images": [{"format": "gif", "width": 100, "height": 100},
                       {"format": "png"}, {"format": "png"}],
        }, rule)
        codes = {issue["code"] for issue in result["issues"]}
        self.assertIn("image_too_many", codes)
        self.assertIn("image_format_unsupported", codes)

    def test_external_link_blocked_when_disallowed(self):
        rule = {
            "platform_id": "weibo", "label": "微博", "account_types": [],
            "source_url": None, "verified_date": "2027-01-02", "trusted": False,
            "needs_verification": True, "notes": "",
            "constraints": {
                "title": {"min_chars": None, "max_chars": None},
                "body": {"min_chars": None, "max_chars": None},
                "images": {"min_count": None, "max_count": None, "max_width": None,
                            "max_height": None, "allowed_formats": []},
                "hashtags": {"max_count": None},
                "external_links": {"allowed": False, "note": ""},
            },
        }
        result = validate_against_rules("weibo", {
            "title": "标题", "body": "正文", "external_links": ["https://example.com"],
        }, rule)
        self.assertIn("external_link_not_allowed", {i["code"] for i in result["issues"]})

    def test_hashtag_limit(self):
        rule = {
            "platform_id": "douyin", "label": "抖音", "account_types": [],
            "source_url": None, "verified_date": "2027-01-02", "trusted": False,
            "needs_verification": True, "notes": "",
            "constraints": {
                "title": {"min_chars": None, "max_chars": None},
                "body": {"min_chars": None, "max_chars": None},
                "images": {"min_count": None, "max_count": None, "max_width": None,
                            "max_height": None, "allowed_formats": []},
                "hashtags": {"max_count": 2},
                "external_links": {"allowed": None, "note": ""},
            },
        }
        result = validate_against_rules("douyin", {
            "body": "配文", "hashtags": ["#a", "#b", "#c"],
        }, rule)
        self.assertIn("too_many_hashtags", {i["code"] for i in result["issues"]})

    def test_engine_module_exposes_lists(self):
        self.assertEqual(len(platform_rules.PLATFORM_RULES), 7)
        self.assertTrue(all("constraints" in r for r in list_platform_rules()))


class PlatformRuleRouteTests(unittest.TestCase):
    """HTTP 级：POST /api/platforms/{id}/validate。"""

    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def _post(self, platform: str, payload: dict):
        body = json.dumps(payload).encode()
        req = Request(self.base + f"/api/platforms/{platform}/validate", data=body,
                      method="POST", headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8") or "{}")

    def test_validate_route_returns_rule_report(self):
        status, data = self._post("xiaohongshu", {"title": "标题", "body": "正文"})
        self.assertEqual(status, 200)
        self.assertEqual(data["platform"], "xiaohongshu")
        self.assertIn("issues", data)
        self.assertIn("summary", data)
        self.assertTrue(data["needs_verification"])

    def test_unknown_platform_route_is_400(self):
        status, data = self._post("bilibili", {})
        self.assertEqual(status, 400)
        self.assertIn("error", data)


if __name__ == "__main__":
    unittest.main()
