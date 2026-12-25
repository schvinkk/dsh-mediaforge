"""Official WeChat Official Account direct-credential connector.

The AppSecret and access token are encrypted at rest. This is not OAuth:
the account owner supplies the official-account AppID and AppSecret.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import ssl
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

from .accounts import AccountRepository


class WeChatError(RuntimeError):
    def __init__(self, message: str, error_code: int | None = None,
                 outcome_unknown: bool = False):
        super().__init__(message)
        self.error_code = error_code
        self.outcome_unknown = outcome_unknown


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class _ArticleHTMLSanitizer(HTMLParser):
    ALLOWED = {
        "p", "br", "strong", "b", "em", "i", "u", "s", "h1", "h2", "h3",
        "h4", "h5", "h6", "blockquote", "ul", "ol", "li", "div", "section",
        "span", "table", "thead", "tbody", "tr", "td", "th", "hr", "pre",
        "code", "a", "img",
    }
    VOID = {"br", "hr", "img"}
    BLOCKED = {"script", "style", "iframe", "object", "embed", "form", "svg", "video", "audio"}

    def __init__(self, uploaded_image_urls: set[str]):
        super().__init__(convert_charrefs=True)
        self.uploaded_image_urls = uploaded_image_urls
        self.output: list[str] = []
        self.blocked: list[str] = []
        self.invalid_images: list[str] = []

    @staticmethod
    def _safe_link(value: str) -> bool:
        parsed = urlparse(value)
        return parsed.scheme == "https" and bool(parsed.netloc) and not parsed.username and not parsed.password

    def handle_starttag(self, tag, attrs):
        if tag in self.BLOCKED:
            self.blocked.append(tag)
            return
        if self.blocked or tag not in self.ALLOWED:
            return
        attributes = dict(attrs)
        safe_attrs = []
        if tag == "a":
            href = attributes.get("href", "")
            if self._safe_link(href):
                safe_attrs.append(("href", href))
        elif tag == "img":
            src = attributes.get("src", "")
            if src not in self.uploaded_image_urls:
                self.invalid_images.append(src or "(missing src)")
                return
            safe_attrs.append(("src", src))
        for name in ("alt", "title", "width", "height", "align", "colspan", "rowspan", "border"):
            value = attributes.get(name)
            if value and len(value) <= 256 and not any(ch in value for ch in "\r\n"):
                safe_attrs.append((name, value))
        rendered = "".join(
            " " + name + '="' + html.escape(value, quote=True) + '"'
            for name, value in safe_attrs
        )
        self.output.append("<" + tag + rendered + ">")

    def handle_endtag(self, tag):
        if self.blocked:
            if tag == self.blocked[-1]:
                self.blocked.pop()
            return
        if tag in self.ALLOWED and tag not in self.VOID:
            self.output.append("</" + tag + ">")

    def handle_data(self, data):
        if not self.blocked:
            self.output.append(html.escape(data))

    def result(self) -> str:
        return "".join(self.output)


class WeChatConnector:
    BASE_URL = "https://api.weixin.qq.com"
    STABLE_TOKEN_PATH = "/cgi-bin/stable_token"
    DRAFT_ADD_PATH = "/cgi-bin/draft/add"
    FREEPUBLISH_SUBMIT_PATH = "/cgi-bin/freepublish/submit"
    FREEPUBLISH_GET_PATH = "/cgi-bin/freepublish/get"
    MATERIAL_ADD_PATH = "/cgi-bin/material/add_material"
    UPLOAD_IMAGE_PATH = "/cgi-bin/media/uploadimg"
    ANALYTICS_ENDPOINTS = {
        "daily_read": "/datacube/getarticleread",
        "daily_share": "/datacube/getarticleshare",
        "account_summary": "/datacube/getbizsummary",
        "article_detail": "/datacube/getarticletotaldetail",
    }
    ANALYTICS_DATA_START = date(2025, 11, 1)
    MAX_JSON_RESPONSE = 2 * 1024 * 1024
    MAX_COVER_BYTES = 64 * 1024
    MAX_INLINE_IMAGE_BYTES = 1024 * 1024
    TOKEN_REFRESH_MARGIN_SECONDS = 300

    def __init__(self, accounts: AccountRepository, opener=None):
        self.accounts = accounts
        self.opener = opener or build_opener(
            ProxyHandler({}),
            HTTPSHandler(context=ssl.create_default_context()),
            _RejectRedirects(),
        )

    @staticmethod
    def _expires_at(expires_in: int) -> str:
        return (datetime.now(timezone.utc) + timedelta(seconds=expires_in)).isoformat()

    @staticmethod
    def _validate_app_credentials(app_id: str, app_secret: str) -> None:
        if not isinstance(app_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", app_id):
            raise ValueError("Invalid WeChat Official Account AppID")
        if not isinstance(app_secret, str) or not 1 <= len(app_secret) <= 512:
            raise ValueError("Invalid WeChat Official Account AppSecret")

    def _parse_json(self, raw: bytes, *, outcome_unknown: bool = True) -> dict:
        if len(raw) > self.MAX_JSON_RESPONSE:
            raise WeChatError("WeChat API response exceeded the 2 MiB safety limit", outcome_unknown=outcome_unknown)
        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WeChatError("WeChat API returned an invalid response", outcome_unknown=outcome_unknown) from exc
        if not isinstance(result, dict):
            raise WeChatError("WeChat API returned an unexpected response", outcome_unknown=outcome_unknown)
        try:
            error_code = int(result.get("errcode", 0) or 0)
        except (TypeError, ValueError):
            raise WeChatError("WeChat API returned an invalid error code", outcome_unknown=outcome_unknown)
        if error_code:
            raise WeChatError(
                f"WeChat API rejected the request (errcode={error_code})",
                error_code=error_code,
                outcome_unknown=False,
            )
        return result

    def _request_json(self, path: str, payload: dict, access_token: str | None = None) -> dict:
        allowed = {
            self.STABLE_TOKEN_PATH, self.DRAFT_ADD_PATH,
            self.FREEPUBLISH_SUBMIT_PATH, self.FREEPUBLISH_GET_PATH,
            *self.ANALYTICS_ENDPOINTS.values(),
        }
        if path not in allowed:
            raise ValueError("Untrusted WeChat API endpoint")
        url = self.BASE_URL + path
        if access_token:
            url += "?" + urlencode({"access_token": access_token})
        request = Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with self.opener.open(request, timeout=15) as response:
                raw = response.read(self.MAX_JSON_RESPONSE + 1)
        except HTTPError as exc:
            if 400 <= exc.code < 500:
                raise WeChatError(f"WeChat API rejected the request (HTTP {exc.code})") from exc
            raise WeChatError("WeChat API request failed; provider outcome may be unknown", outcome_unknown=True) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise WeChatError("WeChat API request failed; provider outcome may be unknown", outcome_unknown=True) from exc
        return self._parse_json(raw)

    def _request_multipart(self, path: str, access_token: str, media_type: str,
                           filename: str, content_type: str, payload: bytes) -> dict:
        if path not in {self.MATERIAL_ADD_PATH, self.UPLOAD_IMAGE_PATH}:
            raise ValueError("Untrusted WeChat media endpoint")
        boundary = "mediaforge-" + hashlib.sha256(os.urandom(32)).hexdigest()
        safe_filename = re.sub(r"[^A-Za-z0-9._-]", "_", os.path.basename(filename or "image"))[:120] or "image"
        body = (
            ("--" + boundary + "\r\n").encode()
            + ('Content-Disposition: form-data; name="media"; filename="' + safe_filename + '"\r\n').encode()
            + ("Content-Type: " + content_type + "\r\n\r\n").encode()
            + payload + ("\r\n--" + boundary + "--\r\n").encode()
        )
        query = {"access_token": access_token}
        if media_type:
            query["type"] = media_type
        request = Request(
            self.BASE_URL + path + "?" + urlencode(query),
            data=body,
            headers={"Content-Type": "multipart/form-data; boundary=" + boundary},
            method="POST",
        )
        try:
            with self.opener.open(request, timeout=30) as response:
                raw = response.read(self.MAX_JSON_RESPONSE + 1)
        except HTTPError as exc:
            if 400 <= exc.code < 500:
                raise WeChatError(f"WeChat media API rejected the request (HTTP {exc.code})") from exc
            raise WeChatError("WeChat media upload failed; provider outcome may be unknown", outcome_unknown=True) from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise WeChatError("WeChat media upload failed; provider outcome may be unknown", outcome_unknown=True) from exc
        return self._parse_json(raw)

    def _obtain_token(self, app_id: str, app_secret: str) -> dict:
        self._validate_app_credentials(app_id, app_secret)
        result = self._request_json(self.STABLE_TOKEN_PATH, {
            "grant_type": "client_credential",
            "appid": app_id,
            "secret": app_secret,
            "force_refresh": False,
        }, None)
        token = result.get("access_token")
        expires_in = result.get("expires_in", 7200)
        if not isinstance(token, str) or not token:
            raise WeChatError("WeChat token response did not contain an access token", outcome_unknown=True)
        try:
            expires_in = max(300, min(int(expires_in), 86400))
        except (TypeError, ValueError):
            expires_in = 7200
        return {"access_token": token, "expires_at": self._expires_at(expires_in)}

    def connect(self, app_id: str, app_secret: str, display_name: str = "") -> dict:
        tokens = self._obtain_token(app_id, app_secret)
        label = display_name.strip()[:128] if isinstance(display_name, str) else ""
        account = self.accounts.upsert_account(
            provider="wechat_official_account",
            platform_account_id=app_id,
            display_name=label or ("微信公众号 " + app_id),
            scopes=["direct_api"],
            access_token=tokens["access_token"],
            refresh_token=None,
            expires_at=tokens["expires_at"],
        )
        try:
            self.accounts.save_provider_credential(account["id"], "app_secret", app_secret)
        except Exception:
            self.accounts.revoke_local(account["id"])
            raise
        return account

    def refresh_access_token(self, account_id: int) -> dict:
        account = self.accounts.get_account(account_id)
        if account is None or account.get("provider") != "wechat_official_account":
            raise ValueError("WeChat Official Account was not found")
        app_secret = self.accounts.get_provider_credential(account_id, "app_secret")
        if not app_secret:
            raise WeChatError("WeChat AppSecret is unavailable; reconnect the account")
        tokens = self._obtain_token(account["platform_account_id"], app_secret)
        self.accounts.update_tokens(account_id, tokens["access_token"], None, tokens["expires_at"])
        return self.accounts.get_account(account_id)

    def access_token(self, account_id: int) -> str:
        account = self.accounts.get_account(account_id)
        if account is None or account.get("provider") != "wechat_official_account":
            raise ValueError("WeChat Official Account was not found")
        tokens = self.accounts.get_tokens(account_id)
        expires_at = account.get("expires_at")
        try:
            expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00")) if expires_at else None
        except (TypeError, ValueError):
            expiry = None
        if tokens and tokens.get("access_token") and expiry and expiry > datetime.now(timezone.utc) + timedelta(seconds=self.TOKEN_REFRESH_MARGIN_SECONDS):
            return tokens["access_token"]
        self.refresh_access_token(account_id)
        latest = self.accounts.get_tokens(account_id)
        if not latest or not latest.get("access_token"):
            raise WeChatError("WeChat access token could not be refreshed")
        return latest["access_token"]

    @staticmethod
    def _check_image_signature(content_type: str, payload: bytes) -> None:
        signatures = {
            "image/jpeg": payload.startswith(b"\xff\xd8\xff"),
            "image/png": payload.startswith(b"\x89PNG\r\n\x1a\n"),
        }
        if content_type not in signatures or not signatures[content_type]:
            raise ValueError("WeChat accepts only valid JPEG or PNG images for article content")

    def upload_cover(self, account_id: int, filename: str, content_type: str, payload: bytes) -> dict:
        if not isinstance(payload, bytes) or not 1 <= len(payload) <= self.MAX_COVER_BYTES:
            raise ValueError("WeChat cover image must be a JPEG no larger than 64 KiB")
        self._check_image_signature(content_type, payload)
        if content_type != "image/jpeg":
            raise ValueError("WeChat permanent thumbnail covers must be JPEG")
        token = self.access_token(account_id)
        result = self._request_multipart(
            self.MATERIAL_ADD_PATH, token, "thumb", filename, content_type, payload,
        )
        media_id = result.get("media_id")
        if not isinstance(media_id, str) or not media_id:
            raise WeChatError("WeChat cover upload response did not contain a media id", outcome_unknown=True)
        self.accounts.save_uploaded_media(
            account_id, media_id, os.path.basename(filename or "cover.jpg"),
            "wechat_thumb_jpeg", hashlib.sha256(payload).hexdigest(),
        )
        return {"media_id": media_id, "filename": os.path.basename(filename or "cover.jpg")}

    def upload_inline_image(self, account_id: int, filename: str,
                            content_type: str, payload: bytes) -> dict:
        if not isinstance(payload, bytes) or not 1 <= len(payload) < self.MAX_INLINE_IMAGE_BYTES:
            raise ValueError("WeChat article body images must be smaller than 1 MiB")
        self._check_image_signature(content_type, payload)
        token = self.access_token(account_id)
        result = self._request_multipart(
            self.UPLOAD_IMAGE_PATH, token, "", filename, content_type, payload,
        )
        url = result.get("url")
        parsed = urlparse(url) if isinstance(url, str) else None
        if (not parsed or parsed.scheme not in {"http", "https"} or parsed.hostname not in {"mmbiz.qpic.cn", "mmbiz.qlogo.cn"} or parsed.username or parsed.password):
            raise WeChatError("WeChat inline image response did not contain a recognized media URL", outcome_unknown=True)
        self.accounts.save_uploaded_media(
            account_id, url, os.path.basename(filename or "image"),
            "wechat_inline_image", hashlib.sha256(payload).hexdigest(),
        )
        return {"url": url, "filename": os.path.basename(filename or "image")}

    def create_draft(self, account_id: int, article: dict) -> dict:
        if not isinstance(article, dict):
            raise ValueError("Article payload must be an object")
        title = article.get("title")
        author = article.get("author", "")
        digest = article.get("digest", "")
        content = article.get("content")
        thumb_media_id = article.get("thumb_media_id")
        source_url = article.get("content_source_url", "")
        if not isinstance(title, str) or not 1 <= len(title.strip()) <= 64:
            raise ValueError("WeChat article title must contain 1–64 characters")
        if not isinstance(content, str) or not content.strip() or len(content) >= 20000 or len(content.encode("utf-8")) >= 1024 * 1024:
            raise ValueError("WeChat article content must be under 20,000 characters and 1 MiB")
        if not isinstance(author, str) or len(author) > 16:
            raise ValueError("WeChat article author is too long")
        if not isinstance(digest, str) or len(digest) > 120:
            raise ValueError("WeChat article digest is too long")
        if not isinstance(thumb_media_id, str) or not self.accounts.owns_uploaded_media(account_id, [thumb_media_id]):
            raise ValueError("Upload a permanent JPEG thumbnail cover for this WeChat account first")
        covers = {item["provider_image_id"] for item in self.accounts.list_uploaded_media(account_id, "wechat_thumb_jpeg")}
        if thumb_media_id not in covers:
            raise ValueError("The selected cover does not belong to this WeChat account")
        if source_url:
            parsed = urlparse(source_url)
            if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
                raise ValueError("Article source URL must be a credential-free HTTPS URL")
        inline_urls = {item["provider_image_id"] for item in self.accounts.list_uploaded_media(account_id, "wechat_inline_image")}
        sanitizer = _ArticleHTMLSanitizer(inline_urls)
        sanitizer.feed(content)
        sanitized_content = sanitizer.result()
        if sanitizer.invalid_images:
            raise ValueError("Article contains images that were not uploaded through the WeChat image endpoint")
        if not sanitized_content.strip():
            raise ValueError("Article content is empty after HTML sanitization")
        if len(sanitized_content.encode("utf-8")) >= 1024 * 1024:
            raise ValueError("Sanitized WeChat article HTML exceeds 1 MiB")
        access_token = self.access_token(account_id)
        payload_article = {
            "title": title.strip(),
            "author": author,
            "digest": digest,
            "content": sanitized_content,
            "thumb_media_id": thumb_media_id,
            "need_open_comment": int(article.get("need_open_comment", 0)),
            "only_fans_can_comment": int(article.get("only_fans_can_comment", 0)),
        }
        if source_url:
            payload_article["content_source_url"] = source_url
        if payload_article["need_open_comment"] not in {0, 1} or payload_article["only_fans_can_comment"] not in {0, 1}:
            raise ValueError("WeChat comment settings must be 0 or 1")
        result = self._request_json(
            self.DRAFT_ADD_PATH, {"articles": [payload_article]}, access_token,
        )
        media_id = result.get("media_id")
        if not isinstance(media_id, str) or not media_id:
            raise WeChatError("WeChat draft response did not contain a media id", outcome_unknown=True)
        return self.accounts.save_wechat_draft(account_id, media_id, title.strip())

    def submit_publish(self, account_id: int, media_id: str) -> dict:
        drafts = {item["media_id"] for item in self.accounts.list_wechat_drafts(account_id)}
        if media_id not in drafts:
            raise ValueError("Only a draft created and tracked by this MediaForge account can be submitted")
        access_token = self.access_token(account_id)
        result = self._request_json(
            self.FREEPUBLISH_SUBMIT_PATH, {"media_id": media_id}, access_token,
        )
        publish_id = result.get("publish_id")
        if not isinstance(publish_id, str) or not publish_id:
            raise WeChatError("WeChat publish response did not contain a publish id", outcome_unknown=True)
        return {"media_id": media_id, "publish_id": publish_id, "msg_data_id": result.get("msg_data_id")}

    @staticmethod
    def _analytics_dates(begin_date: str, end_date: str) -> tuple[date, date]:
        pattern = re.compile(r"^\\d{4}-\\d{2}-\\d{2}$")
        if (not isinstance(begin_date, str) or not pattern.fullmatch(begin_date)
                or not isinstance(end_date, str) or not pattern.fullmatch(end_date)):
            raise ValueError("Analytics dates must use YYYY-MM-DD format")
        try:
            begin = date.fromisoformat(begin_date)
            end = date.fromisoformat(end_date)
        except ValueError as exc:
            raise ValueError("Analytics dates must be valid calendar dates") from exc
        if begin < WeChatConnector.ANALYTICS_DATA_START:
            raise ValueError("WeChat published-content analytics are available from 2025-11-01")
        # WeChat reporting dates follow China Standard Time, not the server's locale.
        china_tz = timezone(timedelta(hours=8))
        latest = datetime.now(china_tz).date() - timedelta(days=1)
        if end > latest:
            raise ValueError("WeChat analytics can be queried only through yesterday (China Standard Time)")
        if end < begin:
            raise ValueError("Analytics end_date must not be earlier than begin_date")
        return begin, end

    def get_analytics(self, account_id: int, report_type: str,
                      begin_date: str, end_date: str) -> dict:
        if report_type not in self.ANALYTICS_ENDPOINTS:
            raise ValueError("Unsupported WeChat analytics report type")
        begin, end = self._analytics_dates(begin_date, end_date)
        if report_type in {"daily_read", "daily_share", "article_detail"} and begin != end:
            raise ValueError("This WeChat analytics report accepts exactly one date per request")
        if report_type == "account_summary" and (end - begin).days >= 30:
            raise ValueError("Account summary date range must be no more than 30 calendar days")
        access_token = self.access_token(account_id)
        result = self._request_json(
            self.ANALYTICS_ENDPOINTS[report_type],
            {"begin_date": begin.isoformat(), "end_date": end.isoformat()},
            access_token,
        )
        records = result.get("list", [])
        if not isinstance(records, list):
            raise WeChatError("WeChat analytics response did not contain a valid list", outcome_unknown=False)
        return {
            "report_type": report_type,
            "begin_date": begin.isoformat(),
            "end_date": end.isoformat(),
            "list": records,
            "is_delay": result.get("is_delay"),
            "notice": (
                "微信统计可能延迟；空 list 不等于零阅读，也不等于账号无权限。"
                "请结合 is_delay 和微信公众平台后台判断。"
            ),
        }

    def get_publish_status(self, account_id: int, publish_id: str) -> dict:
        if not isinstance(publish_id, str) or not publish_id or len(publish_id) > 256:
            raise ValueError("Invalid WeChat publish id")
        access_token = self.access_token(account_id)
        result = self._request_json(self.FREEPUBLISH_GET_PATH, {"publish_id": publish_id}, access_token)
        try:
            status = int(result.get("publish_status"))
        except (TypeError, ValueError):
            raise WeChatError("WeChat publish status response was invalid", outcome_unknown=True)
        labels = {
            0: "published", 1: "publishing", 2: "originality_review_failed",
            3: "publish_failed", 4: "platform_review_rejected", 5: "deleted", 6: "system_blocked",
        }
        urls = []
        detail = result.get("article_detail")
        if isinstance(detail, dict):
            for item in detail.get("item", []):
                if isinstance(item, dict) and isinstance(item.get("article_url"), str):
                    urls.append(item["article_url"])
        return {
            "publish_id": publish_id,
            "publish_status": status,
            "status_label": labels.get(status, "unknown"),
            "article_urls": urls,
            "fail_idx": result.get("fail_idx", []),
        }
