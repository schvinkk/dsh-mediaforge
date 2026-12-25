"""Secure primitives and persistence for authorized creator accounts.

Access/refresh tokens are encrypted at rest with AES-256-GCM. This module
never returns token material from its public account-listing methods.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from urllib.parse import urlparse


class TokenVaultError(RuntimeError):
    """Raised when token encryption is unavailable or misconfigured."""


class TokenVault:
    ENV_KEY = "MEDIAFORGE_TOKEN_ENCRYPTION_KEY"
    AAD = b"dsh-mediaforge:account-token:v1"

    def __init__(self, encoded_key: str | None = None):
        raw = encoded_key if encoded_key is not None else os.environ.get(self.ENV_KEY, "")
        if not raw:
            raise TokenVaultError(f"{self.ENV_KEY} must be configured; refusing plaintext token storage")
        try:
            key = base64.b64decode(raw.encode("ascii"), altchars=b"-_", validate=True)
        except Exception as exc:
            raise TokenVaultError(f"{self.ENV_KEY} must be URL-safe base64") from exc
        if len(key) != 32:
            raise TokenVaultError(f"{self.ENV_KEY} must decode to exactly 32 bytes")
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError as exc:
            raise TokenVaultError("Install the project dependencies to enable encrypted account tokens") from exc
        self._aesgcm = AESGCM(key)

    @staticmethod
    def generate_key() -> str:
        return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")

    def encrypt(self, value: str) -> str:
        if not isinstance(value, str) or not value:
            raise ValueError("Token value must be a non-empty string")
        nonce = secrets.token_bytes(12)
        ciphertext = self._aesgcm.encrypt(nonce, value.encode("utf-8"), self.AAD)
        return "v1." + base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")

    def decrypt(self, envelope: str) -> str:
        if not isinstance(envelope, str) or not envelope.startswith("v1."):
            raise TokenVaultError("Unsupported encrypted token format")
        try:
            raw = base64.b64decode(envelope[3:].encode("ascii"), altchars=b"-_", validate=True)
            return self._aesgcm.decrypt(raw[:12], raw[12:], self.AAD).decode("utf-8")
        except Exception as exc:
            raise TokenVaultError("Token decryption failed; verify the encryption key and database backup") from exc


def create_oauth_transaction(*, redirect_uri: str, allowed_redirect_uris: list[str],
                             ttl_seconds: int = 600, now: int | None = None) -> dict:
    """Create one-time OAuth state and PKCE verifier/challenge material."""
    parsed = urlparse(redirect_uri)
    if (redirect_uri not in allowed_redirect_uris or parsed.scheme not in {"https", "http"}
            or not parsed.netloc or parsed.username or parsed.password):
        raise ValueError("redirect_uri must exactly match a configured safe redirect URI")
    if parsed.scheme != "https" and parsed.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Non-loopback OAuth redirect URIs must use HTTPS")
    if not 60 <= int(ttl_seconds) <= 900:
        raise ValueError("OAuth transaction TTL must be between 60 and 900 seconds")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    issued = int(time.time() if now is None else now)
    state = secrets.token_urlsafe(32)
    return {
        "state": state,
        "state_hash": hashlib.sha256(state.encode()).hexdigest(),
        "code_verifier": verifier,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "redirect_uri": redirect_uri,
        "created_at": issued,
        "expires_at": issued + int(ttl_seconds),
    }


class AccountRepository:
    """SQLite account metadata and encrypted token repository."""

    def __init__(self, database, vault: TokenVault | None = None):
        self.db = database
        self.vault = vault
        with self.db.connection() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS connected_accounts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider TEXT NOT NULL,
                    platform_account_id TEXT NOT NULL,
                    display_name TEXT NOT NULL DEFAULT '',
                    scopes_json TEXT NOT NULL DEFAULT '[]',
                    access_token_ciphertext TEXT NOT NULL,
                    refresh_token_ciphertext TEXT,
                    token_type TEXT NOT NULL DEFAULT 'Bearer',
                    expires_at TEXT,
                    connected_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    last_checked_at TEXT,
                    revoked_at TEXT,
                    status TEXT NOT NULL DEFAULT 'connected'
                        CHECK(status IN ('connected','expired','revoked','error')),
                    UNIQUE(provider, platform_account_id)
                );
                CREATE INDEX IF NOT EXISTS idx_connected_accounts_provider
                    ON connected_accounts(provider, status);
                CREATE TABLE IF NOT EXISTS oauth_transactions (
                    state_hash TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    redirect_uri TEXT NOT NULL,
                    code_verifier_ciphertext TEXT NOT NULL,
                    expires_at INTEGER NOT NULL,
                    created_at INTEGER NOT NULL,
                    consumed_at INTEGER
                );
                CREATE INDEX IF NOT EXISTS idx_oauth_transactions_expiry
                    ON oauth_transactions(expires_at);
                CREATE TABLE IF NOT EXISTS uploaded_media (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    provider_image_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    content_type TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    uploaded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(account_id, provider_image_id)
                );
                CREATE INDEX IF NOT EXISTS idx_uploaded_media_account
                    ON uploaded_media(account_id, uploaded_at);
                CREATE TABLE IF NOT EXISTS publication_submissions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    provider TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('submitting','submitted_for_review','unknown','failed')),
                    provider_item_id TEXT,
                    provider_video_id TEXT,
                    error_code INTEGER,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(account_id, idempotency_key)
                );
                CREATE INDEX IF NOT EXISTS idx_publication_submissions_account
                    ON publication_submissions(account_id, created_at);
                CREATE TABLE IF NOT EXISTS wechat_drafts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    media_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(account_id, media_id)
                );
                CREATE INDEX IF NOT EXISTS idx_wechat_drafts_account
                    ON wechat_drafts(account_id, created_at);
                CREATE TABLE IF NOT EXISTS provider_credentials (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    account_id INTEGER NOT NULL,
                    credential_name TEXT NOT NULL,
                    encrypted_value TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(account_id, credential_name)
                );
            """)

    def save_oauth_transaction(self, provider: str, transaction: dict) -> None:
        if not provider or len(provider) > 40:
            raise ValueError("Invalid OAuth provider")
        if self.vault is None:
            raise TokenVaultError("Configure MEDIAFORGE_TOKEN_ENCRYPTION_KEY before starting account authorization")
        created = int(transaction["created_at"])
        expires = int(transaction["expires_at"])
        if expires <= int(time.time()) or expires - created > 900 or expires <= created:
            raise ValueError("OAuth transaction must be unexpired and no longer than 15 minutes")
        encrypted_verifier = self.vault.encrypt(transaction["code_verifier"])
        with self.db.connection() as conn:
            conn.execute("DELETE FROM oauth_transactions WHERE expires_at < ?", (int(time.time()),))
            conn.execute(
                """INSERT INTO oauth_transactions
                   (state_hash,provider,redirect_uri,code_verifier_ciphertext,expires_at,created_at)
                   VALUES(?,?,?,?,?,?)""",
                (transaction["state_hash"], provider, transaction["redirect_uri"],
                 encrypted_verifier, transaction["expires_at"], transaction["created_at"]),
            )

    def consume_oauth_transaction(self, state: str, provider: str, *, now: int | None = None) -> dict | None:
        if not isinstance(state, str) or not state:
            return None
        state_hash = hashlib.sha256(state.encode()).hexdigest()
        current = int(time.time() if now is None else now)
        with self.db.connection() as conn:
            row = conn.execute(
                """SELECT * FROM oauth_transactions
                   WHERE state_hash=? AND provider=? AND consumed_at IS NULL AND expires_at>=?""",
                (state_hash, provider, current),
            ).fetchone()
            if row is None:
                return None
            if self.vault is None:
                raise TokenVaultError("Configure MEDIAFORGE_TOKEN_ENCRYPTION_KEY to complete account authorization")
            verifier = self.vault.decrypt(row["code_verifier_ciphertext"])
            changed = conn.execute(
                "UPDATE oauth_transactions SET consumed_at=? WHERE state_hash=? AND consumed_at IS NULL",
                (current, state_hash),
            ).rowcount
            if changed != 1:
                return None
            return {
                "provider": row["provider"],
                "redirect_uri": row["redirect_uri"],
                "code_verifier": verifier,
                "expires_at": row["expires_at"],
            }

    def upsert_account(self, *, provider: str, platform_account_id: str,
                       display_name: str, scopes: list[str], access_token: str,
                       refresh_token: str | None = None, token_type: str = "Bearer",
                       expires_at: str | None = None) -> dict:
        if not provider or not platform_account_id:
            raise ValueError("Provider and platform account id are required")
        if not isinstance(scopes, list) or any(not isinstance(s, str) for s in scopes):
            raise ValueError("Scopes must be a list of strings")
        if self.vault is None:
            raise TokenVaultError("Configure MEDIAFORGE_TOKEN_ENCRYPTION_KEY before storing account tokens")
        access = self.vault.encrypt(access_token)
        refresh = self.vault.encrypt(refresh_token) if refresh_token else None
        with self.db.connection() as conn:
            conn.execute(
                """INSERT INTO connected_accounts
                   (provider,platform_account_id,display_name,scopes_json,
                    access_token_ciphertext,refresh_token_ciphertext,token_type,expires_at,
                    status,revoked_at)
                   VALUES(?,?,?,?,?,?,?,?, 'connected',NULL)
                   ON CONFLICT(provider,platform_account_id) DO UPDATE SET
                    display_name=excluded.display_name,scopes_json=excluded.scopes_json,
                    access_token_ciphertext=excluded.access_token_ciphertext,
                    refresh_token_ciphertext=excluded.refresh_token_ciphertext,
                    token_type=excluded.token_type,expires_at=excluded.expires_at,
                    status='connected',revoked_at=NULL""",
                (provider, platform_account_id, display_name[:200],
                 json.dumps(sorted(set(scopes)), ensure_ascii=False), access, refresh,
                 token_type[:40], expires_at),
            )
            row = conn.execute(
                """SELECT id,provider,platform_account_id,display_name,scopes_json,
                          token_type,expires_at,connected_at,last_checked_at,revoked_at,status
                   FROM connected_accounts WHERE provider=? AND platform_account_id=?""",
                (provider, platform_account_id),
            ).fetchone()
            return self._public_row(row)

    def list_accounts(self) -> list[dict]:
        with self.db.connection() as conn:
            rows = conn.execute(
                """SELECT id,provider,platform_account_id,display_name,scopes_json,
                          token_type,expires_at,connected_at,last_checked_at,revoked_at,status
                   FROM connected_accounts ORDER BY connected_at DESC,id DESC"""
            ).fetchall()
            return [self._public_row(row) for row in rows]

    def get_account(self, account_id: int) -> dict | None:
        with self.db.connection() as conn:
            row = conn.execute(
                """SELECT id,provider,platform_account_id,display_name,scopes_json,
                          token_type,expires_at,connected_at,last_checked_at,revoked_at,status
                   FROM connected_accounts WHERE id=?""", (account_id,)
            ).fetchone()
            return self._public_row(row) if row else None

    @staticmethod
    def _public_row(row) -> dict:
        result = dict(row)
        result["scopes"] = json.loads(result.pop("scopes_json"))
        return result

    def get_tokens(self, account_id: int) -> dict | None:
        """Internal connector-only access; never serialize this result to a client."""
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT access_token_ciphertext,refresh_token_ciphertext FROM connected_accounts WHERE id=? AND status='connected'",
                (account_id,),
            ).fetchone()
            if row is None:
                return None
            if self.vault is None:
                raise TokenVaultError("Configure MEDIAFORGE_TOKEN_ENCRYPTION_KEY to access account tokens")
            return {
                "access_token": self.vault.decrypt(row["access_token_ciphertext"]),
                "refresh_token": self.vault.decrypt(row["refresh_token_ciphertext"])
                    if row["refresh_token_ciphertext"] else None,
            }

    def update_tokens(self, account_id: int, access_token: str,
                      refresh_token: str | None, expires_at: str | None) -> dict | None:
        if self.vault is None:
            raise TokenVaultError("Configure MEDIAFORGE_TOKEN_ENCRYPTION_KEY before updating account tokens")
        access_ciphertext = self.vault.encrypt(access_token)
        with self.db.connection() as conn:
            current = conn.execute(
                "SELECT refresh_token_ciphertext FROM connected_accounts WHERE id=?",
                (account_id,),
            ).fetchone()
            if current is None:
                return None
            refresh_ciphertext = (
                self.vault.encrypt(refresh_token) if refresh_token
                else current["refresh_token_ciphertext"]
            )
            conn.execute(
                """UPDATE connected_accounts SET access_token_ciphertext=?,
                   refresh_token_ciphertext=?,expires_at=?,status='connected',
                   last_checked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'),revoked_at=NULL
                   WHERE id=?""",
                (access_ciphertext, refresh_ciphertext, expires_at, account_id),
            )
            row = conn.execute(
                """SELECT id,provider,platform_account_id,display_name,scopes_json,
                          token_type,expires_at,connected_at,last_checked_at,revoked_at,status
                   FROM connected_accounts WHERE id=?""", (account_id,)
            ).fetchone()
            return self._public_row(row)

    def set_account_status(self, account_id: int, status: str) -> bool:
        if status not in {"connected", "expired", "error"}:
            raise ValueError("Unsupported connected-account status")
        with self.db.connection() as conn:
            cur = conn.execute(
                "UPDATE connected_accounts SET status=?,last_checked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE id=? AND status!='revoked'",
                (status, account_id),
            )
            return cur.rowcount == 1

    def save_wechat_draft(self, account_id: int, media_id: str, title: str) -> dict:
        if not isinstance(media_id, str) or not media_id or len(media_id) > 256:
            raise ValueError("Invalid WeChat draft media id")
        with self.db.connection() as conn:
            conn.execute(
                """INSERT INTO wechat_drafts(account_id,media_id,title)
                   VALUES(?,?,?) ON CONFLICT(account_id,media_id) DO UPDATE SET title=excluded.title""",
                (account_id, media_id, title[:256]),
            )
            row = conn.execute(
                "SELECT * FROM wechat_drafts WHERE account_id=? AND media_id=?",
                (account_id, media_id),
            ).fetchone()
            return dict(row)

    def list_wechat_drafts(self, account_id: int, limit: int = 50) -> list[dict]:
        limit = max(1, min(int(limit), 100))
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM wechat_drafts WHERE account_id=? ORDER BY id DESC LIMIT ?",
                (account_id, limit),
            ).fetchall()
            return [dict(row) for row in rows]

    def save_provider_credential(self, account_id: int, credential_name: str, value: str) -> None:
        if self.vault is None:
            raise TokenVaultError("Token encryption key is required to store provider credentials")
        if (not isinstance(credential_name, str) or not re.fullmatch(r"[a-z0-9_]{1,64}", credential_name)
                or not isinstance(value, str) or not value or len(value) > 4096):
            raise ValueError("Invalid provider credential")
        encrypted = self.vault.encrypt(value)
        with self.db.connection() as conn:
            conn.execute(
                """INSERT INTO provider_credentials
                   (account_id,credential_name,encrypted_value,updated_at)
                   VALUES(?,?,?,strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                   ON CONFLICT(account_id,credential_name) DO UPDATE SET
                   encrypted_value=excluded.encrypted_value,
                   updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')""",
                (account_id, credential_name, encrypted),
            )

    def get_provider_credential(self, account_id: int, credential_name: str) -> str | None:
        if self.vault is None:
            raise TokenVaultError("Token encryption key is required to read provider credentials")
        with self.db.connection() as conn:
            row = conn.execute(
                """SELECT encrypted_value FROM provider_credentials
                   WHERE account_id=? AND credential_name=?""",
                (account_id, credential_name),
            ).fetchone()
        return self.vault.decrypt(row["encrypted_value"]) if row else None

    def delete_provider_credentials(self, account_id: int) -> None:
        with self.db.connection() as conn:
            conn.execute("DELETE FROM provider_credentials WHERE account_id=?", (account_id,))

    def save_uploaded_media(self, account_id: int, provider_image_id: str,
                            filename: str, content_type: str, sha256: str) -> dict:
        if not provider_image_id or len(provider_image_id) > 4096:
            raise ValueError("Invalid provider image id")
        with self.db.connection() as conn:
            conn.execute(
                """INSERT OR IGNORE INTO uploaded_media
                   (account_id,provider_image_id,filename,content_type,sha256)
                   VALUES(?,?,?,?,?)""",
                (account_id, provider_image_id, filename[:255], content_type[:100], sha256),
            )
            row = conn.execute(
                """SELECT id,account_id,provider_image_id,filename,content_type,sha256,uploaded_at
                   FROM uploaded_media WHERE account_id=? AND provider_image_id=?""",
                (account_id, provider_image_id),
            ).fetchone()
            return dict(row)

    def list_uploaded_media(self, account_id: int, content_type: str | None = None) -> list[dict]:
        with self.db.connection() as conn:
            if content_type is None:
                rows = conn.execute(
                    """SELECT provider_image_id,filename,content_type,sha256,uploaded_at
                       FROM uploaded_media WHERE account_id=? ORDER BY id""",
                    (account_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT provider_image_id,filename,content_type,sha256,uploaded_at
                       FROM uploaded_media WHERE account_id=? AND content_type=? ORDER BY id""",
                    (account_id, content_type),
                ).fetchall()
            return [dict(row) for row in rows]

    def owns_uploaded_media(self, account_id: int, provider_image_ids: list[str]) -> bool:
        if not provider_image_ids or len(set(provider_image_ids)) != len(provider_image_ids):
            return False
        placeholders = ",".join("?" for _ in provider_image_ids)
        with self.db.connection() as conn:
            count = conn.execute(
                f"SELECT COUNT(*) AS n FROM uploaded_media WHERE account_id=? AND provider_image_id IN ({placeholders})",
                [account_id, *provider_image_ids],
            ).fetchone()["n"]
            return count == len(provider_image_ids)

    def begin_submission(self, account_id: int, provider: str, idempotency_key: str,
                         content_hash: str) -> tuple[dict, bool]:
        if not isinstance(idempotency_key, str) or not idempotency_key or len(idempotency_key) > 128:
            raise ValueError("A valid idempotency key is required")
        if not isinstance(content_hash, str) or len(content_hash) != 64:
            raise ValueError("Invalid publication content hash")
        with self.db.connection() as conn:
            existing = conn.execute(
                """SELECT * FROM publication_submissions
                   WHERE account_id=? AND idempotency_key=?""",
                (account_id, idempotency_key),
            ).fetchone()
            if existing is not None:
                if existing["content_hash"] != content_hash or existing["provider"] != provider:
                    raise ValueError("Idempotency key was already used for different content")
                return dict(existing), False
            try:
                cur = conn.execute(
                    """INSERT INTO publication_submissions
                       (account_id,provider,idempotency_key,content_hash,status)
                       VALUES(?,?,?,?,'submitting')""",
                    (account_id, provider, idempotency_key, content_hash),
                )
            except sqlite3.IntegrityError:
                raced = conn.execute(
                    """SELECT * FROM publication_submissions
                       WHERE account_id=? AND idempotency_key=?""",
                    (account_id, idempotency_key),
                ).fetchone()
                if raced is None:
                    raise
                if raced["content_hash"] != content_hash or raced["provider"] != provider:
                    raise ValueError("Idempotency key was already used for different content")
                return dict(raced), False
            row = conn.execute(
                "SELECT * FROM publication_submissions WHERE id=?",
                (cur.lastrowid,),
            ).fetchone()
            return dict(row), True

    def update_submission(self, submission_id: int, status: str, *,
                          provider_item_id: str | None = None,
                          provider_video_id: str | None = None,
                          error_code: int | None = None) -> dict | None:
        if status not in {"submitted_for_review", "unknown", "failed"}:
            raise ValueError("Unsupported publication submission status")
        with self.db.connection() as conn:
            conn.execute(
                """UPDATE publication_submissions SET status=?,provider_item_id=?,
                   provider_video_id=?,error_code=?,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE id=?""",
                (status, provider_item_id, provider_video_id, error_code, submission_id),
            )
            row = conn.execute(
                "SELECT * FROM publication_submissions WHERE id=?", (submission_id,)
            ).fetchone()
            return dict(row) if row else None

    def resolve_submission_not_published(self, account_id: int, submission_id: int) -> dict | None:
        """Unlock a stale/uncertain submission only after explicit user attestation."""
        with self.db.connection() as conn:
            changed = conn.execute(
                """UPDATE publication_submissions
                   SET status='failed',error_code=-1,
                       updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE id=? AND account_id=? AND status IN ('unknown','submitting')""",
                (submission_id, account_id),
            ).rowcount
            if changed != 1:
                return None
            row = conn.execute(
                "SELECT * FROM publication_submissions WHERE id=? AND account_id=?",
                (submission_id, account_id),
            ).fetchone()
            return dict(row) if row else None

    def get_submission(self, submission_id: int) -> dict | None:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT * FROM publication_submissions WHERE id=?", (submission_id,)
            ).fetchone()
            return dict(row) if row else None

    def list_submissions(self, account_id: int, limit: int = 20) -> list[dict]:
        limit = max(1, min(int(limit), 100))
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM publication_submissions WHERE account_id=? ORDER BY id DESC LIMIT ?",
                (account_id, limit),
            ).fetchall()
            return [dict(row) for row in rows]

    def revoke_local(self, account_id: int) -> bool:
        with self.db.connection() as conn:
            cur = conn.execute(
                """UPDATE connected_accounts SET status='revoked',revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now'),
                   access_token_ciphertext='',refresh_token_ciphertext=NULL WHERE id=? AND status!='revoked'""",
                (account_id,),
            )
            # Provider credentials such as a WeChat AppSecret are independent
            # of the OAuth token columns and must be erased on local disconnect.
            # Run this even for an already-revoked row so older records can be
            # cleaned up by repeating the operation.
            conn.execute("DELETE FROM provider_credentials WHERE account_id=?", (account_id,))
            return cur.rowcount == 1
