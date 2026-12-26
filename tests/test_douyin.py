import json
import os
import unittest
from unittest.mock import patch
from urllib.error import URLError
from urllib.parse import parse_qs, urlparse

from mediaforge.accounts import AccountRepository, TokenVault
from mediaforge.douyin import DouyinConfig, DouyinConnector, DouyinError
from mediaforge.storage import Database


class FakeResponse:
    def __init__(self, value):
        self.payload = json.dumps(value).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, size=-1):
        return self.payload[:size]


class FakeOpener:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append((request, timeout))
        return FakeResponse(self.responses.pop(0))


class DouyinConnectorTests(unittest.TestCase):
    def setUp(self):
        self.config = DouyinConfig(
            client_key="client-key",
            client_secret="client-secret",
            redirect_uri="https://mediaforge.example/oauth/douyin/callback",
            scopes=("user_info",),
        )
        self.db = Database(":memory:")
        self.repo = AccountRepository(self.db, TokenVault(TokenVault.generate_key()))

    def test_environment_config_requires_exact_https_callback_and_allowed_scopes(self):
        env = {
            "MEDIAFORGE_DOUYIN_CLIENT_KEY": "key",
            "MEDIAFORGE_DOUYIN_CLIENT_SECRET": "secret",
            "MEDIAFORGE_DOUYIN_REDIRECT_URI": "https://mediaforge.example/oauth/douyin/callback",
            "MEDIAFORGE_DOUYIN_SCOPES": "user_info,video.create",
        }
        with patch.dict(os.environ, env, clear=True):
            config = DouyinConfig.from_env()
        self.assertEqual(config.scopes, ("user_info", "video.create"))
        with patch.dict(os.environ, {**env, "MEDIAFORGE_DOUYIN_REDIRECT_URI": "http://mediaforge.example/oauth/douyin/callback"}, clear=True):
            with self.assertRaises(DouyinError):
                DouyinConfig.from_env()
        with patch.dict(os.environ, {**env, "MEDIAFORGE_DOUYIN_SCOPES": "user_info,unknown.scope"}, clear=True):
            with self.assertRaises(DouyinError):
                DouyinConfig.from_env()

    def test_authorization_url_uses_provider_code_flow_and_state(self):
        url = self.config.authorization_url("random-state")
        query = parse_qs(urlparse(url).query)
        self.assertEqual(urlparse(url).netloc, "open.douyin.com")
        self.assertEqual(query["response_type"], ["code"])
        self.assertEqual(query["client_key"], ["client-key"])
        self.assertEqual(query["state"], ["random-state"])
        self.assertEqual(query["scope"], ["user_info"])
        self.assertNotIn("client_secret", query)

    def test_exchange_and_user_profile_save_only_encrypted_tokens(self):
        opener = FakeOpener([
            {"data": {
                "error_code": 0, "access_token": "private-access",
                "refresh_token": "private-refresh", "open_id": "douyin-open-id",
                "expires_in": "86400", "scope": "user_info",
            }, "message": "success"},
            {"data": {
                "error_code": 0, "open_id": "douyin-open-id",
                "nickname": "Creator", "avatar": "https://example.org/avatar.png",
            }, "message": "success"},
        ])
        connector = DouyinConnector(self.config, self.repo, opener=opener)
        account = connector.complete_authorization("one-time-code")
        self.assertEqual(account["provider"], "douyin")
        self.assertEqual(account["platform_account_id"], "douyin-open-id")
        self.assertEqual(account["display_name"], "Creator")
        self.assertNotIn("access_token", account)
        self.assertEqual(self.repo.get_tokens(account["id"])["access_token"], "private-access")
        self.assertEqual(len(opener.requests), 2)
        self.assertEqual(opener.requests[0][1], 10)

    def test_refresh_rotates_access_token_and_preserves_refresh_token(self):
        account = self.repo.upsert_account(
            provider="douyin", platform_account_id="refresh-id", display_name="Creator",
            scopes=["user_info"], access_token="old-access", refresh_token="long-lived-refresh",
        )
        opener = FakeOpener([{
            "data": {"error_code": 0, "access_token": "new-access", "expires_in": "86400"},
            "message": "success",
        }])
        connector = DouyinConnector(self.config, self.repo, opener=opener)
        updated = connector.refresh_account(account["id"])
        tokens = self.repo.get_tokens(account["id"])
        self.assertEqual(tokens["access_token"], "new-access")
        self.assertEqual(tokens["refresh_token"], "long-lived-refresh")
        self.assertEqual(updated["status"], "connected")
        self.assertIsNotNone(updated["expires_at"])

    def test_expired_refresh_token_marks_account_expired(self):
        account = self.repo.upsert_account(
            provider="douyin", platform_account_id="expired-id", display_name="Creator",
            scopes=["user_info"], access_token="old-access", refresh_token="expired-refresh",
        )
        opener = FakeOpener([{
            "data": {"error_code": 10010},
            "message": "refresh token expired",
        }])
        connector = DouyinConnector(self.config, self.repo, opener=opener)
        with self.assertRaises(DouyinError):
            connector.refresh_account(account["id"])
        self.assertEqual(self.repo.get_account(account["id"])["status"], "expired")

    def test_upload_image_uses_authorized_scope_and_multipart_binary(self):
        account = self.repo.upsert_account(
            provider="douyin", platform_account_id="publish-id", display_name="Creator",
            scopes=["user_info", "video.create"],
            access_token="image-access-token", refresh_token="refresh",
        )
        png = b"\x89PNG\r\n\x1a\n" + b"valid-image-payload"
        opener = FakeOpener([{
            "data": {"error_code": 0, "image": {"image_id": "uploaded-image-id", "width": 640, "height": 480}},
            "extra": {"error_code": 0},
        }])
        connector = DouyinConnector(self.config, self.repo, opener=opener)
        result = connector.upload_image(account["id"], "cover.png", "image/png", png)
        self.assertEqual(result["image_id"], "uploaded-image-id")
        request, timeout = opener.requests[0]
        self.assertEqual(timeout, 30)
        self.assertEqual(urlparse(request.full_url).path, "/image/upload/")
        self.assertNotIn("open_id", parse_qs(urlparse(request.full_url).query))
        self.assertEqual(request.headers.get("Access-token"), "image-access-token")
        self.assertIn(b'name="image"', request.data)
        self.assertIn(png, request.data)

    def test_upload_image_rejects_bad_magic_and_missing_publish_scope(self):
        account = self.repo.upsert_account(
            provider="douyin", platform_account_id="read-only-id", display_name="Creator",
            scopes=["user_info"], access_token="read-token",
        )
        connector = DouyinConnector(self.config, self.repo, opener=FakeOpener([]))
        with self.assertRaises(DouyinError):
            connector.upload_image(account["id"], "x.png", "image/png", b"not-a-png")
        account2 = self.repo.upsert_account(
            provider="douyin", platform_account_id="bad-png-id", display_name="Creator",
            scopes=["user_info", "video.create"], access_token="write-token",
        )
        with self.assertRaises(ValueError):
            connector.upload_image(account2["id"], "x.png", "image/png", b"not-a-png")

    def test_publish_image_text_uses_uploaded_ids_and_returns_review_identifiers(self):
        account = self.repo.upsert_account(
            provider="douyin", platform_account_id="publish-id-2", display_name="Creator",
            scopes=["user_info", "video.create"],
            access_token="publish-access-token",
        )
        self.repo.save_uploaded_media(account["id"], "img-1", "one.png", "image/png", "a" * 64)
        opener = FakeOpener([{
            "data": {"error_code": 0, "item_id": "item-123", "video_id": "video-456"},
            "extra": {"error_code": 0},
        }])
        connector = DouyinConnector(self.config, self.repo, opener=opener)
        result = connector.publish_image_text(account["id"], "A caption #topic", ["img-1"])
        self.assertEqual(result["item_id"], "item-123")
        request, _ = opener.requests[0]
        payload = json.loads(request.data.decode())
        self.assertEqual(payload["image_list"], ["img-1"])
        self.assertNotIn("private_status", payload)
        self.assertEqual(request.headers.get("Access-token"), "publish-access-token")
        self.assertEqual(urlparse(request.full_url).path, "/image_text/create/")
        self.assertEqual(parse_qs(urlparse(request.full_url).query)["open_id"], ["publish-id-2"])

    def test_publish_image_text_rejects_missing_scope_and_invalid_payload(self):
        account = self.repo.upsert_account(
            provider="douyin", platform_account_id="read-only-id-2", display_name="Creator",
            scopes=["user_info"], access_token="read-token",
        )
        connector = DouyinConnector(self.config, self.repo, opener=FakeOpener([]))
        with self.assertRaises(DouyinError):
            connector.publish_image_text(account["id"], "caption", ["img-1"])
        writable = self.repo.upsert_account(
            provider="douyin", platform_account_id="writable-id", display_name="Creator",
            scopes=["video.create"], access_token="write-token",
        )
        with self.assertRaises(ValueError):
            connector.publish_image_text(writable["id"], "", ["img-1"])

    def test_uploaded_media_ownership_and_publication_idempotency(self):
        account = self.repo.upsert_account(
            provider="douyin", platform_account_id="idempotent-id", display_name="Creator",
            scopes=["user_info", "video.create"], access_token="token",
        )
        self.repo.save_uploaded_media(account["id"], "image-id", "cover.png", "image/png", "a" * 64)
        self.assertTrue(self.repo.owns_uploaded_media(account["id"], ["image-id"]))
        self.assertFalse(self.repo.owns_uploaded_media(account["id"], ["other-image"]))
        first, created = self.repo.begin_submission(account["id"], "douyin", "request-1", "b" * 64)
        self.assertTrue(created)
        repeated, created_again = self.repo.begin_submission(account["id"], "douyin", "request-1", "b" * 64)
        self.assertFalse(created_again)
        self.assertEqual(repeated["id"], first["id"])
        with self.assertRaises(ValueError):
            self.repo.begin_submission(account["id"], "douyin", "request-1", "c" * 64)
        saved = self.repo.update_submission(first["id"], "submitted_for_review", provider_item_id="item")
        self.assertEqual(saved["status"], "submitted_for_review")
        self.assertEqual(self.repo.list_submissions(account["id"])[0]["provider_item_id"], "item")

    def test_uncertain_submission_can_only_be_resolved_for_owning_account(self):
        account = self.repo.upsert_account(
            provider="douyin", platform_account_id="uncertain-id", display_name="Creator",
            scopes=["user_info", "video.create"], access_token="token",
        )
        submission, created = self.repo.begin_submission(
            account["id"], "douyin", "uncertain-key", "d" * 64,
        )
        self.assertTrue(created)
        self.repo.update_submission(submission["id"], "unknown")
        self.assertIsNone(self.repo.resolve_submission_not_published(account["id"] + 1, submission["id"]))
        resolved = self.repo.resolve_submission_not_published(account["id"], submission["id"])
        self.assertEqual(resolved["status"], "failed")
        self.assertEqual(resolved["error_code"], -1)

    def test_publish_transport_failure_is_classified_as_uncertain(self):
        account = self.repo.upsert_account(
            provider="douyin", platform_account_id="uncertain-publish-id",
            display_name="Creator", scopes=["video.create"],
            access_token="token",
        )
        self.repo.save_uploaded_media(account["id"], "uncertain-image", "image.png", "image/png", "f" * 64)
        class BrokenOpener:
            def open(self, request, timeout):
                raise URLError("temporary network failure")
        connector = DouyinConnector(self.config, self.repo, opener=BrokenOpener())
        with self.assertRaises(DouyinError) as ctx:
            connector.publish_image_text(account["id"], "caption", ["uncertain-image"])
        self.assertTrue(ctx.exception.outcome_unknown)
        self.assertIsNone(ctx.exception.error_code)

    def test_provider_error_does_not_echo_response_secrets(self):
        opener = FakeOpener([{
            "data": {"error_code": 10010, "access_token": "must-not-leak"},
            "message": "failure",
        }])
        connector = DouyinConnector(self.config, self.repo, opener=opener)
        with self.assertRaises(DouyinError) as ctx:
            connector.complete_authorization("bad-code")
        self.assertNotIn("must-not-leak", str(ctx.exception))

    def test_profile_identity_must_match_token_identity(self):
        opener = FakeOpener([
            {"data": {"error_code": 0, "access_token": "token", "open_id": "id-a"}, "message": "success"},
            {"data": {"error_code": 0, "open_id": "id-b", "nickname": "Other"}, "message": "success"},
        ])
        connector = DouyinConnector(self.config, self.repo, opener=opener)
        with self.assertRaises(DouyinError):
            connector.complete_authorization("one-time-code")
        self.assertEqual(self.repo.list_accounts(), [])


if __name__ == "__main__":
    unittest.main()
