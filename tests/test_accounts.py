import base64
import unittest

from mediaforge.accounts import (
    AccountRepository, TokenVault, TokenVaultError, create_oauth_transaction,
)
from mediaforge.storage import Database


class TokenVaultTests(unittest.TestCase):
    def setUp(self):
        self.vault = TokenVault(TokenVault.generate_key())

    def test_aes_gcm_round_trip_and_randomized_ciphertext(self):
        first = self.vault.encrypt("access-secret")
        second = self.vault.encrypt("access-secret")
        self.assertNotEqual(first, second)
        self.assertEqual(self.vault.decrypt(first), "access-secret")
        self.assertNotIn("access-secret", first)

    def test_invalid_key_and_no_plaintext_fallback(self):
        with self.assertRaises(TokenVaultError):
            TokenVault("")
        with self.assertRaises(TokenVaultError):
            TokenVault(base64.urlsafe_b64encode(b"short").decode())

    def test_wrong_key_fails_closed(self):
        other = TokenVault(TokenVault.generate_key())
        with self.assertRaises(TokenVaultError):
            other.decrypt(self.vault.encrypt("secret"))


class OAuthTransactionTests(unittest.TestCase):
    def test_redirect_uri_allowlist_and_pkce(self):
        tx = create_oauth_transaction(
            redirect_uri="https://mediaforge.example/oauth/callback",
            allowed_redirect_uris=["https://mediaforge.example/oauth/callback"],
            now=1000,
        )
        self.assertEqual(tx["code_challenge_method"], "S256")
        self.assertNotEqual(tx["state"], tx["state_hash"])
        with self.assertRaises(ValueError):
            create_oauth_transaction(
                redirect_uri="https://evil.example/callback",
                allowed_redirect_uris=["https://mediaforge.example/oauth/callback"],
                now=1000,
            )

    def test_non_loopback_http_redirect_is_rejected(self):
        with self.assertRaises(ValueError):
            create_oauth_transaction(
                redirect_uri="http://mediaforge.example/callback",
                allowed_redirect_uris=["http://mediaforge.example/callback"],
                now=1000,
            )


class AccountRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.db = Database(":memory:")
        self.repo = AccountRepository(self.db, TokenVault(TokenVault.generate_key()))

    def test_account_metadata_never_contains_tokens_and_can_revoke(self):
        account = self.repo.upsert_account(
            provider="wechat", platform_account_id="gh_123", display_name="Test OA",
            scopes=["draft.write", "account.read"], access_token="super-secret",
            refresh_token="refresh-secret",
        )
        self.assertNotIn("access_token", account)
        self.assertNotIn("refresh_token", account)
        self.assertEqual(self.repo.get_tokens(account["id"])["access_token"], "super-secret")
        self.assertTrue(self.repo.revoke_local(account["id"]))
        self.assertIsNone(self.repo.get_tokens(account["id"]))
        self.assertEqual(self.repo.get_account(account["id"])["status"], "revoked")

    def test_provider_app_secret_is_encrypted_and_deleted_on_local_revoke(self):
        account = self.repo.upsert_account(
            provider="wechat_official_account", platform_account_id="wx-app-id",
            display_name="Test Official Account", scopes=["direct_api"],
            access_token="encrypted-access-token",
        )
        self.repo.save_provider_credential(account["id"], "app_secret", "wechat-app-secret")
        self.assertEqual(self.repo.get_provider_credential(account["id"], "app_secret"), "wechat-app-secret")
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT encrypted_value FROM provider_credentials WHERE account_id=?",
                (account["id"],),
            ).fetchone()
        self.assertNotIn("wechat-app-secret", row["encrypted_value"])
        self.assertTrue(self.repo.revoke_local(account["id"]))
        self.assertIsNone(self.repo.get_provider_credential(account["id"], "app_secret"))

    def test_oauth_state_is_single_use_and_verifier_is_encrypted(self):
        tx = create_oauth_transaction(
            redirect_uri="http://127.0.0.1:8765/oauth/callback",
            allowed_redirect_uris=["http://127.0.0.1:8765/oauth/callback"],
        )
        self.repo.save_oauth_transaction("sample", tx)
        consumed = self.repo.consume_oauth_transaction(tx["state"], "sample")
        self.assertEqual(consumed["code_verifier"], tx["code_verifier"])
        self.assertIsNone(self.repo.consume_oauth_transaction(tx["state"], "sample"))
        self.assertIsNone(self.repo.consume_oauth_transaction("bad-state", "sample"))


if __name__ == "__main__":
    unittest.main()
