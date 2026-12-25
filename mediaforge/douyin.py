"""Official Douyin OAuth, profile, image-upload and image-text connector.

Video publishing, analytics and provider-side review-status polling remain separate.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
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

    def __init__(self, message: str, error_code: int | None = None,
                 outcome_unknown: bool = False):
        super().__init__(message)
        self.error_code = error_code
        self.outcome_unknown = outcome_unknown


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
    IMAGE_UPLOAD_URL = "https://open.douyin.com/api/douyin/v1/video/upload_image/"
    CREATE_IMAGE_TEXT_URL = "https://open.douyin.com/api/douyin/v1/video/create_image_text/"
    MAX_RESPONSE_BYTES = 1024 * 1024
    MAX_IMAGE_BYTES = 20 * 1024 * 1024

    def __init__(self, config: DouyinConfig, account_repository, opener=None):
        self.config = config
        self.accounts = account_repository
        self.opener = opener or build_opener(
            ProxyHandler({}),
            HTTPSHandler(context=ssl.create_default_context()),
            _RejectRedirects(),
        )

    def _parse_response(self, raw: bytes) -> dict:
        if len(raw) > self.MAX_RESPONSE_BYTES:
            raise DouyinError("Douyin API response exceeded the 1 MiB safety limit")
        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DouyinError("Douyin API returned an invalid response", outcome_unknown=True) from exc
        if not isinstance(result, dict):
            raise DouyinError("Douyin API returned an unexpected response", outcome_unknown=True)
        data_obj = result.get("data")
        if not isinstance(data_obj, dict):
            raise DouyinError("Douyin API response did not contain a data object", outcome_unknown=True)
        extra = result.get("extra") if isinstance(result.get("extra"), dict) else {}
        try:
            data_error = int(data_obj.get("error_code", 0) or 0)
            extra_error = int(extra.get("error_code", 0) or 0)
            error_code = data_error or extra_error
        except (TypeError, ValueError):
            raise DouyinError("Douyin API returned an invalid status code", outcome_unknown=True)
        if error_code != 0:
            raise DouyinError(f"Douyin API rejected the request (error_code={error_code})", error_code=error_code)
        return data_obj

    def _request_json(self, url: str, payload: dict, *, form: bool = False,
                      query: dict | None = None, extra_headers: dict | None = None) -> dict:
        if url not in {self.TOKEN_URL, self.USERINFO_URL, self.REFRESH_URL, self.CREATE_IMAGE_TEXT_URL}:
            raise ValueError("Untrusted Douyin API endpoint")
        if form:
            data = urlencode(payload).encode("utf-8")
            content_type = "application/x-www-form-urlencoded"
        else:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            content_type = "application/json"
        request_url = url + ("?" + urlencode(query) if query else "")
        headers = {"Content-Type": content_type}
        headers.update(extra_headers or {})
        request = Request(request_url, data=data, headers=headers, method="POST")
        try:
            with self.opener.open(request, timeout=10) as response:
                raw = response.read(self.MAX_RESPONSE_BYTES + 1)
        except HTTPError as exc:
            if 400 <= exc.code < 500:
                raise DouyinError(f"Douyin API rejected the request (HTTP {exc.code})") from exc
            raise DouyinError("Douyin API request failed; provider outcome may be unknown", outcome_unknown=True) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise DouyinError("Douyin API request failed; provider outcome may be unknown", outcome_unknown=True) from exc
        return self._parse_response(raw)

    def upload_image(self, account_id: int, filename: str, content_type: str,
                     image_bytes: bytes) -> dict:
        account = self.accounts.get_account(account_id)
        if account is None or account.get("provider") != "douyin":
            raise ValueError("Douyin account was not found")
        if "video.create.bind" not in account.get("scopes", []):
            raise DouyinError("This Douyin account has not granted the video.create.bind publishing scope")
        if not isinstance(image_bytes, bytes) or not image_bytes or len(image_bytes) > self.MAX_IMAGE_BYTES:
            raise ValueError("Each image must be between 1 byte and 20 MiB")
        signatures = {
            "image/jpeg": image_bytes.startswith(b"\xff\xd8\xff"),
            "image/png": image_bytes.startswith(b"\x89PNG\r\n\x1a\n"),
            "image/webp": len(image_bytes) >= 12 and image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP",
        }
        if content_type not in signatures or not signatures[content_type]:
            raise ValueError("Only valid JPEG, PNG and WebP image files are accepted")
        safe_filename = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(filename or "image"))
        safe_filename = safe_filename[:120] or "image"
        tokens = self.accounts.get_tokens(account_id)
        if not tokens:
            raise DouyinError("Douyin account token is unavailable; reconnect the account")
        boundary = "mediaforge-" + hashlib.sha256(os.urandom(32)).hexdigest()
        body = (
            ("--" + boundary + "\r\n").encode()
            + ('Content-Disposition: form-data; name="image"; filename="' + safe_filename + '"\r\n').encode()
            + ("Content-Type: " + content_type + "\r\n\r\n").encode()
            + image_bytes + ("\r\n--" + boundary + "--\r\n").encode()
        )
        request = Request(
            self.IMAGE_UPLOAD_URL + "?" + urlencode({"open_id": account["platform_account_id"]}),
            data=body,
            headers={
                "Content-Type": "multipart/form-data; boundary=" + boundary,
                "access-token": tokens["access_token"],
            },
            method="POST",
        )
        try:
            with self.opener.open(request, timeout=30) as response:
                raw = response.read(self.MAX_RESPONSE_BYTES + 1)
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            raise DouyinError("Douyin image upload failed; check provider permissions and retry", outcome_unknown=True) from exc
        data = self._parse_response(raw)
        image = data.get("image")
        image_id = image.get("image_id") if isinstance(image, dict) else None
        if not isinstance(image_id, str) or not image_id:
            raise DouyinError("Douyin image upload response did not contain an image id")
        return {
            "image_id": image_id,
            "width": image.get("width"),
            "height": image.get("height"),
            "sha256": hashlib.sha256(image_bytes).hexdigest(),
            "filename": safe_filename,
            "content_type": content_type,
        }

    def publish_image_text(self, account_id: int, text: str, image_ids: list[str],
                           private_status: int = 1) -> dict:
        account = self.accounts.get_account(account_id)
        if account is None or account.get("provider") != "douyin":
            raise ValueError("Douyin account was not found")
        if "video.create.bind" not in account.get("scopes", []):
            raise DouyinError("This Douyin account has not granted the video.create.bind publishing scope")
        if not isinstance(text, str) or not text.strip() or len(text) > 1000:
            raise ValueError("Douyin image-text caption must contain 1–1000 characters")
        if (not isinstance(image_ids, list) or not 1 <= len(image_ids) <= 30
                or any(not isinstance(item, str) or not item or len(item) > 4096 for item in image_ids)
                or len(set(image_ids)) != len(image_ids)):
            raise ValueError("Choose 1–30 unique images uploaded for this Douyin account")
        if type(private_status) is not int or private_status not in {0, 1, 2}:
            raise ValueError("private_status must be 0 (public), 1 (private) or 2 (friends)")
        if not self.accounts.owns_uploaded_media(account_id, image_ids):
            raise ValueError("Every image must first be uploaded for this Douyin account")
        tokens = self.accounts.get_tokens(account_id)
        if not tokens:
            raise DouyinError("Douyin account token is unavailable; reconnect the account")
        result = self._request_json(
            self.CREATE_IMAGE_TEXT_URL,
            {"text": text.strip(), "image_list": image_ids, "private_status": private_status},
            query={"open_id": account["platform_account_id"]},
            extra_headers={"access-token": tokens["access_token"]},
        )
        if not result.get("item_id") and not result.get("video_id"):
            raise DouyinError("Douyin accepted no verifiable submission identifier; outcome must be reconciled manually", outcome_unknown=True)
        return result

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
