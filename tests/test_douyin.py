import json
import os
import unittest
from unittest.mock import patch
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
            "MEDIAFORGE_DOUYIN_SCOPES": "user_info,video.create.bind",
        }
        with patch.dict(os.environ, env, clear=True):
            config = DouyinConfig.from_env()
        self.assertEqual(config.scopes, ("user_info", "video.create.bind"))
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
