import json
import os
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest.mock import Mock, patch
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse, urlencode

from mediaforge.__main__ import Handler, ensure_safe_bind
from mediaforge.ingestion import IngestionService
from mediaforge.storage import Database
from mediaforge.accounts import AccountRepository, TokenVault
from mediaforge.wechat import WeChatError
from mediaforge.topics import TopicEngine


class APIServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class TestServer(ThreadingHTTPServer):
            daemon_threads = True
        cls.server = TestServer(("127.0.0.1", 0), Handler)
        cls.server.service = IngestionService(Database(":memory:"))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        self.db = Database(":memory:")
        self.server.service = IngestionService(self.db)

    def request_json(self, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(self.base + path, data=data,
                      headers={"Content-Type": "application/json"} if data else {})
        with urlopen(req, timeout=3) as response:
            return response.status, json.loads(response.read().decode())

    def test_manual_publishing_checklist_exports_platform_specific_markdown(self):
        with urlopen(self.base + "/api/publishing/checklist?platform=douyin", timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("text/markdown", response.headers.get("Content-Type", ""))
            body = response.read().decode("utf-8")
        self.assertIn("# 抖音发布前检查清单", body)
        self.assertIn("审核中与公开可见", body)
        self.assertIn("- [ ]", body)
        self.assertIn("不代表平台官方审核规则", body)

        with self.assertRaises(HTTPError) as invalid:
            urlopen(self.base + "/api/publishing/checklist?platform=unknown", timeout=3)
        self.assertEqual(invalid.exception.code, 400)

        with self.assertRaises(HTTPError) as missing:
            urlopen(self.base + "/api/publishing/checklist", timeout=3)
        self.assertEqual(missing.exception.code, 400)

    def test_opt_in_ai_research_analysis_returns_only_locally_matched_quotes(self):
        source = self.db.add_source("Official AI News", "https://example.org/feed.xml")
        self.db.update_profile({"niche": "AI", "keywords": ["Agent"]})
        self.db.save_items(source["id"], [{
            "title": "Agent 工具发布更新",
            "url": "https://example.org/story",
            "canonical_url": "https://example.org/story",
            "summary": "Agent 工具更新了任务编排能力。",
            "author": "Editor",
            "published_at": "2026-12-25T10:00:00Z",
            "fetched_at": "2026-12-25T10:05:00Z",
            "content_hash": "research-brief-api-test",
        }])
        TopicEngine(self.db).generate()
        topic_id = self.db.list_topics()[0]["id"]
        response = {
            "claims": [{
                "claim": "Agent 工具增加了任务编排能力。",
                "claim_type": "fact",
                "supporting_evidence": [{
                    "evidence_key": "1:1",
                    "quote": "更新了任务编排能力",
                }],
                "contradicting_evidence": [],
                "caveat": "",
            }],
            "unresolved_questions": ["哪些用户可以使用？"],
            "follow_up_checks": ["打开产品官方公告。"],
        }
        environment = {
            "MEDIAFORGE_AI_BASE_URL": "https://ai.example/v1",
            "MEDIAFORGE_AI_MODEL": "test-model",
        }
        with patch.dict(os.environ, environment, clear=True):
            with patch("mediaforge.__main__.OpenAICompatibleClient.chat",
                       return_value=json.dumps(response)):
                status, result = self.request_json(
                    f"/api/topics/{topic_id}/brief/analyze", {}
                )
        self.assertEqual(status, 200)
        analysis = result["analysis"]
        self.assertEqual(analysis["claims"][0]["assessment"], "excerpt_supports_single_source")
        self.assertEqual(
            analysis["claims"][0]["supporting_evidence"][0]["quote"],
            "更新了任务编排能力",
        )
        self.assertTrue(analysis["claims"][0]["needs_manual_verification"])
        self.assertIn("逐字匹配", result["notice"])
        self.assertIn("record", result)
        self.assertEqual(result["record"]["topic_id"], topic_id)
        self.assertEqual(result["record"]["claim_count"], 1)
        _, history = self.request_json(f"/api/topics/{topic_id}/brief/analyses")
        self.assertEqual(history["count"], 1)
        self.assertEqual(history["analyses"][0]["id"], result["record"]["id"])
        _, stored = self.request_json(f"/api/research-analyses/{result['record']['id']}")
        self.assertEqual(stored["record"]["analysis"]["claims"][0]["claim"], analysis["claims"][0]["claim"])
        with urlopen(
            self.base + f"/api/research-analyses/{result['record']['id']}/export.md",
            timeout=3,
        ) as response:
            self.assertIn("text/markdown", response.headers.get("Content-Type", ""))
            markdown = response.read().decode("utf-8")
        self.assertIn("# AI 研究证据分析", markdown)
        self.assertIn("更新了任务编排能力", markdown)
        self.assertIn("https://example.org/story", markdown)
        self.assertIn("需要人工核验：是", markdown)

        with patch.dict(os.environ, environment, clear=True):
            with patch(
                "mediaforge.__main__.OpenAICompatibleClient.chat",
                return_value="# Evidence-assisted draft\\n\\nDraft body.",
            ) as draft_chat:
                draft_status, draft_result = self.request_json("/api/drafts/generate", {
                    "topic_id": topic_id,
                    "use_latest_research_analysis": True,
                    "instruction": "Preserve all caveats.",
                })
        self.assertEqual(draft_status, 201)
        self.assertTrue(draft_result["used_research_analysis"])
        self.assertEqual(
            draft_result["draft"]["research_analysis_id"],
            result["record"]["id"],
        )
        self.assertIn("已保存的 AI 证据分析", draft_result["notice"])
        self.assertIn("更新了任务编排能力", draft_chat.call_args.args[1])
        self.assertIn("excerpt_supports_single_source", draft_chat.call_args.args[1])
        self.assertIn('"creator_profile"', draft_chat.call_args.args[1])
        self.assertIn('"niche": "AI"', draft_chat.call_args.args[1])
        self.assertIn('"creator_style_signature"', draft_chat.call_args.args[1])
        self.assertIn("fallible editorial aid", draft_chat.call_args.args[0])

        with patch.dict(os.environ, environment, clear=True):
            with patch(
                "mediaforge.__main__.OpenAICompatibleClient.chat",
                return_value="# Evidence-assisted WeChat variant\\n\\nVariant body.",
            ) as variant_chat:
                variant_status, variant_result = self.request_json(
                    f"/api/drafts/{draft_result['draft']['id']}/variants",
                    {"platform": "wechat"},
                )
        self.assertEqual(variant_status, 201)
        self.assertEqual(variant_result["variant"]["platform"], "wechat")
        self.assertIn("更新了任务编排能力", variant_chat.call_args.args[1])
        self.assertIn('"creator_style_signature"', variant_chat.call_args.args[1])
        self.assertIn("fallible editorial context", variant_chat.call_args.args[0])

    def test_editorial_calendar_create_filter_update_and_delete(self):
        status, created = self.request_json("/api/calendar", {
            "title": "AI 工具周报",
            "scheduled_at": "2026-12-27T10:30:00-08:00",
            "platform": "douyin",
            "status": "planned",
            "notes": "核对素材和来源",
        })
        self.assertEqual(status, 201)
        entry_id = created["entry"]["id"]
        self.assertEqual(created["entry"]["scheduled_at"], "2026-12-27T18:30:00Z")

        self.request_json("/api/calendar", {
            "title": "公众号深度文章",
            "scheduled_at": "2026-12-28T09:00:00+08:00",
            "platform": "wechat",
        })
        with urlopen(self.base + "/api/calendar/export.ics", timeout=3) as response:
            self.assertIn("text/calendar", response.headers.get("Content-Type", ""))
            calendar_text = response.read().decode("utf-8")
        self.assertIn("BEGIN:VCALENDAR", calendar_text)
        self.assertIn("DTSTART:20261227T183000Z", calendar_text)
        self.assertIn("SUMMARY:AI 工具周报", calendar_text)
        self.assertIn("核对素材和来源", calendar_text)
        self.assertTrue(all(len(line.encode("utf-8")) <= 75
                            for line in calendar_text.split("\r\n") if line))
        _, filtered = self.request_json(
            "/api/calendar?start_date=2026-12-27&end_date=2026-12-27&platform=douyin"
        )
        self.assertEqual(filtered["count"], 1)
        self.assertEqual(filtered["entries"][0]["id"], entry_id)

        update = Request(
            self.base + f"/api/calendar/{entry_id}",
            data=json.dumps({"status": "ready", "notes": "素材已核对"}).encode(),
            headers={"Content-Type": "application/json"},
            method="PUT",
        )
        with urlopen(update, timeout=3) as response:
            changed = json.loads(response.read().decode())
        self.assertEqual(changed["entry"]["status"], "ready")
        self.assertEqual(changed["entry"]["notes"], "素材已核对")

        _, ready = self.request_json("/api/calendar?status=ready")
        self.assertEqual(ready["count"], 1)
        delete = Request(self.base + f"/api/calendar/{entry_id}", method="DELETE")
        with urlopen(delete, timeout=3) as response:
            removed = json.loads(response.read().decode())
        self.assertTrue(removed["deleted"])

        with self.assertRaises(HTTPError) as invalid_timezone:
            self.request_json("/api/calendar", {
                "title": "Missing timezone",
                "scheduled_at": "2026-12-27T10:30:00",
            })
        self.assertEqual(invalid_timezone.exception.code, 400)

        with self.assertRaises(HTTPError) as missing:
            urlopen(self.base + f"/api/calendar/{entry_id}", timeout=3)
        self.assertEqual(missing.exception.code, 404)

    def test_editorial_calendar_can_link_to_a_topic_and_draft(self):
        source = self.db.add_source("Creator source", "https://example.org/creator-feed.xml")
        self.db.update_profile({"niche": "AI", "keywords": ["Agent"]})
        self.db.save_items(source["id"], [{
            "title": "Agent workflow update",
            "url": "https://example.org/agent-story",
            "canonical_url": "https://example.org/agent-story",
            "summary": "Agent workflow tools have a new feature.",
            "author": "Editor",
            "published_at": "2026-12-25T10:00:00Z",
            "fetched_at": "2026-12-25T10:05:00Z",
            "content_hash": "calendar-related-draft",
        }])
        TopicEngine(self.db).generate()
        topic_id = self.db.list_topics()[0]["id"]
        draft = self.db.save_draft(topic_id, "Agent workflow draft", "Draft body", "test-model")
        _, result = self.request_json("/api/calendar", {
            "title": "Publish Agent workflow draft",
            "scheduled_at": "2026-12-28T10:00:00+08:00",
            "platform": "wechat",
            "topic_id": topic_id,
            "draft_id": draft["id"],
        })
        self.assertEqual(result["entry"]["topic_id"], topic_id)
        self.assertEqual(result["entry"]["draft_id"], draft["id"])

    def test_editorial_calendar_rejects_invalid_platform_and_status(self):
        for payload in (
            {"title": "Invalid platform", "scheduled_at": "2026-12-27T10:30:00Z", "platform": "unknown"},
            {"title": "Invalid status", "scheduled_at": "2026-12-27T10:30:00Z", "status": "queued"},
        ):
            with self.assertRaises(HTTPError) as invalid:
                self.request_json("/api/calendar", payload)
            self.assertEqual(invalid.exception.code, 400)

    def test_content_diagnosis_endpoint_returns_explainable_issues(self):
        status, result = self.request_json("/api/content/diagnose", {
            "title": "史上最强 AI 工具",
            "body": "2026年12月发布，效率提升 300%。\n\n来源：https://example.org/report",
            "platform": "wechat",
            "source_urls": ["https://example.org/report"],
        })
        self.assertEqual(status, 200)
        codes = {item["code"] for item in result["issues"]}
        self.assertIn("unsupported_superlative", codes)
        self.assertIn("claim_needs_source_check", codes)
        self.assertEqual(result["source_urls"], ["https://example.org/report"])
        self.assertTrue(result["limitations"])

    def test_content_diagnosis_rejects_invalid_source_url(self):
        req = Request(self.base + "/api/content/diagnose",
                      data=json.dumps({"title": "标题", "source_urls": ["file:///etc/passwd"]}).encode(),
                      headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as ctx:
            urlopen(req, timeout=3)
        self.assertEqual(ctx.exception.code, 400)
    def test_platform_integrations_endpoint_discloses_unimplemented_connectors(self):
        _, result = self.request_json("/api/integrations")
        integrations = {item["id"]: item for item in result["integrations"]}
        self.assertEqual(len(integrations), 7)
        self.assertTrue(all(item["connector_status"] == "not_implemented" for key, item in integrations.items() if key not in {"douyin", "wechat"}))
        self.assertEqual(integrations["douyin"]["connector_status"], "account_and_image_text_publish_implemented")
        self.assertEqual(integrations["wechat"]["connector_status"], "direct_api_publish_and_analytics_implemented")
        self.assertIn("不代表任何账号已经授权", result["notice"])
        self.assertEqual(integrations["toutiao"]["publish"], "video_only_documented")
    def test_account_inventory_never_exposes_tokens_and_local_revoke_erases_them(self):
        with patch.dict(os.environ, {}, clear=True):
            status, listed = self.request_json("/api/accounts")
        self.assertEqual(status, 200)
        self.assertEqual(listed["accounts"], [])
        self.assertFalse(listed["token_encryption_configured"])

        repository = AccountRepository(self.db, TokenVault(TokenVault.generate_key()))
        account = repository.upsert_account(
            provider="test", platform_account_id="acct-1", display_name="Creator",
            scopes=["profile.read"], access_token="private-token",
        )
        with patch.dict(os.environ, {}, clear=True):
            _, inventory = self.request_json("/api/accounts")
        self.assertNotIn("private-token", json.dumps(inventory))
        self.assertNotIn("access_token", inventory["accounts"][0])

        req = Request(self.base + f"/api/accounts/{account['id']}", method="DELETE")
        with urlopen(req, timeout=3) as response:
            result = json.loads(response.read().decode())
        self.assertTrue(result["revoked"])
        self.assertIsNone(repository.get_tokens(account["id"]))

    def test_douyin_oauth_start_and_callback_use_state_and_never_return_tokens(self):
        key = TokenVault.generate_key()
        redirect_uri = f"https://127.0.0.1:{self.server.server_port}/oauth/douyin/callback"
        environment = {
            "MEDIAFORGE_TOKEN_ENCRYPTION_KEY": key,
            "MEDIAFORGE_DOUYIN_CLIENT_KEY": "test-client-key",
            "MEDIAFORGE_DOUYIN_CLIENT_SECRET": "test-client-secret",
            "MEDIAFORGE_DOUYIN_REDIRECT_URI": redirect_uri,
            "MEDIAFORGE_DOUYIN_SCOPES": "user_info",
        }
        with patch.dict(os.environ, environment, clear=True):
            _, start = self.request_json("/api/accounts/douyin/oauth/start", {})
            query = parse_qs(urlparse(start["authorization_url"]).query)
            self.assertEqual(query["client_key"], ["test-client-key"])
            self.assertEqual(query["scope"], ["user_info"])
            self.assertNotIn("client_secret", query)
            state = query["state"][0]

            def save_fake_account(_connector, _code):
                repository = AccountRepository(self.db, TokenVault(key))
                return repository.upsert_account(
                    provider="douyin", platform_account_id="open-id",
                    display_name="Creator", scopes=["user_info"],
                    access_token="secret-access-token",
                )

            with patch("mediaforge.__main__.DouyinConnector.complete_authorization", save_fake_account):
                callback = self.base + "/oauth/douyin/callback?" + urlencode({"code": "one-time-code", "state": state})
                with urlopen(callback, timeout=3) as response:
                    self.assertEqual(response.status, 200)
                    self.assertTrue(response.geturl().endswith("/?douyin=connected"))

            _, inventory = self.request_json("/api/accounts")
            self.assertEqual(inventory["accounts"][0]["display_name"], "Creator")
            self.assertNotIn("secret-access-token", json.dumps(inventory))
            repository = AccountRepository(self.db, TokenVault(key))
            self.assertIsNone(repository.consume_oauth_transaction(state, "douyin"))

    def test_douyin_refresh_api_returns_metadata_only(self):
        key = TokenVault.generate_key()
        repository = AccountRepository(self.db, TokenVault(key))
        account = repository.upsert_account(
            provider="douyin", platform_account_id="refresh-api-id",
            display_name="Creator", scopes=["user_info"],
            access_token="old-private-token", refresh_token="refresh-private-token",
        )
        environment = {
            "MEDIAFORGE_TOKEN_ENCRYPTION_KEY": key,
            "MEDIAFORGE_DOUYIN_CLIENT_KEY": "client",
            "MEDIAFORGE_DOUYIN_CLIENT_SECRET": "secret",
            "MEDIAFORGE_DOUYIN_REDIRECT_URI": f"https://127.0.0.1:{self.server.server_port}/oauth/douyin/callback",
        }
        def fake_refresh(connector, account_id):
            return connector.accounts.update_tokens(
                account_id, "new-private-token", None, "2027-01-01T00:00:00Z",
            )
        with patch.dict(os.environ, environment, clear=True):
            with patch("mediaforge.__main__.DouyinConnector.refresh_account", fake_refresh):
                _, result = self.request_json(f"/api/accounts/{account['id']}/refresh", {})
        self.assertEqual(result["account"]["status"], "connected")
        self.assertNotIn("new-private-token", json.dumps(result))
        self.assertEqual(repository.get_tokens(account["id"])["access_token"], "new-private-token")

    def test_douyin_image_upload_and_confirmed_publish_are_idempotent(self):
        key = TokenVault.generate_key()
        redirect_uri = f"https://127.0.0.1:{self.server.server_port}/oauth/douyin/callback"
        environment = {
            "MEDIAFORGE_TOKEN_ENCRYPTION_KEY": key,
            "MEDIAFORGE_DOUYIN_CLIENT_KEY": "client",
            "MEDIAFORGE_DOUYIN_CLIENT_SECRET": "secret",
            "MEDIAFORGE_DOUYIN_REDIRECT_URI": redirect_uri,
            "MEDIAFORGE_DOUYIN_SCOPES": "user_info,video.create",
        }
        repository = AccountRepository(self.db, TokenVault(key))
        account = repository.upsert_account(
            provider="douyin", platform_account_id="publish-open-id",
            display_name="Creator", scopes=["user_info", "video.create"],
            access_token="publish-access-token", refresh_token="refresh-token",
        )
        png = b"\x89PNG\r\n\x1a\n" + b"test-image-bytes"
        import hashlib
        def fake_upload(_connector, account_id, filename, content_type, image_bytes):
            return {
                "image_id": "douyin-image-id", "width": 640, "height": 480,
                "filename": filename, "content_type": content_type,
                "sha256": hashlib.sha256(image_bytes).hexdigest(),
            }
        def fake_publish(account_id, text, image_ids):
            return {"item_id": "item-123", "video_id": "video-456"}
        with patch.dict(os.environ, environment, clear=True):
            upload_request = Request(
                self.base + f"/api/accounts/{account['id']}/douyin/images",
                data=png,
                headers={"Content-Type": "image/png", "X-File-Name": "cover.png"},
                method="POST",
            )
            with patch("mediaforge.__main__.DouyinConnector.upload_image", fake_upload):
                with urlopen(upload_request, timeout=3) as response:
                    uploaded = json.loads(response.read().decode())
            self.assertEqual(uploaded["media"]["provider_image_id"], "douyin-image-id")
            payload = {
                "confirm_publish": True,
                "idempotency_key": "client-request-123",
                "text": "Test caption #topic",
                "image_ids": ["douyin-image-id"],
            }
            publish_mock = Mock(side_effect=fake_publish)
            with patch("mediaforge.__main__.DouyinConnector.publish_image_text", publish_mock):
                status, result = self.request_json(
                    f"/api/accounts/{account['id']}/douyin/publish-image-text", payload,
                )
                self.assertEqual(status, 202)
                self.assertEqual(result["submission"]["status"], "submitted_for_review")
                self.assertEqual(result["submission"]["provider_item_id"], "item-123")
                self.assertNotIn("publish-access-token", json.dumps(result))
                status_again, repeated = self.request_json(
                    f"/api/accounts/{account['id']}/douyin/publish-image-text", payload,
                )
                self.assertEqual(status_again, 200)
                self.assertEqual(repeated["submission"]["id"], result["submission"]["id"])
                publish_mock.assert_called_once()

            _, history = self.request_json(f"/api/accounts/{account['id']}/publications")
            self.assertEqual(history["submissions"][0]["status"], "submitted_for_review")

    def test_douyin_publish_requires_explicit_confirmation(self):
        try:
            self.request_json("/api/accounts/1/douyin/publish-image-text", {
                "confirm_publish": False,
            })
        except HTTPError as exc:
            self.assertEqual(exc.code, 400)
        else:
            self.fail("publish API must reject requests without explicit confirmation")

    def test_uncertain_douyin_submission_requires_explicit_manual_resolution(self):
        repository = AccountRepository(self.db, TokenVault(TokenVault.generate_key()))
        account = repository.upsert_account(
            provider="douyin", platform_account_id="resolve-open-id",
            display_name="Creator", scopes=["user_info"],
            access_token="encrypted-token",
        )
        submission, _ = repository.begin_submission(
            account["id"], "douyin", "resolve-key", "e" * 64,
        )
        repository.update_submission(submission["id"], "unknown")
        status, result = self.request_json(
            f"/api/accounts/{account['id']}/publications/{submission['id']}/resolve",
            {"confirmed_not_published": True},
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["submission"]["status"], "failed")
        self.assertEqual(result["submission"]["error_code"], -1)

    def test_wechat_connect_stores_app_secret_encrypted_and_never_returns_it(self):
        key = TokenVault.generate_key()
        with patch.dict(os.environ, {"MEDIAFORGE_TOKEN_ENCRYPTION_KEY": key}, clear=True):
            with patch("mediaforge.wechat.WeChatConnector._obtain_token", return_value={
                "access_token": "wechat-access-token", "expires_at": "2027-01-01T00:00:00+00:00",
            }):
                status, result = self.request_json("/api/accounts/wechat/connect", {
                    "app_id": "wx-app-123",
                    "app_secret": "private-wechat-app-secret",
                    "display_name": "Test OA",
                })
        self.assertEqual(status, 201)
        account = result["account"]
        self.assertEqual(account["provider"], "wechat_official_account")
        self.assertNotIn("access_token", json.dumps(result))
        self.assertNotIn("private-wechat-app-secret", json.dumps(result))
        repository = AccountRepository(self.db, TokenVault(key))
        self.assertEqual(repository.get_provider_credential(account["id"], "app_secret"), "private-wechat-app-secret")

    def test_wechat_draft_publish_and_status_api_are_idempotent(self):
        key = TokenVault.generate_key()
        repository = AccountRepository(self.db, TokenVault(key))
        account = repository.upsert_account(
            provider="wechat_official_account", platform_account_id="wx-publish-api",
            display_name="Test OA", scopes=["direct_api"],
            access_token="encrypted-wechat-access", expires_at="2027-01-01T00:00:00+00:00",
        )
        repository.save_provider_credential(account["id"], "app_secret", "wechat-secret")
        repository.save_uploaded_media(account["id"], "thumb-media", "cover.jpg", "wechat_thumb_jpeg", "a" * 64)
        with patch.dict(os.environ, {"MEDIAFORGE_TOKEN_ENCRYPTION_KEY": key}, clear=True):
            def fake_create_draft(_connector, account_id, article):
                return repository.save_wechat_draft(account_id, "draft-media", article["title"])
            with patch("mediaforge.wechat.WeChatConnector.create_draft", fake_create_draft):
                status, draft_result = self.request_json(
                    f"/api/accounts/{account['id']}/wechat/drafts",
                    {"title": "Article", "content": "<p>Body</p>", "thumb_media_id": "thumb-media"},
                )
            self.assertEqual(status, 201)
            self.assertEqual(draft_result["draft"]["media_id"], "draft-media")
            _, drafts = self.request_json(f"/api/accounts/{account['id']}/wechat/drafts")
            self.assertEqual(drafts["drafts"][0]["media_id"], "draft-media")

            def fake_submit(account_id, media_id):
                return {"media_id": media_id, "publish_id": "publish-abc", "msg_data_id": "msg-abc"}
            publish_mock = Mock(side_effect=fake_submit)
            payload = {
                "confirm_publish": True,
                "idempotency_key": "wechat-publish-key",
                "media_id": "draft-media",
            }
            with patch("mediaforge.wechat.WeChatConnector.submit_publish", publish_mock):
                status, result = self.request_json(f"/api/accounts/{account['id']}/wechat/publish", payload)
                self.assertEqual(status, 202)
                self.assertEqual(result["submission"]["provider_video_id"], "publish-abc")
                status_again, repeated = self.request_json(f"/api/accounts/{account['id']}/wechat/publish", payload)
                self.assertEqual(status_again, 200)
                self.assertEqual(repeated["submission"]["id"], result["submission"]["id"])
                publish_mock.assert_called_once()

            with patch("mediaforge.wechat.WeChatConnector.get_publish_status", return_value={
                "publish_id": "publish-abc", "publish_status": 0,
                "status_label": "published", "article_urls": ["https://mp.weixin.qq.com/s/test"],
                "fail_idx": [],
            }):
                status, result = self.request_json(
                    f"/api/accounts/{account['id']}/wechat/publish-status",
                    {"publish_id": "publish-abc"},
                )
            self.assertEqual(status, 200)
            self.assertEqual(result["publish"]["status_label"], "published")

    def test_wechat_analytics_endpoint_returns_provider_metrics_for_connected_account(self):
        key = TokenVault.generate_key()
        repository = AccountRepository(self.db, TokenVault(key))
        account = repository.upsert_account(
            provider="wechat_official_account", platform_account_id="wx-analytics",
            display_name="Analytics Test OA", scopes=["direct_api"],
            access_token="encrypted-analytics-token", expires_at="2027-01-01T00:00:00+00:00",
        )
        repository.save_provider_credential(account["id"], "app_secret", "analytics-secret")
        report = {
            "report_type": "account_summary",
            "begin_date": "2026-12-01",
            "end_date": "2026-12-07",
            "list": [{"ref_date": "2026-12-01", "msgid": "123_1", "detail": {"read_user": 321}}],
            "is_delay": "false",
            "notice": "Raw provider metrics",
        }
        url = (
            self.base + f"/api/accounts/{account['id']}/wechat/analytics"
            "?report_type=account_summary&begin_date=2026-12-01&end_date=2026-12-07"
        )
        with patch.dict(os.environ, {"MEDIAFORGE_TOKEN_ENCRYPTION_KEY": key}, clear=True), \
             patch("mediaforge.__main__.WeChatConnector.get_analytics", return_value=report) as analytics:
            with urlopen(url, timeout=3) as response:
                result = json.loads(response.read().decode())
        self.assertEqual(result["analytics"]["list"][0]["detail"]["read_user"], 321)
        self.assertEqual(result["analytics"]["is_delay"], "false")
        analytics.assert_called_once_with(account["id"], "account_summary", "2026-12-01", "2026-12-07")

    def test_wechat_analytics_permission_failure_is_reported_as_permission_not_zero(self):
        key = TokenVault.generate_key()
        repository = AccountRepository(self.db, TokenVault(key))
        account = repository.upsert_account(
            provider="wechat_official_account", platform_account_id="wx-no-analytics",
            display_name="No Analytics OA", scopes=["direct_api"],
            access_token="encrypted-access", expires_at="2027-01-01T00:00:00+00:00",
        )
        repository.save_provider_credential(account["id"], "app_secret", "analytics-secret")
        url = (
            self.base + f"/api/accounts/{account['id']}/wechat/analytics"
            "?report_type=daily_read&begin_date=2026-12-01&end_date=2026-12-01"
        )
        with patch.dict(os.environ, {"MEDIAFORGE_TOKEN_ENCRYPTION_KEY": key}, clear=True), \
             patch("mediaforge.__main__.WeChatConnector.get_analytics",
                   side_effect=WeChatError("provider permission denied", error_code=48001)):
            with self.assertRaises(HTTPError) as ctx:
                urlopen(url, timeout=3)
        self.assertEqual(ctx.exception.code, 403)
        payload = json.loads(ctx.exception.read().decode())
        self.assertIn("不具备此数据统计权限", payload["error"])
        self.assertEqual(payload["errcode"], 48001)

    def test_wechat_analytics_rejects_non_wechat_accounts_and_missing_parameters(self):
        key = TokenVault.generate_key()
        repository = AccountRepository(self.db, TokenVault(key))
        account = repository.upsert_account(
            provider="douyin", platform_account_id="douyin-analytics",
            display_name="Not WeChat", scopes=["user_info"],
            access_token="encrypted-access", expires_at="2027-01-01T00:00:00+00:00",
        )
        with patch.dict(os.environ, {"MEDIAFORGE_TOKEN_ENCRYPTION_KEY": key}, clear=True):
            with self.assertRaises(HTTPError) as wrong_account:
                urlopen(self.base + f"/api/accounts/{account['id']}/wechat/analytics?report_type=daily_read&begin_date=2026-12-01&end_date=2026-12-01", timeout=3)
            self.assertEqual(wrong_account.exception.code, 404)
            with self.assertRaises(HTTPError) as missing:
                urlopen(self.base + f"/api/accounts/{account['id']}/wechat/analytics", timeout=3)
            self.assertEqual(missing.exception.code, 400)

    def test_add_source_and_list_sources(self):
        status, result = self.request_json("/api/sources", {
            "name": "Example", "url": "https://example.org/feed.xml"
        })
        self.assertEqual(status, 201)
        self.assertEqual(result["source"]["name"], "Example")
        _, listed = self.request_json("/api/sources")
        self.assertEqual(len(listed["sources"]), 1)

    def test_invalid_source_url_is_rejected(self):
        req = Request(self.base + "/api/sources",
                      data=json.dumps({"name": "bad", "url": "file:///etc/passwd"}).encode(),
                      headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as ctx:
            urlopen(req, timeout=3)
        self.assertEqual(ctx.exception.code, 400)

    def test_duplicate_source_is_rejected_as_client_error(self):
        payload = json.dumps({"name": "Duplicate", "url": "https://example.org/unique.xml"}).encode()
        headers = {"Content-Type": "application/json"}
        with urlopen(Request(self.base + "/api/sources", data=payload, headers=headers), timeout=3):
            pass
        with self.assertRaises(HTTPError) as ctx:
            urlopen(Request(self.base + "/api/sources", data=payload, headers=headers), timeout=3)
        self.assertEqual(ctx.exception.code, 400)

    def test_items_endpoint(self):
        _, result = self.request_json("/api/items?limit=10")
        self.assertEqual(result["items"], [])

    def test_profile_read_and_update(self):
        _, initial = self.request_json("/api/profile")
        self.assertEqual(initial["profile"]["niche"], "")
        req = Request(self.base + "/api/profile",
                      data=json.dumps({"niche": "AI", "keywords": ["Agent"]}).encode(),
                      headers={"Content-Type": "application/json"}, method="PUT")
        with urlopen(req, timeout=3) as response:
            updated = json.loads(response.read().decode())
        self.assertEqual(updated["profile"]["niche"], "AI")
        self.assertEqual(updated["profile"]["keywords"], ["Agent"])

    def test_topic_generation_endpoint(self):
        _, result = self.request_json("/api/topics/generate", {"limit": 20})
        self.assertEqual(result["generated"], 0)
        _, listed = self.request_json("/api/topics")
        self.assertEqual(listed["topics"], [])

    def test_article_import_and_analysis_endpoints(self):
        status, result = self.request_json("/api/articles/import", {"articles": [
            {"title": "Test article", "content": "<p>AI tools are useful.</p>"}
        ]})
        self.assertEqual(status, 201)
        self.assertEqual(result["inserted"], 1)
        _, articles = self.request_json("/api/articles")
        self.assertEqual(len(articles["articles"]), 1)
        _, analysis = self.request_json("/api/profile/analysis")
        self.assertEqual(analysis["analysis"]["sample_count"], 1)
        _, exported = self.request_json("/api/articles/export?format=json")
        self.assertEqual(exported["articles"][0]["title"], "Test article")
        self.assertIn("content_text", exported["articles"][0])
        reimport_status, reimported = self.request_json("/api/articles/import", exported)
        self.assertEqual(reimport_status, 201)
        self.assertEqual(reimported["inserted"], 0)
        self.assertEqual(reimported["duplicates"], 1)
        with urlopen(self.base + "/api/articles/export?format=markdown", timeout=3) as response:
            markdown_export = response.read().decode()
        self.assertIn("Test article", markdown_export)
        self.assertIn("AI tools are useful", markdown_export)

    def test_topic_status_update_and_filter_endpoints(self):
        db = self.server.service.db
        source = db.add_source("Topic API", "https://topic-api.example/feed.xml")
        db.save_items(source["id"], [{
            "title": "AI platform news", "url": "https://topic-api.example/story",
            "canonical_url": "https://topic-api.example/story", "summary": "AI update",
            "author": "", "published_at": None, "fetched_at": "2026-12-25T00:00:00Z",
            "content_hash": "topic-api-test",
        }])
        from mediaforge.topics import TopicEngine
        TopicEngine(db).generate()
        topic_id = db.list_topics()[0]["id"]
        req = Request(self.base + f"/api/topics/{topic_id}",
                      data=json.dumps({"status": "saved"}).encode(),
                      headers={"Content-Type": "application/json"}, method="PUT")
        with urlopen(req, timeout=3) as response:
            updated = json.loads(response.read().decode())
        self.assertEqual(updated["topic"]["status"], "saved")
        _, filtered = self.request_json("/api/topics?status=saved")
        self.assertEqual(len(filtered["topics"]), 1)
        req = Request(self.base + "/api/topics?status=invalid")
        with self.assertRaises(HTTPError) as ctx:
            urlopen(req, timeout=3)
        self.assertEqual(ctx.exception.code, 400)

    def test_dashboard_summary_and_item_search(self):
        db = self.server.service.db
        source = db.add_source("Search feed", "https://search.example/feed")
        db.save_items(source["id"], [{
            "title": "Agent productivity update", "url": "https://search.example/story",
            "canonical_url": "https://search.example/story", "summary": "New AI workflow",
            "author": "", "published_at": None, "fetched_at": "2026-12-25T10:00:00Z",
            "content_hash": "search-api-test",
        }])
        _, summary = self.request_json("/api/dashboard/summary")
        self.assertEqual(summary["items_total"], 1)
        _, results = self.request_json("/api/items?q=productivity")
        self.assertEqual(len(results["items"]), 1)
        self.assertEqual(results["items"][0]["title"], "Agent productivity update")

    def test_source_enable_disable_endpoint(self):
        _, added = self.request_json("/api/sources", {
            "name": "Toggle feed", "url": "https://toggle.example/feed.xml"
        })
        source_id = added["source"]["id"]
        req = Request(self.base + f"/api/sources/{source_id}",
                      data=json.dumps({"enabled": False}).encode(),
                      headers={"Content-Type": "application/json"}, method="PUT")
        with urlopen(req, timeout=3) as response:
            updated = json.loads(response.read().decode())
        self.assertEqual(updated["source"]["enabled"], 0)
        _, sources = self.request_json("/api/sources")
        self.assertEqual(sources["sources"][0]["enabled"], 0)

    def test_opml_import_and_export_endpoints(self):
        opml = '<opml version="2.0"><body><outline text="One" xmlUrl="https://one.example/feed"/><outline text="Two" xmlUrl="https://two.example/feed"/></body></opml>'
        status, imported = self.request_json("/api/sources/import-opml", {"opml": opml})
        self.assertEqual(status, 201)
        self.assertEqual(imported["added"], 2)
        _, duplicate = self.request_json("/api/sources/import-opml", {"opml": opml})
        self.assertEqual(duplicate["duplicates"], 2)
        with urlopen(self.base + "/api/sources/export-opml", timeout=3) as response:
            root = ET.fromstring(response.read())
        self.assertEqual(len(root.findall(".//outline")), 2)

    def test_platform_registry_endpoint(self):
        _, result = self.request_json("/api/platforms")
        ids = {item["id"] for item in result["platforms"]}
        self.assertIn("wechat", ids)
        self.assertIn("xiaohongshu", ids)
        self.assertIn("zhihu", ids)

    def test_ai_profile_analysis_is_opt_in_and_does_not_overwrite_profile(self):
        db = self.server.service.db
        db.save_creator_articles([{
            "title": "AI writing", "source_url": "", "platform": "wechat",
            "content_text": "AI tools can improve writing workflows.",
            "content_hash": "profile-analysis-test", "character_count": 42,
        }])
        fake_client = SimpleNamespace(config=SimpleNamespace(model="mock-model"))
        suggestion = {"niche": "AI tools", "audience": "Practical learners",
                       "tone": "Direct", "keywords": ["AI"], "excluded_keywords": [],
                       "evidence": [], "confidence": "medium", "caveats": []}
        with patch("mediaforge.__main__.OpenAICompatibleClient", return_value=fake_client), \
             patch("mediaforge.__main__.analyze_creator_profile", return_value=suggestion):
            status, result = self.request_json("/api/profile/analyze", {})
        self.assertEqual(status, 200)
        self.assertEqual(result["suggestion"]["niche"], "AI tools")
        self.assertIn("不会自动覆盖", result["notice"])
        _, profile = self.request_json("/api/profile")
        self.assertEqual(profile["profile"]["niche"], "")

    def test_ai_status_does_not_require_or_expose_credentials(self):
        with patch.dict(os.environ, {
            "MEDIAFORGE_AI_BASE_URL": "",
            "MEDIAFORGE_AI_MODEL": "",
            "MEDIAFORGE_AI_API_KEY": "do-not-return-this",
        }):
            _, result = self.request_json("/api/ai/status")
        self.assertFalse(result["configured"])
        self.assertNotIn("do-not-return-this", json.dumps(result))

    def test_draft_generation_requires_provider_configuration(self):
        with patch.dict(os.environ, {
            "MEDIAFORGE_AI_BASE_URL": "",
            "MEDIAFORGE_AI_MODEL": "",
            "MEDIAFORGE_AI_API_KEY": "",
        }):
            req = Request(self.base + "/api/drafts/generate",
                          data=json.dumps({"topic_id": 1}).encode(),
                          headers={"Content-Type": "application/json"})
            with self.assertRaises(HTTPError) as ctx:
                urlopen(req, timeout=3)
        self.assertEqual(ctx.exception.code, 503)

    def test_draft_generation_saves_model_output(self):
        db = self.server.service.db
        source = db.add_source("Draft source", "https://draft.example/feed.xml")
        db.save_items(source["id"], [{
            "title": "AI model launch",
            "url": "https://draft.example/story",
            "canonical_url": "https://draft.example/story",
            "summary": "Source excerpt",
            "author": "Publisher",
            "published_at": "2026-12-25T10:00:00Z",
            "fetched_at": "2026-12-25T10:00:00Z",
            "content_hash": "draft-api-test",
        }])
        from mediaforge.topics import TopicEngine
        TopicEngine(db).generate()
        topic_id = db.list_topics()[0]["id"]
        fake_client = SimpleNamespace(config=SimpleNamespace(model="mock-model"))
        with patch("mediaforge.__main__.OpenAICompatibleClient", return_value=fake_client), \
             patch("mediaforge.__main__.generate_article_draft", return_value="# Draft title\n\nDraft body"):
            status, result = self.request_json("/api/drafts/generate", {"topic_id": topic_id})
        self.assertEqual(status, 201)
        self.assertEqual(result["draft"]["model"], "mock-model")
        self.assertIn("Draft body", result["draft"]["body_markdown"])
        _, drafts = self.request_json("/api/drafts")
        self.assertGreaterEqual(len(drafts["drafts"]), 1)
        with patch("mediaforge.__main__.OpenAICompatibleClient", return_value=fake_client), \
             patch("mediaforge.__main__.generate_platform_variant", return_value="Xiaohongshu card copy"):
            variant_status, variant_result = self.request_json(
                f"/api/drafts/{result['draft']['id']}/variants",
                {"platform": "xiaohongshu"},
            )
        self.assertEqual(variant_status, 201)
        self.assertEqual(variant_result["variant"]["platform"], "xiaohongshu")
        _, variants = self.request_json(f"/api/drafts/{result['draft']['id']}/variants")
        self.assertEqual(len(variants["variants"]), 1)
        variant_id = variant_result["variant"]["id"]
        with urlopen(self.base + f"/api/draft-variants/{variant_id}/export", timeout=3) as response:
            self.assertIn("Xiaohongshu card copy", response.read().decode())
        with patch("mediaforge.__main__.OpenAICompatibleClient", return_value=fake_client), \
             patch("mediaforge.__main__.generate_platform_variant", return_value="## WeChat heading\n\nBody"):
            _, wechat_variant = self.request_json(
                f"/api/drafts/{result['draft']['id']}/variants", {"platform": "wechat"})
        with urlopen(self.base + f"/api/draft-variants/{wechat_variant['variant']['id']}/export?format=html", timeout=3) as response:
            html_export = response.read().decode()
        self.assertIn("<html", html_export)
        self.assertIn("<h2", html_export)
        draft_id = result["draft"]["id"]
        update_req = Request(self.base + f"/api/drafts/{draft_id}",
            data=json.dumps({"title": "Edited title", "body_markdown": "# Edited\nUpdated body"}).encode(),
            headers={"Content-Type": "application/json"}, method="PUT")
        with urlopen(update_req, timeout=3) as response:
            updated = json.loads(response.read().decode())
        self.assertEqual(updated["draft"]["title"], "Edited title")
        _, revisions = self.request_json(f"/api/drafts/{draft_id}/revisions")
        self.assertEqual(len(revisions["revisions"]), 1)
        with urlopen(self.base + f"/api/drafts/{draft_id}/export", timeout=3) as response:
            exported_md = response.read().decode()
            self.assertTrue(exported_md.startswith("# Edited title\n\n"), exported_md[:80])
            self.assertIn("Updated body", exported_md)


    def test_normalized_creator_analytics_import_deduplicates_and_filters(self):
        records = [
            {"platform": "wechat", "account_label": "科技观察", "date": "2026-12-20",
             "post_id": "wx-1", "post_title": "AI 工具观察", "metric": "阅读量",
             "value": 1250, "source": "wechat_export"},
            {"platform": "douyin", "account_label": "科技观察", "date": "2026-12-20",
             "post_id": "dy-1", "post_title": "AI 工具观察", "metric": "likes",
             "value": 86, "source": "creator_center_export"},
        ]
        status, first = self.request_json("/api/analytics/import", {"records": records})
        self.assertEqual(status, 201)
        self.assertEqual(first["import"]["inserted"], 2)
        status, second = self.request_json("/api/analytics/import", {"records": records})
        self.assertEqual(status, 201)
        self.assertEqual(second["import"]["inserted"], 0)
        self.assertEqual(second["import"]["duplicates"], 2)
        with urlopen(self.base + "/api/analytics?platform=wechat&start_date=2026-12-01&end_date=2026-12-31") as response:
            result = json.loads(response.read().decode())
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["records"][0]["metric_name"], "reads")
        self.assertEqual(result["records"][0]["metric_value"], 1250)
        self.assertEqual(result["records"][0]["metric_unit"], "次")

    def test_creator_analytics_performance_endpoint_groups_like_for_like_records(self):
        records = [
            {"platform": "wechat", "account_label": "账号 A", "date": "2026-12-20",
             "post_id": "wx-1", "post_title": "AI 工具", "metric": "阅读量", "value": 100},
            {"platform": "wechat", "account_label": "账号 A", "date": "2026-12-21",
             "post_id": "wx-1", "post_title": "AI 工具", "metric": "阅读量", "value": 150},
            {"platform": "wechat", "account_label": "账号 A", "date": "2026-12-21",
             "post_id": "wx-1", "post_title": "AI 工具", "metric": "阅读人数", "value": 80},
            {"platform": "douyin", "account_label": "账号 A", "date": "2026-12-21",
             "post_id": "dy-1", "post_title": "AI 工具", "metric": "播放量", "value": 900},
        ]
        self.request_json("/api/analytics/import", {"records": records})
        _, report = self.request_json(
            "/api/analytics/performance?start_date=2026-12-20&end_date=2026-12-21"
        )
        self.assertEqual(report["observation_count"], 4)
        self.assertEqual(len(report["metric_groups"]), 3)
        reads = next(item for item in report["metric_groups"]
                     if item["platform"] == "wechat" and item["metric_name"] == "reads")
        self.assertEqual(reads["observations"], 2)
        self.assertEqual(reads["average_value"], 125)
        self.assertEqual(len(report["post_performance"]), 3)
        self.assertIn("不会将账号级数据归因", report["notice"])

        with self.assertRaises(HTTPError) as invalid:
            urlopen(self.base + "/api/analytics/performance?start_date=20261220")
        self.assertEqual(invalid.exception.code, 400)

    def test_normalized_creator_analytics_rejects_bad_platform_dates_and_metric_values(self):
        invalid_records = [
            {"platform": "unknown", "date": "2026-12-20", "metric": "views", "value": 1},
            {"platform": "wechat", "date": "2026-02-30", "metric": "views", "value": 1},
            {"platform": "wechat", "date": "2026-12-20", "metric": "views", "value": -1},
            {"platform": "wechat", "date": "2026-12-20", "metric": "views", "value": True},
            {"platform": "wechat", "date": "2026-12-20", "metric": "unknown_metric", "value": 1},
        ]
        for record in invalid_records:
            with self.subTest(record=record):
                with self.assertRaises(HTTPError) as ctx:
                    self.request_json("/api/analytics/import", {"records": [record]})
                self.assertEqual(ctx.exception.code, 400)
        with self.assertRaises(HTTPError) as wrong_range:
            urlopen(self.base + "/api/analytics?start_date=2026-12-31&end_date=2026-12-01")
        self.assertEqual(wrong_range.exception.code, 400)

    def test_api_rejects_dns_rebinding_host_header(self):
        req = Request(self.base + "/api/health", headers={"Host": "attacker.example"})
        with self.assertRaises(HTTPError) as ctx:
            urlopen(req, timeout=3)
        self.assertEqual(ctx.exception.code, 403)

    def test_api_rejects_cross_origin_browser_requests(self):
        req = Request(self.base + "/api/health", headers={
            "Origin": "https://attacker.example"
        })
        with self.assertRaises(HTTPError) as ctx:
            urlopen(req, timeout=3)
        self.assertEqual(ctx.exception.code, 403)

    def test_owner_session_login_protects_workspace_and_rejects_cross_site_writes(self):
        self.server.auth_token = "owner-session-test-secret"
        self.server.login_password = "correct-horse-battery-staple"
        try:
            payload = json.dumps({"password": "correct-horse-battery-staple"}).encode()
            login = Request(
                self.base + "/api/auth/login",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Origin": self.base,
                },
                method="POST",
            )
            with urlopen(login, timeout=3) as response:
                self.assertEqual(response.status, 200)
                cookie_header = response.headers.get("Set-Cookie", "")
            self.assertIn("mediaforge_session=", cookie_header)
            self.assertIn("HttpOnly", cookie_header)
            self.assertIn("SameSite=Strict", cookie_header)

            cookie = cookie_header.split(";", 1)[0]
            unauthorized = Request(self.base + "/api/sources")
            with self.assertRaises(HTTPError) as denied:
                urlopen(unauthorized, timeout=3)
            self.assertEqual(denied.exception.code, 401)

            authenticated = Request(
                self.base + "/api/sources",
                headers={"Cookie": cookie},
            )
            with urlopen(authenticated, timeout=3) as response:
                self.assertEqual(response.status, 200)

            payload = json.dumps({"name": "Session Source", "url": "https://example.org/feed.xml"}).encode()
            cross_site = Request(
                self.base + "/api/sources",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Cookie": cookie,
                    "Origin": "https://attacker.example",
                },
                method="POST",
            )
            with self.assertRaises(HTTPError) as blocked:
                urlopen(cross_site, timeout=3)
            self.assertEqual(blocked.exception.code, 403)

            same_site = Request(
                self.base + "/api/sources",
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Cookie": cookie,
                    "Origin": self.base,
                },
                method="POST",
            )
            with urlopen(same_site, timeout=3) as response:
                self.assertEqual(response.status, 201)
        finally:
            self.server.auth_token = ""
            self.server.login_password = ""

    def test_public_health_probe_does_not_expose_protected_api(self):
        with urlopen(self.base + "/healthz", timeout=3) as response:
            self.assertEqual(response.status, 200)
        self.server.auth_token = "health-test-secret"
        try:
            with self.assertRaises(HTTPError) as denied:
                urlopen(self.base + "/api/health", timeout=3)
            self.assertEqual(denied.exception.code, 401)
        finally:
            self.server.auth_token = ""

    def test_api_requires_bearer_token_when_configured(self):
        self.server.auth_token = "test-secret-token"
        try:
            req = Request(self.base + "/api/health")
            with self.assertRaises(HTTPError) as ctx:
                urlopen(req, timeout=3)
            self.assertEqual(ctx.exception.code, 401)
            req = Request(self.base + "/api/health", headers={
                "Authorization": "Bearer test-secret-token"
            })
            with urlopen(req, timeout=3) as response:
                self.assertEqual(response.status, 200)
        finally:
            self.server.auth_token = ""

    def test_non_loopback_bind_requires_auth_token(self):
        with self.assertRaises(RuntimeError):
            ensure_safe_bind("0.0.0.0", "")
        ensure_safe_bind("0.0.0.0", "configured-secret")
        ensure_safe_bind("0.0.0.0", "", allow_local_container_bind=True)
        ensure_safe_bind("127.0.0.1", "")

if __name__ == "__main__":
    unittest.main()
