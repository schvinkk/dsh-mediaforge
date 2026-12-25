import json
import unittest
from datetime import datetime, timedelta, timezone

from mediaforge.accounts import AccountRepository, TokenVault
from mediaforge.storage import Database
from mediaforge.wechat import WeChatConnector, WeChatError


class FakeResponse:
    def __init__(self, value):
        self.payload = json.dumps(value).encode("utf-8")

    def read(self, size=-1):
        return self.payload[:size]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeOpener:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append((request, timeout))
        result = self.responses.pop(0)
        if isinstance(result, Exception):
            raise result
        return FakeResponse(result)


class WeChatConnectorTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.repo = AccountRepository(self.db, TokenVault(TokenVault.generate_key()))
        self.future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()

    def create_account(self, *, opener=None):
        account = self.repo.upsert_account(
            provider="wechat_official_account",
            platform_account_id="wx-app-123",
            display_name="Test Official Account",
            scopes=["direct_api"],
            access_token="wx-access-token",
            expires_at=self.future,
        )
        self.repo.save_provider_credential(account["id"], "app_secret", "wechat-secret")
        return account, WeChatConnector(self.repo, opener=opener)

    def test_connect_validates_credentials_and_encrypts_app_secret(self):
        opener = FakeOpener([{"access_token": "new-access-token", "expires_in": 7200}])
        connector = WeChatConnector(self.repo, opener=opener)
        account = connector.connect("wx123456", "very-secret-app-secret", "My OA")
        self.assertEqual(account["provider"], "wechat_official_account")
        self.assertNotIn("access_token", account)
        self.assertNotIn("app_secret", account)
        self.assertEqual(self.repo.get_provider_credential(account["id"], "app_secret"), "very-secret-app-secret")
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT encrypted_value FROM provider_credentials WHERE account_id=?",
                (account["id"],),
            ).fetchone()
        self.assertNotIn("very-secret-app-secret", row["encrypted_value"])
        request, timeout = opener.requests[0]
        self.assertEqual(timeout, 15)
        self.assertTrue(request.full_url.endswith("/cgi-bin/stable_token"))
        self.assertEqual(json.loads(request.data)["appid"], "wx123456")

    def test_access_token_refreshes_before_expiry_using_encrypted_app_secret(self):
        account, _ = self.create_account()
        self.repo.update_tokens(account["id"], "old-token", None, "2000-01-01T00:00:00+00:00")
        opener = FakeOpener([{"access_token": "rotated-token", "expires_in": 7200}])
        connector = WeChatConnector(self.repo, opener=opener)
        self.assertEqual(connector.access_token(account["id"]), "rotated-token")
        self.assertEqual(self.repo.get_tokens(account["id"])["access_token"], "rotated-token")
        self.assertEqual(json.loads(opener.requests[0][0].data)["secret"], "wechat-secret")

    def test_cover_and_inline_image_upload_use_wechat_media_endpoints(self):
        account, _ = self.create_account()
        jpeg = b"\xff\xd8\xff" + b"cover-bytes"
        png = b"\x89PNG\r\n\x1a\n" + b"inline-bytes"
        opener = FakeOpener([
            {"media_id": "permanent-thumb-id"},
            {"url": "http://mmbiz.qpic.cn/mmbiz/test-image/0"},
        ])
        connector = WeChatConnector(self.repo, opener=opener)
        cover = connector.upload_cover(account["id"], "cover.jpg", "image/jpeg", jpeg)
        inline = connector.upload_inline_image(account["id"], "body.png", "image/png", png)
        self.assertEqual(cover["media_id"], "permanent-thumb-id")
        self.assertTrue(inline["url"].startswith("http://mmbiz.qpic.cn/"))
        cover_request, _ = opener.requests[0]
        self.assertIn("type=thumb", cover_request.full_url)
        self.assertIn(b'name="media"', cover_request.data)
        self.assertIn(jpeg, cover_request.data)
        inline_request, _ = opener.requests[1]
        self.assertIn("/cgi-bin/media/uploadimg", inline_request.full_url)
        self.assertIn(png, inline_request.data)
        self.assertTrue(self.repo.owns_uploaded_media(account["id"], ["permanent-thumb-id"]))
        self.assertTrue(self.repo.owns_uploaded_media(account["id"], [inline["url"]]))

    def test_create_draft_sanitizes_scripts_and_requires_wechat_uploaded_images(self):
        account, _ = self.create_account()
        self.repo.save_uploaded_media(account["id"], "thumb-id", "cover.jpg", "wechat_thumb_jpeg", "a" * 64)
        inline_url = "http://mmbiz.qpic.cn/mmbiz/article-image/0"
        self.repo.save_uploaded_media(account["id"], inline_url, "body.png", "wechat_inline_image", "b" * 64)
        opener = FakeOpener([{"media_id": "draft-media-id"}])
        connector = WeChatConnector(self.repo, opener=opener)
        draft = connector.create_draft(account["id"], {
            "title": "A test article",
            "author": "Editor",
            "digest": "A short summary",
            "content": '<p>Hello</p><script>alert(1)</script><img src="' + inline_url + '" onerror="alert(2)"><a href="javascript:alert(3)">bad link</a>',
            "thumb_media_id": "thumb-id",
        })
        self.assertEqual(draft["media_id"], "draft-media-id")
        payload = json.loads(opener.requests[0][0].data)
        sanitized = payload["articles"][0]["content"]
        self.assertIn("<p>Hello</p>", sanitized)
        self.assertIn(inline_url, sanitized)
        self.assertNotIn("<script>", sanitized)
        self.assertNotIn("onerror", sanitized)
        self.assertNotIn("javascript:", sanitized)
        self.assertEqual(self.repo.list_wechat_drafts(account["id"])[0]["media_id"], "draft-media-id")

    def test_create_draft_rejects_external_inline_images(self):
        account, _ = self.create_account(opener=FakeOpener([]))
        self.repo.save_uploaded_media(account["id"], "thumb-id", "cover.jpg", "wechat_thumb_jpeg", "a" * 64)
        connector = WeChatConnector(self.repo, opener=FakeOpener([]))
        with self.assertRaises(ValueError):
            connector.create_draft(account["id"], {
                "title": "A test article",
                "content": '<p><img src="https://evil.example/image.jpg"></p>',
                "thumb_media_id": "thumb-id",
            })

    def test_submit_publish_and_query_published_article_status(self):
        account, _ = self.create_account()
        self.repo.save_wechat_draft(account["id"], "draft-id", "Published title")
        opener = FakeOpener([
            {"publish_id": "publish-123", "msg_data_id": "msg-456"},
            {
                "publish_id": "publish-123",
                "publish_status": 0,
                "article_detail": {"item": [{"article_url": "https://mp.weixin.qq.com/s/article"}]},
                "fail_idx": [],
            },
        ])
        connector = WeChatConnector(self.repo, opener=opener)
        submitted = connector.submit_publish(account["id"], "draft-id")
        status = connector.get_publish_status(account["id"], submitted["publish_id"])
        self.assertEqual(submitted["publish_id"], "publish-123")
        self.assertEqual(status["status_label"], "published")
        self.assertEqual(status["article_urls"], ["https://mp.weixin.qq.com/s/article"])
        self.assertIn("access_token=", opener.requests[0][0].full_url)

    def test_publish_requires_a_locally_tracked_draft(self):
        account, _ = self.create_account(opener=FakeOpener([]))
        with self.assertRaises(ValueError):
            WeChatConnector(self.repo, opener=FakeOpener([])).submit_publish(account["id"], "unknown-draft")


    def test_published_content_analytics_uses_current_daily_endpoint_and_preserves_empty_results(self):
        account, _ = self.create_account()
        report_date = (
            datetime.now(timezone(timedelta(hours=8))).date() - timedelta(days=2)
        ).isoformat()
        opener = FakeOpener([{
            "list": [{
                "ref_date": report_date,
                "msgid": "2247490098_1",
                "detail": {"read_user": 123, "read_user_source": [{"user_count": 100, "scene_desc": "公众号消息"}]},
            }],
            "is_delay": "false",
        }])
        connector = WeChatConnector(self.repo, opener=opener)
        result = connector.get_analytics(account["id"], "daily_read", report_date, report_date)
        request, _ = opener.requests[0]
        self.assertIn("/datacube/getarticleread", request.full_url)
        self.assertIn("access_token=wx-access-token", request.full_url)
        self.assertEqual(json.loads(request.data), {
            "begin_date": report_date, "end_date": report_date,
        })
        self.assertEqual(result["list"][0]["detail"]["read_user"], 123)
        self.assertEqual(result["is_delay"], "false")
        self.assertIn("空 list 不等于零阅读", result["notice"])

        empty_date = (datetime.now(timezone(timedelta(hours=8))).date() - timedelta(days=3)).isoformat()
        empty = WeChatConnector(
            self.repo, opener=FakeOpener([{"list": [], "is_delay": True}])
        ).get_analytics(account["id"], "daily_share", empty_date, empty_date)
        self.assertEqual(empty["list"], [])
        self.assertIs(empty["is_delay"], True)

    def test_all_four_published_content_analytics_endpoints_are_mapped(self):
        account, _ = self.create_account()
        yesterday = datetime.now(timezone(timedelta(hours=8))).date() - timedelta(days=1)
        single_day = (yesterday - timedelta(days=1)).isoformat()
        end = yesterday.isoformat()
        start = (yesterday - timedelta(days=29)).isoformat()
        opener = FakeOpener([{"list": [], "is_delay": False}] * 4)
        connector = WeChatConnector(self.repo, opener=opener)
        requests = [
            ("daily_read", single_day, single_day, "/datacube/getarticleread"),
            ("daily_share", single_day, single_day, "/datacube/getarticleshare"),
            ("account_summary", start, end, "/datacube/getbizsummary"),
            ("article_detail", single_day, single_day, "/datacube/getarticletotaldetail"),
        ]
        for report_type, begin, finish, endpoint in requests:
            report = connector.get_analytics(account["id"], report_type, begin, finish)
            self.assertEqual(report["list"], [])
        self.assertEqual(len(opener.requests), 4)
        for (request, _), (_, _, _, endpoint) in zip(opener.requests, requests):
            self.assertIn(endpoint, request.full_url)

    def test_published_content_analytics_enforces_endpoint_date_windows(self):
        account, _ = self.create_account(opener=FakeOpener([]))
        connector = WeChatConnector(self.repo, opener=FakeOpener([]))
        today = datetime.now(timezone(timedelta(hours=8))).date()
        yesterday = (today - timedelta(days=1)).isoformat()
        two_days_ago = (today - timedelta(days=2)).isoformat()
        invalid_queries = [
            ("unknown", two_days_ago, two_days_ago),
            ("daily_read", two_days_ago, yesterday),
            ("daily_share", today.isoformat(), today.isoformat()),
            ("article_detail", "2025-10-31", "2025-10-31"),
            ("account_summary", (today - timedelta(days=31)).isoformat(), yesterday),
            ("account_summary", yesterday, two_days_ago),
            ("daily_read", "2026-02-30", "2026-02-30"),
        ]
        for report_type, begin, end in invalid_queries:
            with self.subTest(report_type=report_type, begin=begin, end=end):
                with self.assertRaises(ValueError):
                    connector.get_analytics(account["id"], report_type, begin, end)
        self.assertEqual(connector.opener.requests, [])

    def test_analytics_permission_error_is_not_reported_as_zero_data(self):
        account, _ = self.create_account()
        connector = WeChatConnector(self.repo, opener=FakeOpener([{"errcode": 48001, "errmsg": "api unauthorized"}]))
        with self.assertRaises(WeChatError) as ctx:
            connector.get_analytics(account["id"], "account_summary", "2026-12-01", "2026-12-07")
        self.assertEqual(ctx.exception.error_code, 48001)
        self.assertFalse(ctx.exception.outcome_unknown)


if __name__ == "__main__":
    unittest.main()
