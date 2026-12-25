"""Official Douyin OAuth and basic profile connector.

The adapter intentionally implements account authorization and identity only.
Publishing and analytics remain separate, permission-gated capabilities.
"""
from __future__ import annotations

import json
import os
import ssl
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import (
    HTTPRedirectHandler, Request, build_opener, HTTPSHandler, ProxyHandler,
)


class DouyinError(RuntimeError):
    """Safe, credential-redacted provider error."""

    def __init__(self, message: str, error_code: int | None = None):
        super().__init__(message)
        self.error_code = error_code


@dataclass(frozen=True)
class DouyinConfig:
    client_key: str
    client_secret: str
    redirect_uri: str
    scopes: tuple[str, ...] = ("user_info",)

    @classmethod
    def from_env(cls) -> "DouyinConfig":
        client_key = os.environ.get("MEDIAFORGE_DOUYIN_CLIENT_KEY", "").strip()
        client_secret = os.environ.get("MEDIAFORGE_DOUYIN_CLIENT_SECRET", "")
        redirect_uri = os.environ.get("MEDIAFORGE_DOUYIN_REDIRECT_URI", "").strip()
        if not client_key or not client_secret or not redirect_uri:
            raise DouyinError(
                "Configure MEDIAFORGE_DOUYIN_CLIENT_KEY, MEDIAFORGE_DOUYIN_CLIENT_SECRET and MEDIAFORGE_DOUYIN_REDIRECT_URI"
            )
        if len(client_key) > 256 or len(client_secret) > 512 or len(redirect_uri) > 2048:
            raise DouyinError("Douyin application configuration exceeds supported length limits")
        raw_scopes = os.environ.get("MEDIAFORGE_DOUYIN_SCOPES", "user_info")
        scopes = tuple(dict.fromkeys(item.strip() for item in raw_scopes.split(",") if item.strip()))
        allowed = {"user_info", "video.create.bind"}
        if not scopes or any(scope not in allowed for scope in scopes):
            raise DouyinError("MEDIAFORGE_DOUYIN_SCOPES supports only user_info and video.create.bind")
        parsed = urlparse(redirect_uri)
        if (parsed.scheme != "https" or not parsed.netloc or parsed.path != "/oauth/douyin/callback" or parsed.query or parsed.fragment
                or parsed.username or parsed.password):
            raise DouyinError("Douyin redirect URI must be an HTTPS URL without query or fragment")
        return cls(client_key, client_secret, redirect_uri, scopes)

    def authorization_url(self, state: str) -> str:
        if not state:
            raise ValueError("OAuth state is required")
        query = urlencode({
            "client_key": self.client_key,
            "response_type": "code",
            "scope": ",".join(self.scopes),
            "redirect_uri": self.redirect_uri,
            "state": state,
        })
        return "https://open.douyin.com/platform/oauth/connect/?" + query


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class DouyinConnector:
    TOKEN_URL = "https://open.douyin.com/oauth/access_token/"
    USERINFO_URL = "https://open.douyin.com/oauth/userinfo/"
    REFRESH_URL = "https://open.douyin.com/oauth/refresh_token/"
    MAX_RESPONSE_BYTES = 1024 * 1024

    def __init__(self, config: DouyinConfig, account_repository, opener=None):
        self.config = config
        self.accounts = account_repository
        self.opener = opener or build_opener(
            ProxyHandler({}),
            HTTPSHandler(context=ssl.create_default_context()),
            _RejectRedirects(),
        )

    def _request_json(self, url: str, payload: dict, *, form: bool = False) -> dict:
        if url not in {self.TOKEN_URL, self.USERINFO_URL, self.REFRESH_URL}:
            raise ValueError("Untrusted Douyin API endpoint")
        if form:
            data = urlencode(payload).encode("utf-8")
            content_type = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            content_type = "application/json"
        request = Request(url, data=data, headers={"Content-Type": content_type}, method="POST")
        try:
            with self.opener.open(request, timeout=10) as response:
                raw = response.read(self.MAX_RESPONSE_BYTES + 1)
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise DouyinError("Douyin API request failed; check the provider status and application configuration") from exc
        if len(raw) > self.MAX_RESPONSE_BYTES:
            raise DouyinError("Douyin API response exceeded the 1 MiB safety limit")
        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DouyinError("Douyin API returned an invalid response") from exc
        if not isinstance(result, dict):
            raise DouyinError("Douyin API returned an unexpected response")
        data_obj = result.get("data")
        if not isinstance(data_obj, dict):
            raise DouyinError("Douyin API response did not contain a data object")
        try:
            error_code = int(data_obj.get("error_code", 0))
        except (TypeError, ValueError):
            raise DouyinError("Douyin API returned an invalid status code")
        if error_code != 0:
            raise DouyinError(f"Douyin API rejected the request (error_code={error_code})", error_code=error_code)
        return data_obj

    def refresh_account(self, account_id: int) -> dict:
        account = self.accounts.get_account(account_id)
        if account is None or account.get("provider") != "douyin":
            raise ValueError("Douyin account was not found")
        tokens = self.accounts.get_tokens(account_id)
        if not tokens or not tokens.get("refresh_token"):
            self.accounts.set_account_status(account_id, "expired")
            raise DouyinError("Douyin refresh token is unavailable; reconnect the account")
        try:
            token_data = self._request_json(self.REFRESH_URL, {
                "client_key": self.config.client_key,
                "grant_type": "refresh_token",
                "refresh_token": tokens["refresh_token"],
            }, form=True)
        except DouyinError as exc:
            if exc.error_code == 10010:
                self.accounts.set_account_status(account_id, "expired")
                raise DouyinError("Douyin refresh token expired; reconnect the account", error_code=10010) from exc
            raise
        access_token = token_data.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise DouyinError("Douyin refresh response is missing an access token")
        new_refresh = token_data.get("refresh_token")
        if not isinstance(new_refresh, str) or not new_refresh:
            new_refresh = tokens["refresh_token"]
        try:
            expires_in = max(0, int(token_data.get("expires_in", 0)))
        except (TypeError, ValueError):
            expires_in = 0
        expires_at = (
            datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        ).isoformat(timespec="seconds").replace("+00:00", "Z") if expires_in else None
        updated = self.accounts.update_tokens(
            account_id, access_token, new_refresh, expires_at,
        )
        if updated is None:
            raise DouyinError("Douyin account disappeared during token refresh")
        return updated

    def complete_authorization(self, code: str) -> dict:
        if not isinstance(code, str) or not code or len(code) > 2048:
            raise ValueError("Invalid Douyin authorization code")
        token_data = self._request_json(self.TOKEN_URL, {
            "client_key": self.config.client_key,
            "client_secret": self.config.client_secret,
            "code": code,
            "grant_type": "authorization_code",
        }, form=True)
        access_token = token_data.get("access_token")
        open_id = token_data.get("open_id")
        if not isinstance(access_token, str) or not access_token or not isinstance(open_id, str) or not open_id:
            raise DouyinError("Douyin token response is missing account identity or access token")
        profile = self._request_json(self.USERINFO_URL, {
            "access_token": access_token,
            "open_id": open_id,
        })
        profile_open_id = profile.get("open_id")
        if profile_open_id != open_id:
            raise DouyinError("Douyin profile identity did not match the authorized account")
        nickname = profile.get("nickname") or ""
        if not isinstance(nickname, str):
            nickname = ""
        raw_scope = token_data.get("scope", "")
        scopes = sorted({
            item.strip() for item in raw_scope.split(",") if item.strip()
        }) if isinstance(raw_scope, str) and raw_scope.strip() else list(self.config.scopes)
        try:
            expires_in = max(0, int(token_data.get("expires_in", 0)))
        except (TypeError, ValueError):
            expires_in = 0
        expires_at = (
            datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        ).isoformat(timespec="seconds").replace("+00:00", "Z") if expires_in else None
        return self.accounts.upsert_account(
            provider="douyin",
            platform_account_id=open_id,
            display_name=nickname or open_id,
            scopes=scopes,
            access_token=access_token,
            refresh_token=token_data.get("refresh_token") if isinstance(token_data.get("refresh_token"), str) else None,
            token_type="Bearer",
            expires_at=expires_at,
        )
