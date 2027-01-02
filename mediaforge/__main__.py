"""Run the MediaForge local-first MVP with: python -m mediaforge."""
from __future__ import annotations

import hashlib
import json
import os
import hmac
import ipaddress
import re
import secrets
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from datetime import date
from urllib.parse import parse_qs, unquote, urlparse

from .ingestion import IngestionService
from .analytics import normalize_analytics_records, PLATFORMS
from .performance import build_performance_report
from .feeds import parse_opml, render_opml
from .articles import ArticleLibrary
from .config import get_database_path
from .briefs import ResearchBriefBuilder, attach_creator_context
from .ai import (
    AIConfig, AIProviderError, OpenAICompatibleClient,
    generate_article_draft, generate_platform_variant, analyze_creator_profile,
    analyze_research_brief, suggest_draft_titles, compose_draft_text,
    resolve_ai_config, public_ai_settings, write_local_ai_settings,
    clear_local_ai_settings, read_local_ai_settings, test_ai_connection,
    validate_ai_base_url, AI_PROVIDER_PRESETS,
)
from .local_writer import build_local_outline, build_local_platform_variant
from .creator_kit import build_local_content_kit, enrich_kit_with_ai_draft, normalize_goal, GOAL_OPTIONS
from .visual_assets import build_visual_assets, export_asset_pack, list_themes
from .catalog import list_source_templates
from .platforms import get_platform_profile, list_platform_profiles
from .publishing import build_manual_checklist, checklist_to_markdown
from .calendar_export import render_calendar_ics
from .research_export import research_analysis_to_markdown
from .content_review import diagnose_content, validate_source_urls
from .platform_rules import validate_against_rules
from .integrations import list_platform_integrations
from .feature_status import build_capabilities
from .accounts import AccountRepository, TokenVault, TokenVaultError, create_oauth_transaction
from .douyin import DouyinConfig, DouyinConnector, DouyinError
from .wechat import WeChatConnector, WeChatError
from .renderers import render_wechat_html
from .storage import Database
from .topics import TopicEngine
from .source_health import source_health_record
from .manual_import import import_items, ManualImportError

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
if not (WEB / "index.html").is_file():
    WEB = Path(__file__).resolve().parent / "web"
HOST = os.environ.get("MEDIAFORGE_HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", os.environ.get("MEDIAFORGE_PORT", "8765")))
DB_PATH = get_database_path()
MAX_REQUEST_BYTES = 64 * 1024
MAX_IMPORT_REQUEST_BYTES = 4 * 1024 * 1024
MAX_DRAFT_REQUEST_BYTES = 1024 * 1024
MAX_OPML_REQUEST_BYTES = 600 * 1024
AUTH_TOKEN = os.environ.get("MEDIAFORGE_AUTH_TOKEN", "")
ALLOW_LOCAL_CONTAINER_BIND = os.environ.get("MEDIAFORGE_ALLOW_LOCAL_CONTAINER_BIND", "").lower() == "true"
# 嵌入框架策略：sameorigin（默认，保持原行为：仅同源可嵌入）/ deny（阻断一切嵌入）/
# allow（不发送帧阻断头，供把工作台嵌入作者本人站点的 iframe 使用；宿主需自行保证嵌入边界）。
FRAME_MODE = os.environ.get("MEDIAFORGE_FRAME_MODE", "sameorigin").lower()
SESSION_COOKIE = "mediaforge_session"
SESSION_TTL_SECONDS = 12 * 60 * 60
LOGIN_PASSWORD = os.environ.get("MEDIAFORGE_ACCESS_PASSWORD", "") or AUTH_TOKEN


def _session_signature(secret: str, issued_at: int) -> str:
    payload = f"dsh-mediaforge-session:v1:{issued_at}".encode("ascii")
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def _verify_session_cookie(value: str, secret: str, now: int | None = None) -> bool:
    if not value or not secret:
        return False
    try:
        issued_text, supplied = value.split(".", 1)
        issued_at = int(issued_text)
    except (ValueError, TypeError):
        return False
    current = int(time.time() if now is None else now)
    if issued_at > current + 60 or current - issued_at > SESSION_TTL_SECONDS:
        return False
    expected = _session_signature(secret, issued_at)
    return hmac.compare_digest(supplied, expected)


def ensure_persistent_token_key() -> None:
    """Create a one-time token-encryption key on a persistent volume when explicitly enabled."""
    if os.environ.get(TokenVault.ENV_KEY):
        TokenVault()
        return
    if os.environ.get("MEDIAFORGE_AUTO_GENERATE_TOKEN_KEY", "").lower() != "true":
        return
    key_path = Path(os.environ.get(
        "MEDIAFORGE_TOKEN_KEY_FILE",
        str(Path(DB_PATH).parent / ".mediaforge-token-encryption-key"),
    ))
    key_path.parent.mkdir(parents=True, exist_ok=True)
    if key_path.exists():
        value = key_path.read_text(encoding="ascii").strip()
    else:
        if Path(DB_PATH).exists():
            raise RuntimeError(
                "The MediaForge database exists but its token-encryption key is missing. "
                "Restore the key backup; refusing to generate a replacement."
            )
        value = TokenVault.generate_key()
        try:
            descriptor = os.open(key_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            value = key_path.read_text(encoding="ascii").strip()
        else:
            with os.fdopen(descriptor, "w", encoding="ascii") as stream:
                stream.write(value + "\n")
                stream.flush()
                os.fsync(stream.fileno())
    os.environ[TokenVault.ENV_KEY] = value
    TokenVault()


def ensure_safe_bind(host: str, auth_token: str,
                     allow_local_container_bind: bool = False) -> None:
    """Refuse network-wide binding unless auth or an explicit local-container opt-in exists."""
    if host == "localhost":
        return
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if not loopback and not auth_token.strip() and not allow_local_container_bind:
        raise RuntimeError(
            "Refusing non-loopback bind without MEDIAFORGE_AUTH_TOKEN. "
            "Keep MEDIAFORGE_HOST on 127.0.0.1/::1 or configure a strong token."
        )


class MediaForgeHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, address, handler, service=None):
        super().__init__(address, handler)
        self.service = service or IngestionService(Database(DB_PATH))
        self.auth_token = AUTH_TOKEN
        self.login_password = LOGIN_PASSWORD
        self.allow_local_container_bind = ALLOW_LOCAL_CONTAINER_BIND


class Handler(BaseHTTPRequestHandler):
    server_version = "MediaForge/0.3"

    def _send(self, status: int, body: bytes, content_type: str, extra_headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if FRAME_MODE == "deny":
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        elif FRAME_MODE == "allow":
            # 嵌入到外部站点 iframe 时不发送帧阻断头；其余安全头仍保留。
            pass
        else:
            self.send_header("X-Frame-Options", "SAMEORIGIN")
            self.send_header("Content-Security-Policy", "frame-ancestors 'self'")
        self.send_header("Cache-Control", "no-store" if content_type.startswith("application/json") else "no-cache")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict | list, extra_headers: dict | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", extra_headers)

    def _cookie(self, name: str) -> str:
        jar = SimpleCookie()
        try:
            jar.load(self.headers.get("Cookie", ""))
        except Exception:
            return ""
        morsel = jar.get(name)
        return morsel.value if morsel else ""

    def _session_authenticated(self) -> bool:
        secret = getattr(self.server, "auth_token", "")
        return _verify_session_cookie(self._cookie(SESSION_COOKIE), secret)

    def _same_origin_request(self) -> bool:
        origin = self.headers.get("Origin", "")
        if not origin:
            return False
        parsed = urlparse(origin)
        forwarded_host = self.headers.get("X-Forwarded-Host", "")
        request_host = (forwarded_host.split(",", 1)[0].strip() if forwarded_host
                        else self.headers.get("Host", "").strip())
        forwarded_proto = self.headers.get("X-Forwarded-Proto", "")
        request_scheme = forwarded_proto.split(",", 1)[0].strip() if forwarded_proto else parsed.scheme
        return bool(parsed.netloc and parsed.netloc.lower() == request_host.lower()
                    and parsed.scheme == request_scheme)

    def _session_cookie_header(self, clear: bool = False) -> str:
        path = os.environ.get("MEDIAFORGE_COOKIE_PATH", "/")
        secure = self.headers.get("X-Forwarded-Proto", "").lower() == "https"
        if not secure:
            host = urlparse("//" + self.headers.get("Host", "")).hostname
            secure = host not in {"localhost", "127.0.0.1", "::1"}
        if clear:
            cookie = f"{SESSION_COOKIE}=; Path={path}; HttpOnly; SameSite=Strict; Max-Age=0"
            return cookie + ("; Secure" if secure else "")
        issued_at = int(time.time())
        signature = _session_signature(self.server.auth_token, issued_at)
        cookie = f"{SESSION_COOKIE}={issued_at}.{signature}; Path={path}; HttpOnly; SameSite=Strict; Max-Age={SESSION_TTL_SECONDS}"
        return cookie + ("; Secure" if secure else "")

    def _guard_api_request(self) -> bool:
        """Protect remote API access with a bearer token or same-origin owner session."""
        path = urlparse(self.path).path
        if not path.startswith("/api/") or path in {"/api/auth/status", "/api/auth/login"}:
            return True

        expected_token = getattr(self.server, "auth_token", "")
        if expected_token:
            supplied = self.headers.get("Authorization", "")
            bearer_ok = hmac.compare_digest(supplied, "Bearer " + expected_token)
            session_ok = self._session_authenticated()
            if not (bearer_ok or session_ok):
                self._json(401, {"error": "请先登录 MediaForge 工作台"})
                return False
            if session_ok and self.command in {"POST", "PUT", "PATCH", "DELETE"}:
                if not self._same_origin_request():
                    self._json(403, {"error": "跨站请求已拦截，请从工作台页面重新操作"})
                    return False

        bound_host = str(self.server.server_address[0])
        try:
            bound_loopback = ipaddress.ip_address(bound_host).is_loopback
        except ValueError:
            bound_loopback = bound_host == "localhost"

        local_container = getattr(self.server, "allow_local_container_bind", False)
        if bound_loopback or local_container:
            parsed_host = urlparse("//" + self.headers.get("Host", ""))
            host_name = (parsed_host.hostname or "").lower()
            try:
                port = parsed_host.port
            except ValueError:
                port = None
            allowed_hosts = {"localhost", "127.0.0.1", "::1"}
            if bound_loopback:
                allowed_hosts.add(bound_host.lower())
            if (host_name not in allowed_hosts
                    or port != self.server.server_address[1]):
                self._json(403, {"error": "Invalid local Host header"})
                return False

            origin = self.headers.get("Origin")
            if origin:
                parsed_origin = urlparse(origin)
                origin_host = (parsed_origin.hostname or "").lower()
                try:
                    origin_port = parsed_origin.port
                except ValueError:
                    origin_port = None
                loopback_health_probe = (
                    path == "/api/health"
                    and self.command == "GET"
                    and parsed_origin.scheme == "http"
                    and origin_host in {"127.0.0.1", "localhost", "::1"}
                )
                if not loopback_health_probe and (
                        parsed_origin.scheme != "http"
                        or origin_host != host_name
                        or origin_port != self.server.server_address[1]):
                    self._json(403, {"error": "Cross-origin API requests are blocked"})
                    return False
        return True

    def _read_json(self, max_bytes: int = MAX_REQUEST_BYTES) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Invalid Content-Length") from exc
        if length <= 0 or length > max_bytes:
            raise ValueError(f"Request body must be between 1 byte and {max_bytes} bytes")
        raw = self.rfile.read(length)
        try:
            value = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("Request body must be valid UTF-8 JSON") from exc
        if not isinstance(value, dict):
            raise ValueError("JSON request body must be an object")
        return value

    def do_OPTIONS(self) -> None:
        """Allow read-only cross-origin health checks from the DSH Web plugin panel."""
        path = urlparse(self.path).path
        headers = {
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, OPTIONS",
            "Access-Control-Allow-Headers": "Authorization, Content-Type",
            "Access-Control-Max-Age": "600",
        }
        if path in {"/healthz", "/api/health"}:
            return self._send(204, b"", "text/plain; charset=utf-8", headers)
        return self._json(404, {"error": "API endpoint not found"})

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/healthz":
            return self._json(200, {"ok": True, "name": "DSH MediaForge", "version": "0.7.1"},
                              {"Access-Control-Allow-Origin": "*"})
        if not self._guard_api_request():
            return
        if path == "/api/auth/status":
            required = bool(getattr(self.server, "auth_token", ""))
            authenticated = (not required or self._session_authenticated()
                             or hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + self.server.auth_token))
            return self._json(200, {"required": required, "authenticated": authenticated})
        if path == "/api/health":
            return self._json(200, {
                "ok": True, "name": "DSH MediaForge", "version": "0.7.1",
                "stage": "creator-workflow-workbench",
                "capabilities": ["rss_atom_ingestion", "opml_import_export", "sqlite_persistence", "creator_profile", "creator_article_import", "ai_profile_suggestions", "rule_based_topics", "topic_lifecycle", "research_briefs", "openai_compatible_ai", "platform_variants", "wechat_html_export", "draft_revisions", "content_diagnostics", "platform_integration_catalog", "wechat_published_content_analytics", "normalized_creator_analytics_import", "manual_publishing_checklists", "overview_dashboard", "source_templates", "item_to_topic", "draft_compose", "full_backup_export"],
            }, {"Access-Control-Allow-Origin": "*"})
        if path == "/api/sources":
            return self._json(200, {"sources": self.server.service.db.list_sources()})
        if path == "/api/sources/health":
            records = [source_health_record(source)
                       for source in self.server.service.db.list_sources(include_internal=True)]
            summary = {"ok": 0, "degraded": 0, "failing": 0, "never_fetched": 0}
            for record in records:
                summary[record["health"]] = summary.get(record["health"], 0) + 1
            return self._json(200, {"sources": records, "summary": summary})
        if path == "/api/sources/templates":
            return self._json(200, list_source_templates())
        if path == "/api/sources/export-opml":
            xml = render_opml(self.server.service.db.list_sources()).encode("utf-8")
            return self._send(200, xml, "text/x-opml; charset=utf-8")
        if path == "/api/calendar/upcoming":
            try:
                days = int(parse_qs(parsed.query).get("days", ["7"])[0])
                days = max(1, min(days, 60))
                entries = [entry for entry in self.server.service.db.list_calendar_entries(limit=500)
                           if entry.get("status") in ("planned", "ready")]
                from datetime import datetime, timedelta, timezone
                now = datetime.now(timezone.utc)
                end = now + timedelta(days=days)
                upcoming = []
                for entry in entries:
                    raw = str(entry.get("scheduled_at") or "")
                    try:
                        stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                        if stamp.tzinfo is None:
                            stamp = stamp.replace(tzinfo=timezone.utc)
                    except ValueError:
                        continue
                    if now - timedelta(hours=12) <= stamp <= end:
                        upcoming.append(entry)
                upcoming.sort(key=lambda entry: str(entry.get("scheduled_at") or ""))
                return self._json(200, {"entries": upcoming, "count": len(upcoming), "days": days})
            except ValueError:
                return self._json(400, {"error": "days must be an integer"})
        if path == "/api/calendar/export.ics":
            entries = self.server.service.db.list_calendar_entries(limit=1000)
            body = render_calendar_ics(entries).encode("utf-8")
            return self._send(200, body, "text/calendar; charset=utf-8")
        if path == "/api/calendar":
            params = parse_qs(parsed.query)
            start_date = params.get("start_date", [None])[0]
            end_date = params.get("end_date", [None])[0]
            platform = params.get("platform", [None])[0]
            status = params.get("status", [None])[0]
            try:
                for value in (start_date, end_date):
                    if value is not None:
                        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                            raise ValueError("Dates must use YYYY-MM-DD")
                        date.fromisoformat(value)
                if start_date and end_date and start_date > end_date:
                    raise ValueError("start_date cannot be later than end_date")
                if platform is not None:
                    get_platform_profile(platform)
                if status is not None and status not in {"planned", "ready", "published", "cancelled"}:
                    raise ValueError("Unsupported calendar status")
                entries = self.server.service.db.list_calendar_entries(
                    start_date=start_date, end_date=end_date,
                    platform=platform, status=status,
                )
                return self._json(200, {"entries": entries, "count": len(entries)})
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
        if path == "/api/profile":
            return self._json(200, {"profile": self.server.service.db.get_profile()})
        if path == "/api/topics":
            try:
                status = parse_qs(parsed.query).get("status", [None])[0]
                return self._json(200, {"topics": self.server.service.db.list_topics(status=status)})
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
        if path.startswith("/api/topics/") and path.endswith("/brief/analyses"):
            try:
                topic_id = int(path[len("/api/topics/"):-len("/brief/analyses")])
                analyses = self.server.service.db.list_research_analyses(topic_id)
                return self._json(200, {"analyses": analyses, "count": len(analyses)})
            except ValueError:
                return self._json(400, {"error": "Topic id must be an integer"})
        if path.startswith("/api/research-analyses/") and path.endswith("/export.md"):
            try:
                analysis_id = int(path[len("/api/research-analyses/"):-len("/export.md")])
                record = self.server.service.db.get_research_analysis(analysis_id)
                if record is None:
                    return self._json(404, {"error": "Research analysis not found"})
                body = research_analysis_to_markdown(record).encode("utf-8")
                return self._send(200, body, "text/markdown; charset=utf-8")
            except ValueError:
                return self._json(400, {"error": "Research analysis id must be an integer"})
        if path.startswith("/api/research-analyses/"):
            try:
                analysis_id = int(path[len("/api/research-analyses/"):])
                record = self.server.service.db.get_research_analysis(analysis_id)
                if record is None:
                    return self._json(404, {"error": "Research analysis not found"})
                return self._json(200, {"record": record})
            except ValueError:
                return self._json(400, {"error": "Research analysis id must be an integer"})
        if path.startswith("/api/topics/") and path.endswith("/brief"):
            try:
                topic_id = int(path[len("/api/topics/"):-len("/brief")])
                builder = ResearchBriefBuilder(self.server.service.db)
                brief = builder.build(topic_id)
                if parse_qs(parsed.query).get("format", ["json"])[0] in {"md", "markdown"}:
                    body = builder.to_markdown(brief).encode("utf-8")
                    return self._send(200, body, "text/markdown; charset=utf-8")
                return self._json(200, brief)
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
            except KeyError as exc:
                return self._json(404, {"error": str(exc)})
        match = re.fullmatch(r"/api/topics/(\d+)", path)
        if match:
            detail = self.server.service.db.get_topic_detail(int(match.group(1)))
            if detail is None:
                return self._json(404, {"error": "Topic not found"})
            return self._json(200, {"topic": detail})
        if path == "/api/analytics/performance":
            params = parse_qs(parsed.query)
            platform = params.get("platform", [None])[0]
            account_label = params.get("account_label", [None])[0]
            start_date = params.get("start_date", [None])[0]
            end_date = params.get("end_date", [None])[0]
            try:
                if platform is not None and platform not in PLATFORMS:
                    raise ValueError("Unsupported analytics platform")
                for value in (start_date, end_date):
                    if value is not None:
                        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                            raise ValueError("Dates must use YYYY-MM-DD")
                        date.fromisoformat(value)
                if start_date and end_date and start_date > end_date:
                    raise ValueError("start_date cannot be later than end_date")
                records = self.server.service.db.list_creator_analytics(
                    platform=platform, account_label=account_label,
                    start_date=start_date, end_date=end_date, limit=1000,
                )
                report = build_performance_report(records)
                report["filters"] = {
                    "platform": platform, "account_label": account_label,
                    "start_date": start_date, "end_date": end_date,
                }
                report["notice"] = "分析仅基于已导入观测数据；不会跨平台、跨指标或跨单位混算，也不会将账号级数据归因到具体作品。"
                return self._json(200, report)
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
        if path == "/api/analytics":
            params = parse_qs(parsed.query)
            platform = params.get("platform", [None])[0]
            account_label = params.get("account_label", [None])[0]
            start_date = params.get("start_date", [None])[0]
            end_date = params.get("end_date", [None])[0]
            try:
                if platform is not None and platform not in PLATFORMS:
                    raise ValueError("Unsupported analytics platform")
                for value in (start_date, end_date):
                    if value is not None:
                        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                            raise ValueError("Dates must use YYYY-MM-DD")
                        date.fromisoformat(value)
                if start_date and end_date and start_date > end_date:
                    raise ValueError("start_date cannot be later than end_date")
                limit = int(params.get("limit", ["200"])[0])
                records = self.server.service.db.list_creator_analytics(
                    platform=platform, account_label=account_label,
                    start_date=start_date, end_date=end_date, limit=limit,
                )
                return self._json(200, {"records": records, "count": len(records)})
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
        if path == "/api/articles":
            return self._json(200, {"articles": self.server.service.db.list_creator_articles()})
        if path == "/api/articles/export":
            try:
                limit = int(parse_qs(parsed.query).get("limit", ["100"])[0])
                articles = self.server.service.db.export_creator_articles(limit)
                export_format = parse_qs(parsed.query).get("format", ["json"])[0]
                if export_format == "json":
                    body = json.dumps({"articles": articles}, ensure_ascii=False).encode("utf-8")
                    content_type = "application/json; charset=utf-8"
                elif export_format in {"md", "markdown"}:
                    sections = []
                    for article in articles:
                        sections.append(f"# {article['title']}\n\n{article['content_text']}\n")
                        if article.get("source_url"):
                            sections.append(f"Source: {article['source_url']}\n")
                    body = ("\n---\n\n".join(sections)).encode("utf-8")
                    content_type = "text/markdown; charset=utf-8"
                else:
                    return self._json(400, {"error": "format must be json or markdown"})
                if len(body) > 10 * 1024 * 1024:
                    return self._json(413, {"error": "Article export exceeds the 10 MiB response limit"})
                return self._send(200, body, content_type)
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
        if path == "/api/ai/status":
            config = resolve_ai_config()
            if not config.configured:
                return self._json(200, {
                    "configured": False,
                    "credential_present": bool(config.api_key),
                    "source": config.source,
                    "env_locked": bool(AIConfig.from_env().configured),
                    "presets": AI_PROVIDER_PRESETS,
                })
            try:
                status = OpenAICompatibleClient(config).status()
                storage = ("environment_only" if config.source == "environment"
                           else ("local_file_0600" if config.source == "local_settings" else "none"))
                status.update({
                    "source": config.source,
                    "env_locked": config.source == "environment",
                    "credential_storage": storage,
                    "presets": AI_PROVIDER_PRESETS,
                })
                return self._json(200, status)
            except AIProviderError as exc:
                return self._json(200, {"configured": False, "error": str(exc), "source": config.source})
        if path == "/api/ai/settings":
            return self._json(200, {"settings": public_ai_settings()})
        if path == "/api/platforms":
            return self._json(200, {"platforms": list_platform_profiles()})
        if path == "/api/capabilities":
            # 机读能力清单，与 mediaforge/capabilities.json、docs/FEATURE_STATUS.md 同源。
            return self._json(200, build_capabilities())
        if path == "/api/publishing/checklist":
            try:
                params = parse_qs(parsed.query)
                platform = params.get("platform", [""])[0]
                if not platform:
                    raise ValueError("platform is required")
                checklist = build_manual_checklist(platform)
                if params.get("format", [""])[0].lower() == "json":
                    return self._json(200, checklist)
                body = checklist_to_markdown(checklist).encode("utf-8")
                return self._send(200, body, "text/markdown; charset=utf-8")
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
        if path == "/oauth/douyin/callback":
            return self._handle_douyin_callback(parsed)
        if path.startswith("/api/accounts/") and path.endswith("/wechat/analytics"):
            try:
                account_id = int(path[len("/api/accounts/"):-len("/wechat/analytics")].strip("/"))
                params = parse_qs(parsed.query)
                report_type = params.get("report_type", [""])[0]
                begin_date = params.get("begin_date", [""])[0]
                end_date = params.get("end_date", [""])[0]
                if not report_type or not begin_date or not end_date:
                    return self._json(400, {
                        "error": "report_type, begin_date and end_date are required",
                    })
                if not os.environ.get(TokenVault.ENV_KEY):
                    return self._json(503, {
                        "error": "Configure MEDIAFORGE_TOKEN_ENCRYPTION_KEY before reading account analytics",
                    })
                repository = AccountRepository(self.server.service.db, TokenVault())
                account = repository.get_account(account_id)
                if (account is None or account.get("provider") != "wechat_official_account"
                        or account.get("status") != "connected"):
                    return self._json(404, {"error": "Connected WeChat Official Account not found"})
                report = WeChatConnector(repository).get_analytics(
                    account_id, report_type, begin_date, end_date,
                )
                return self._json(200, {"analytics": report})
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
            except TokenVaultError:
                return self._json(503, {"error": "Account token encryption is unavailable"})
            except WeChatError as exc:
                if exc.error_code in {48001, 61007}:
                    status_code = 403
                    message = (
                        "该公众号当前不具备此数据统计权限，或未向第三方授权所需权限；"
                        "请核对账号主体/认证状态及微信后台接口权限。"
                    )
                elif exc.error_code in {61500, 61501}:
                    status_code = 400
                    message = "微信拒绝了统计日期范围，请检查日期格式和接口跨度限制。"
                else:
                    status_code = 502
                    message = str(exc)
                return self._json(status_code, {
                    "error": message,
                    "errcode": exc.error_code,
                })
        if path.startswith("/api/accounts/") and path.endswith("/wechat/drafts"):
            try:
                account_id = int(path[len("/api/accounts/"):-len("/wechat/drafts")].strip("/"))
                repository = AccountRepository(self.server.service.db)
                account = repository.get_account(account_id)
                if account is None or account.get("provider") != "wechat_official_account":
                    return self._json(404, {"error": "WeChat Official Account not found"})
                return self._json(200, {"drafts": repository.list_wechat_drafts(account_id)})
            except ValueError:
                return self._json(400, {"error": "Account id must be an integer"})
        if path.startswith("/api/accounts/") and path.endswith("/publications"):
            try:
                account_id = int(path[len("/api/accounts/"):-len("/publications")].strip("/"))
                repository = AccountRepository(self.server.service.db)
                account = repository.get_account(account_id)
                if account is None:
                    return self._json(404, {"error": "Connected account not found"})
                return self._json(200, {"submissions": repository.list_submissions(account_id)})
            except ValueError:
                return self._json(400, {"error": "Account id must be an integer"})
        if path == "/api/accounts":
            try:
                vault = TokenVault() if os.environ.get(TokenVault.ENV_KEY) else None
            except TokenVaultError:
                return self._json(503, {"error": "Account token encryption is misconfigured; account operations are unavailable"})
            repository = AccountRepository(self.server.service.db, vault)
            return self._json(200, {
                "accounts": repository.list_accounts(),
                "token_encryption_configured": vault is not None,
                "douyin_app_configured": all(os.environ.get(name) for name in ("MEDIAFORGE_DOUYIN_CLIENT_KEY", "MEDIAFORGE_DOUYIN_CLIENT_SECRET", "MEDIAFORGE_DOUYIN_REDIRECT_URI")),
                "notice": "账号列表不包含访问令牌；抖音已支持 OAuth 与基础资料读取，其他平台连接器仍按平台实现。",
            })
        if path == "/api/integrations":
            return self._json(200, {
                "integrations": list_platform_integrations(),
                "notice": "能力目录展示各平台官方能力与 MediaForge 实现状态；不代表任何账号已经授权，具体以 connector_status 和账号列表为准。",
            })

        if path == "/api/drafts":
            return self._json(200, {"drafts": self.server.service.db.list_drafts()})
        if path.startswith("/api/draft-variants/") and path.endswith("/export"):
            try:
                variant_id = int(path[len("/api/draft-variants/"):-len("/export")])
                variant = self.server.service.db.get_draft_variant(variant_id)
                if variant is None:
                    return self._json(404, {"error": "Variant not found"})
                if parse_qs(parsed.query).get("format", ["markdown"])[0] == "html":
                    if variant["platform"] != "wechat":
                        return self._json(400, {"error": "HTML export is currently available for WeChat variants only"})
                    body = render_wechat_html(variant["body_markdown"]).encode("utf-8")
                    return self._send(200, body, "text/html; charset=utf-8")
                return self._send(200, variant["body_markdown"].encode("utf-8"), "text/markdown; charset=utf-8")
            except ValueError:
                return self._json(400, {"error": "Variant id must be an integer"})
        if path.startswith("/api/drafts/") and path.endswith("/export"):
            try:
                draft_id = int(path[len("/api/drafts/"):-len("/export")])
                draft = self.server.service.db.get_draft(draft_id)
                if draft is None:
                    return self._json(404, {"error": "Draft not found"})
                if parse_qs(parsed.query).get("format", ["markdown"])[0] == "html":
                    body = render_wechat_html(draft["body_markdown"], draft["title"]).encode("utf-8")
                    return self._send(200, body, "text/html; charset=utf-8")
                body_md = str(draft["body_markdown"] or "")
                title = str(draft["title"] or "").strip()
                first_line = next((line.strip() for line in body_md.splitlines() if line.strip()), "")
                if title and first_line.lstrip("#").strip() != title:
                    body_md = f"# {title}\n\n{body_md}"
                return self._send(200, body_md.encode("utf-8"), "text/markdown; charset=utf-8", {
                    "Content-Disposition": 'attachment; filename="mediaforge-draft-%s.md"' % draft_id,
                })
            except ValueError:
                return self._json(400, {"error": "Draft id must be an integer"})
        match_visuals = re.fullmatch(r"/api/drafts/(\d+)/visuals", path)
        if match_visuals:
            try:
                draft_id = int(match_visuals.group(1))
                draft = self.server.service.db.get_draft(draft_id)
                if draft is None:
                    return self._json(404, {"error": "Draft not found"})
                query = parse_qs(parsed.query)
                platform = get_platform_profile(query.get("platform", ["xiaohongshu"])[0])["id"]
                theme = query.get("theme", ["forest"])[0]
                try:
                    limit = int(query.get("limit", ["6"])[0])
                except ValueError:
                    limit = 6
                visuals = build_visual_assets(
                    draft, platform, theme, self.server.service.db.get_profile(), limit=limit,
                )
                return self._json(200, {"draft_id": draft_id, "visuals": visuals})
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
        match_asset_pack = re.fullmatch(r"/api/drafts/(\d+)/asset-pack", path)
        if match_asset_pack:
            try:
                draft_id = int(match_asset_pack.group(1))
                db = self.server.service.db
                draft = db.get_draft(draft_id)
                if draft is None:
                    return self._json(404, {"error": "Draft not found"})
                query = parse_qs(parsed.query)
                platform = get_platform_profile(query.get("platform", ["xiaohongshu"])[0])["id"]
                theme = query.get("theme", ["forest"])[0]
                variant = next((item for item in db.list_draft_variants(draft_id)
                                if item["platform"] == platform), None)
                filename, payload = export_asset_pack(
                    draft, platform, theme, db.get_profile(),
                    variant_body=variant["body_markdown"] if variant else None,
                    variant_model=variant["model"] if variant else None,
                )
                return self._send(200, payload, "application/zip", {
                    "Content-Disposition": f'attachment; filename="mediaforge-{platform}-{draft_id}-pack.zip"',
                })
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
        if path.startswith("/api/drafts/") and path.endswith("/revisions"):
            try:
                draft_id = int(path[len("/api/drafts/"):-len("/revisions")])
                return self._json(200, {"revisions": self.server.service.db.list_draft_revisions(draft_id)})
            except ValueError:
                return self._json(400, {"error": "Draft id must be an integer"})
        if path.startswith("/api/drafts/") and path.endswith("/variants"):
            try:
                draft_id = int(path[len("/api/drafts/"):-len("/variants")])
                return self._json(200, {"variants": self.server.service.db.list_draft_variants(draft_id)})
            except ValueError:
                return self._json(400, {"error": "Draft id must be an integer"})
        if path.startswith("/api/drafts/"):
            try:
                draft_id = int(path[len("/api/drafts/"):])
                draft = self.server.service.db.get_draft(draft_id)
                if draft is None:
                    return self._json(404, {"error": "Draft not found"})
                return self._json(200, {"draft": draft})
            except ValueError:
                return self._json(400, {"error": "Draft id must be an integer"})
        if path == "/api/profile/analysis":
            return self._json(200, {"analysis": ArticleLibrary(self.server.service.db).analyze()})
        if path == "/api/overview":
            return self._json(200, self.server.service.db.overview())
        if path == "/api/backup":
            backup = self.server.service.db.export_backup()
            body = json.dumps(backup, ensure_ascii=False).encode("utf-8")
            return self._send(200, body, "application/json; charset=utf-8", {
                "Content-Disposition": 'attachment; filename="mediaforge-backup-%s.json"' % backup["exported_at"][:10],
            })
        if path == "/api/dashboard/summary":
            return self._json(200, self.server.service.db.dashboard_summary())
        if path == "/api/items":
            params = parse_qs(parsed.query)
            try:
                limit = int(params.get("limit", ["50"])[0])
                offset = int(params.get("offset", ["0"])[0])
                search = params.get("q", [""])[0].strip()[:100]
                source_raw = params.get("source_id", [""])[0].strip()
                source_id = int(source_raw) if source_raw else None
            except ValueError:
                return self._json(400, {"error": "limit, offset and source_id must be integers"})
            db = self.server.service.db
            return self._json(200, {
                "items": db.list_items(limit, offset, search or None, source_id=source_id),
                "count": db.count_items(search or None, source_id=source_id),
                "limit": max(1, min(limit, 200)), "offset": max(0, offset),
            })

        if path in ("/", "/index.html"):
            target = WEB / "index.html"
        else:
            target = (WEB / path.lstrip("/")).resolve()
            if WEB.resolve() not in target.parents:
                return self._send(403, b"Forbidden", "text/plain; charset=utf-8")
        if not target.is_file():
            return self._send(404, b"Not found", "text/plain; charset=utf-8")
        content_type = ("text/css; charset=utf-8" if target.suffix == ".css"
                        else "application/javascript; charset=utf-8" if target.suffix == ".js"
                        else "text/html; charset=utf-8")
        return self._send(200, target.read_bytes(), content_type)

    def _handle_douyin_callback(self, parsed) -> None:
        params = parse_qs(parsed.query)
        state = params.get("state", [""])[0]
        if not state or len(state) > 128:
            return self._json(400, {"error": "Douyin callback has invalid OAuth state"})
        try:
            config = DouyinConfig.from_env()
            supplied_host = (
                self.headers.get("X-Forwarded-Host", "").split(",", 1)[0].strip()
                or self.headers.get("Host", "")
            ).lower()
            expected_host = urlparse(config.redirect_uri).netloc.lower()
            if supplied_host != expected_host:
                return self._json(403, {"error": "OAuth callback host does not match the configured redirect URI"})
            if not os.environ.get(TokenVault.ENV_KEY):
                return self._json(503, {"error": "Account token encryption is not configured"})
            repository = AccountRepository(self.server.service.db, TokenVault())
            transaction = repository.consume_oauth_transaction(state, "douyin")
            if transaction is None or transaction["redirect_uri"] != config.redirect_uri:
                return self._json(400, {"error": "OAuth state is invalid, expired or already used"})
            if params.get("error"):
                self.send_response(303)
                self.send_header("Location", "/?douyin=cancelled")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            code = params.get("code", [""])[0]
            account = DouyinConnector(config, repository).complete_authorization(code)
            self.send_response(303)
            self.send_header("Location", "/?douyin=connected")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        except (DouyinError, TokenVaultError, ValueError):
            return self._json(400, {"error": "Douyin authorization could not be completed; check app permissions and retry"})

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        if not self._guard_api_request():
            return
        if path == "/api/ai/settings":
            try:
                if AIConfig.from_env().configured:
                    return self._json(409, {"error": "AI 配置当前由环境变量 MEDIAFORGE_AI_* 提供；移除环境变量并重启后再在页面清除。"})
                clear_local_ai_settings()
                return self._json(200, {"settings": public_ai_settings(), "notice": "已清除本机保存的 AI 配置。"})
            except AIProviderError as exc:
                return self._json(500, {"error": str(exc)})
        if path.startswith("/api/calendar/"):
            try:
                entry_id = int(path[len("/api/calendar/"):])
                if not self.server.service.db.delete_calendar_entry(entry_id):
                    return self._json(404, {"error": "Calendar entry not found"})
                return self._json(200, {"deleted": True, "entry_id": entry_id})
            except ValueError:
                return self._json(400, {"error": "Calendar entry id must be an integer"})
        if path.startswith("/api/accounts/"):
            try:
                account_id = int(path[len("/api/accounts/"):])
                repository = AccountRepository(self.server.service.db)
                if not repository.revoke_local(account_id):
                    return self._json(404, {"error": "Connected account not found or already revoked"})
                return self._json(200, {
                    "revoked": True,
                    "account_id": account_id,
                    "notice": "本地令牌已清除；如平台提供撤销接口，仍需由对应平台连接器执行远端授权撤销。",
                })
            except ValueError:
                return self._json(400, {"error": "Account id must be an integer"})

    def do_PUT(self) -> None:
        path = urlparse(self.path).path
        if not self._guard_api_request():
            return
        try:
            if path.startswith("/api/calendar/"):
                entry_id = int(path[len("/api/calendar/"):])
                body = self._read_json()
                entry = self.server.service.db.update_calendar_entry(entry_id, body)
                if entry is None:
                    return self._json(404, {"error": "Calendar entry not found"})
                return self._json(200, {"entry": entry})
            if path == "/api/ai/settings":
                if AIConfig.from_env().configured:
                    return self._json(409, {"error": "AI 配置当前由环境变量 MEDIAFORGE_AI_* 提供；如需在页面修改，请先移除环境变量并重启服务。"})
                body = self._read_json()
                existing = read_local_ai_settings()
                base_url = str(body.get("base_url", existing.get("base_url", ""))).strip().rstrip("/")
                model = str(body.get("model", existing.get("model", ""))).strip()
                if not base_url or not model:
                    raise ValueError("请填写接口地址（Base URL）和模型名称")
                if len(model) > 160:
                    raise ValueError("模型名称过长（最多 160 个字符）")
                allow_local_http = body.get("allow_local_http", existing.get("allow_local_http", False))
                if not isinstance(allow_local_http, bool):
                    raise ValueError("allow_local_http must be a boolean")
                base_url = validate_ai_base_url(base_url, allow_local_http)
                api_key = str(existing.get("api_key", ""))
                if body.get("clear_api_key") is True:
                    api_key = ""
                elif isinstance(body.get("api_key"), str) and body["api_key"].strip():
                    api_key = body["api_key"].strip()
                if len(api_key) > 512:
                    raise ValueError("API Key 过长（最多 512 个字符）")
                try:
                    timeout = float(body.get("timeout", existing.get("timeout", 45.0)))
                except (TypeError, ValueError):
                    raise ValueError("超时时间必须是数字（5–120 秒）")
                if timeout < 5 or timeout > 120:
                    raise ValueError("超时时间需在 5 到 120 秒之间")
                write_local_ai_settings({
                    "base_url": base_url,
                    "model": model,
                    "api_key": api_key,
                    "timeout": timeout,
                    "allow_local_http": allow_local_http,
                })
                return self._json(200, {
                    "settings": public_ai_settings(),
                    "notice": "AI 配置已保存到本机（仅当前用户可读，文件权限 0600）；API Key 不会回显，也不会写入数据库或日志。",
                })
            if path == "/api/profile":
                body = self._read_json()
                profile = self.server.service.db.update_profile(body)
                return self._json(200, {"profile": profile})
            if path.startswith("/api/sources/"):
                source_id = int(path[len("/api/sources/"):])
                body = self._read_json()
                enabled = body.get("enabled")
                if not isinstance(enabled, bool):
                    raise ValueError("enabled must be a boolean")
                source = self.server.service.db.set_source_enabled(source_id, enabled)
                if source is None:
                    return self._json(404, {"error": "Source not found"})
                return self._json(200, {"source": source})
            if path.startswith("/api/topics/"):
                topic_id = int(path[len("/api/topics/"):])
                body = self._read_json()
                topic = self.server.service.db.update_topic_status(topic_id, str(body.get("status", "")))
                if topic is None:
                    return self._json(404, {"error": "Topic not found"})
                return self._json(200, {"topic": topic})
            if path.startswith("/api/drafts/"):
                draft_id = int(path[len("/api/drafts/"):])
                body = self._read_json(MAX_DRAFT_REQUEST_BYTES)
                draft = self.server.service.db.update_draft(
                    draft_id, str(body.get("title", "")), str(body.get("body_markdown", "")))
                if draft is None:
                    return self._json(404, {"error": "Draft not found"})
                return self._json(200, {"draft": draft, "notice": "旧版本已保存在修订历史中。"})
            return self._json(404, {"error": "API endpoint not found"})
        except ValueError as exc:
            return self._json(400, {"error": str(exc)})
        except Exception as exc:
            return self._json(500, {"error": str(exc)[:500]})

    def _read_binary_image(self, max_bytes: int = 20 * 1024 * 1024, allowed_types: set[str] | None = None) -> tuple[str, str, bytes]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as exc:
            raise ValueError("Invalid image upload length") from exc
        if length <= 0 or length > max_bytes:
            raise ValueError("Each image upload must be between 1 byte and 20 MiB")
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
        allowed = allowed_types or {"image/jpeg", "image/png", "image/webp"}
        if content_type not in allowed:
            raise ValueError("Unsupported image content type")
        filename = unquote(self.headers.get("X-File-Name", "image"))[:512]
        payload = self.rfile.read(length)
        if len(payload) != length:
            raise ValueError("Image upload body was incomplete")
        return filename, content_type, payload

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if not self._guard_api_request():
            return
        if path == "/api/auth/login":
            if not self.server.login_password or not self.server.auth_token:
                return self._json(503, {"error": "工作台登录尚未配置，请联系管理员"})
            if not self._same_origin_request():
                return self._json(403, {"error": "登录请求来源无效"})
            try:
                body = self._read_json()
            except ValueError as exc:
                return self._json(400, {"error": str(exc)})
            password = str(body.get("password", ""))
            if not hmac.compare_digest(password, self.server.login_password):
                return self._json(401, {"error": "密码不正确，请重试"})
            return self._json(200, {"ok": True}, {"Set-Cookie": self._session_cookie_header()})
        if path == "/api/auth/logout":
            return self._json(200, {"ok": True}, {"Set-Cookie": self._session_cookie_header(clear=True)})
        try:
            if path.startswith("/api/accounts/") and "/publications/" in path and path.endswith("/resolve"):
                body = self._read_json()
                parts = path.strip("/").split("/")
                if len(parts) != 6 or parts[0:2] != ["api", "accounts"] or parts[3] != "publications":
                    return self._json(404, {"error": "Publication resolution route not found"})
                if body.get("confirmed_not_published") is not True:
                    return self._json(400, {"error": "Explicit confirmation that the post is absent from Douyin is required"})
                account_id = int(parts[2])
                submission_id = int(parts[4])
                repository = AccountRepository(self.server.service.db)
                account = repository.get_account(account_id)
                if account is None or account.get("provider") not in {"douyin", "wechat_official_account"}:
                    return self._json(404, {"error": "Connected publishing account not found"})
                resolved = repository.resolve_submission_not_published(account_id, submission_id)
                if resolved is None:
                    return self._json(409, {"error": "Submission is not in an uncertain state or does not belong to this account"})
                return self._json(200, {
                    "submission": resolved,
                    "notice": "已记录你确认该投稿未出现在平台后台；现在可以重新发起投稿。",
                })
            if path == "/api/accounts/wechat/connect":
                if not os.environ.get(TokenVault.ENV_KEY):
                    return self._json(503, {"error": "Configure MEDIAFORGE_TOKEN_ENCRYPTION_KEY before connecting accounts"})
                body = self._read_json()
                repository = AccountRepository(self.server.service.db, TokenVault())
                account = WeChatConnector(repository).connect(
                    body.get("app_id", ""), body.get("app_secret", ""), body.get("display_name", ""),
                )
                return self._json(201, {
                    "account": account,
                    "notice": "微信公众号凭据已验证并加密保存。此连接使用 AppID/AppSecret，不是 OAuth；账号名称由你填写，发布权限仍以微信接口实际返回为准。",
                })
            if path.startswith("/api/accounts/") and path.endswith("/wechat/covers"):
                if not os.environ.get(TokenVault.ENV_KEY):
                    return self._json(503, {"error": "Account token encryption is not configured"})
                account_id = int(path[len("/api/accounts/"):-len("/wechat/covers")].strip("/"))
                repository = AccountRepository(self.server.service.db, TokenVault())
                account = repository.get_account(account_id)
                if account is None or account.get("provider") != "wechat_official_account":
                    return self._json(404, {"error": "WeChat Official Account not found"})
                filename, content_type, payload = self._read_binary_image(64 * 1024, {"image/jpeg"})
                cover = WeChatConnector(repository).upload_cover(account_id, filename, content_type, payload)
                return self._json(201, {"cover": cover, "notice": "公众号封面缩略图已上传。"})
            if path.startswith("/api/accounts/") and path.endswith("/wechat/images"):
                if not os.environ.get(TokenVault.ENV_KEY):
                    return self._json(503, {"error": "Account token encryption is not configured"})
                account_id = int(path[len("/api/accounts/"):-len("/wechat/images")].strip("/"))
                repository = AccountRepository(self.server.service.db, TokenVault())
                account = repository.get_account(account_id)
                if account is None or account.get("provider") != "wechat_official_account":
                    return self._json(404, {"error": "WeChat Official Account not found"})
                filename, content_type, payload = self._read_binary_image(1024 * 1024 - 1, {"image/jpeg", "image/png"})
                uploaded = WeChatConnector(repository).upload_inline_image(account_id, filename, content_type, payload)
                return self._json(201, {"image": uploaded, "notice": "正文图片已上传，可将返回 URL 插入文章 HTML。"})
            if path.startswith("/api/accounts/") and path.endswith("/wechat/drafts"):
                if not os.environ.get(TokenVault.ENV_KEY):
                    return self._json(503, {"error": "Account token encryption is not configured"})
                account_id = int(path[len("/api/accounts/"):-len("/wechat/drafts")].strip("/"))
                repository = AccountRepository(self.server.service.db, TokenVault())
                account = repository.get_account(account_id)
                if account is None or account.get("provider") != "wechat_official_account":
                    return self._json(404, {"error": "WeChat Official Account not found"})
                body = self._read_json(MAX_DRAFT_REQUEST_BYTES)
                draft = WeChatConnector(repository).create_draft(account_id, body)
                return self._json(201, {
                    "draft": draft,
                    "notice": "文章已保存到微信公众号草稿箱，尚未提交发布。",
                })
            if path.startswith("/api/accounts/") and path.endswith("/wechat/publish"):
                if not os.environ.get(TokenVault.ENV_KEY):
                    return self._json(503, {"error": "Account token encryption is not configured"})
                body = self._read_json()
                if body.get("confirm_publish") is not True:
                    return self._json(400, {"error": "Explicit publish confirmation is required"})
                account_id = int(path[len("/api/accounts/"):-len("/wechat/publish")].strip("/"))
                repository = AccountRepository(self.server.service.db, TokenVault())
                account = repository.get_account(account_id)
                if account is None or account.get("provider") != "wechat_official_account":
                    return self._json(404, {"error": "WeChat Official Account not found"})
                media_id = body.get("media_id")
                if not isinstance(media_id, str) or not media_id:
                    return self._json(400, {"error": "A saved WeChat draft media_id is required"})
                if media_id not in {item["media_id"] for item in repository.list_wechat_drafts(account_id)}:
                    return self._json(400, {"error": "The selected draft was not created by this connected MediaForge account"})
                digest = hashlib.sha256(json.dumps(
                    {"media_id": media_id}, sort_keys=True,
                ).encode("utf-8")).hexdigest()
                try:
                    submission, created = repository.begin_submission(
                        account_id, "wechat_official_account", body.get("idempotency_key", ""), digest,
                    )
                except ValueError as exc:
                    return self._json(400, {"error": str(exc)})
                if not created:
                    if submission["status"] == "submitted_for_review":
                        return self._json(200, {
                            "submission": submission,
                            "notice": "该幂等请求此前已提交，未重复调用微信发布接口。",
                        })
                    return self._json(409, {
                        "submission": submission, "status": submission["status"],
                        "error": "该发布请求的结果尚未确定；请先查询微信发布记录，不要重复提交。",
                    })
                try:
                    result = WeChatConnector(repository).submit_publish(account_id, media_id)
                except WeChatError as exc:
                    status = "unknown" if exc.outcome_unknown else "failed"
                    repository.update_submission(submission["id"], status, error_code=exc.error_code)
                    return self._json(502, {
                        "submission_id": submission["id"], "status": status, "error": str(exc),
                    })
                except Exception:
                    repository.update_submission(submission["id"], "unknown")
                    return self._json(502, {
                        "submission_id": submission["id"], "status": "unknown",
                        "error": "微信发布请求结果未知；请先查询微信后台，不要重复提交。",
                    })
                saved = repository.update_submission(
                    submission["id"], "submitted_for_review",
                    provider_item_id=media_id, provider_video_id=result["publish_id"],
                )
                return self._json(202, {
                    "submission": saved,
                    "notice": "微信已接收发布任务；必须继续查询 publish_status，只有状态为 0 才能视为发布成功。",
                })
            if path.startswith("/api/accounts/") and path.endswith("/wechat/publish-status"):
                if not os.environ.get(TokenVault.ENV_KEY):
                    return self._json(503, {"error": "Account token encryption is not configured"})
                body = self._read_json()
                account_id = int(path[len("/api/accounts/"):-len("/wechat/publish-status")].strip("/"))
                repository = AccountRepository(self.server.service.db, TokenVault())
                account = repository.get_account(account_id)
                if account is None or account.get("provider") != "wechat_official_account":
                    return self._json(404, {"error": "WeChat Official Account not found"})
                status = WeChatConnector(repository).get_publish_status(account_id, body.get("publish_id", ""))
                return self._json(200, {"publish": status})
            if path.startswith("/api/accounts/") and path.endswith("/douyin/images"):
                if not os.environ.get(TokenVault.ENV_KEY):
                    return self._json(503, {"error": "Account token encryption is not configured"})
                account_id = int(path[len("/api/accounts/"):-len("/douyin/images")].strip("/"))
                config = DouyinConfig.from_env()
                repository = AccountRepository(self.server.service.db, TokenVault())
                account = repository.get_account(account_id)
                if account is None or account.get("provider") != "douyin":
                    return self._json(404, {"error": "Douyin account not found"})
                if "video.create" not in account.get("scopes", []):
                    return self._json(403, {"error": "This account has not granted the video.create scope"})
                filename, content_type, image_bytes = self._read_binary_image()
                uploaded = DouyinConnector(config, repository).upload_image(
                    account_id, filename, content_type, image_bytes,
                )
                stored = repository.save_uploaded_media(
                    account_id, uploaded["image_id"], uploaded["filename"],
                    uploaded["content_type"], uploaded["sha256"],
                )
                return self._json(201, {
                    "media": stored,
                    "width": uploaded["width"],
                    "height": uploaded["height"],
                    "notice": "图片已上传至抖音素材服务，尚未发布。",
                })
            if path.startswith("/api/accounts/") and path.endswith("/douyin/publish-image-text"):
                body = self._read_json()
                account_id = int(path[len("/api/accounts/"):-len("/douyin/publish-image-text")].strip("/"))
                if body.get("confirm_publish") is not True:
                    return self._json(400, {"error": "Explicit publish confirmation is required"})
                if not os.environ.get(TokenVault.ENV_KEY):
                    return self._json(503, {"error": "Account token encryption is not configured"})
                config = DouyinConfig.from_env()
                repository = AccountRepository(self.server.service.db, TokenVault())
                account = repository.get_account(account_id)
                if account is None or account.get("provider") != "douyin":
                    return self._json(404, {"error": "Douyin account not found"})
                if "video.create" not in account.get("scopes", []):
                    return self._json(403, {"error": "This account has not granted the video.create scope"})
                text_value = body.get("text")
                image_ids = body.get("image_ids")
                if not isinstance(text_value, str) or not text_value.strip() or len(text_value) > 1000:
                    return self._json(400, {"error": "图文正文必须为 1–1000 个字符。"})
                if (not isinstance(image_ids, list) or not 1 <= len(image_ids) <= 30
                        or any(not isinstance(item, str) or not item or len(item) > 1024 for item in image_ids)
                        or len(set(image_ids)) != len(image_ids)):
                    return self._json(400, {"error": "请选择 1–30 张已上传且不重复的图片。"})
                if not repository.owns_uploaded_media(account_id, image_ids):
                    return self._json(400, {"error": "Every image must first be uploaded for this Douyin account"})
                content_digest = hashlib.sha256(json.dumps({
                    "text": text_value, "image_ids": image_ids,
                }, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
                try:
                    submission, created = repository.begin_submission(
                        account_id, "douyin", body.get("idempotency_key", ""), content_digest,
                    )
                except ValueError as exc:
                    return self._json(400, {"error": str(exc)})
                if not created:
                    if submission["status"] == "submitted_for_review":
                        return self._json(200, {
                            "submission": submission,
                            "notice": "该幂等请求此前已提交，未重复调用抖音发布接口。",
                        })
                    return self._json(409, {
                        "submission": submission,
                        "error": "该幂等请求已处理或状态未确定；请先核对提交状态，不要重复创建新请求。",
                    })
                try:
                    result = DouyinConnector(config, repository).publish_image_text(
                        account_id, text_value, image_ids,
                    )
                except DouyinError as exc:
                    status = "unknown" if exc.outcome_unknown else "failed"
                    repository.update_submission(
                        submission["id"], status, error_code=exc.error_code,
                    )
                    return self._json(502, {
                        "submission_id": submission["id"],
                        "status": status,
                        "error": str(exc),
                    })
                except Exception:
                    repository.update_submission(submission["id"], "unknown")
                    return self._json(502, {
                        "submission_id": submission["id"],
                        "status": "unknown",
                        "error": "Publish request outcome is unknown; inspect provider status before retrying.",
                    })
                item_id = result.get("item_id")
                video_id = result.get("video_id")
                saved = repository.update_submission(
                    submission["id"], "submitted_for_review",
                    provider_item_id=item_id if isinstance(item_id, str) else None,
                    provider_video_id=video_id if isinstance(video_id, str) else None,
                )
                return self._json(202, {
                    "submission": saved,
                    "notice": "抖音已接受图文投稿请求，正在审核；审核期间通常仅自己可见，这不代表内容已公开发布。",
                })
            if path.startswith("/api/accounts/") and path.endswith("/refresh"):
                if not os.environ.get(TokenVault.ENV_KEY):
                    return self._json(503, {"error": "Configure MEDIAFORGE_TOKEN_ENCRYPTION_KEY before refreshing account tokens"})
                account_id = int(path[len("/api/accounts/"):-len("/refresh")].strip("/"))
                repository = AccountRepository(self.server.service.db, TokenVault())
                account_record = repository.get_account(account_id)
                if account_record is None:
                    return self._json(404, {"error": "Connected account not found"})
                if account_record["provider"] == "douyin":
                    account = DouyinConnector(DouyinConfig.from_env(), repository).refresh_account(account_id)
                    notice = "抖音访问令牌已刷新；账号信息仍不包含任何令牌值。"
                elif account_record["provider"] == "wechat_official_account":
                    account = WeChatConnector(repository).refresh_access_token(account_id)
                    notice = "微信公众号 access_token 已刷新；AppSecret 和令牌不会返回给浏览器。"
                else:
                    return self._json(400, {"error": "This provider does not expose a manual token refresh operation"})
                return self._json(200, {"account": account, "notice": notice})
            if path == "/api/accounts/douyin/oauth/start":
                if not os.environ.get(TokenVault.ENV_KEY):
                    return self._json(503, {"error": "Configure MEDIAFORGE_TOKEN_ENCRYPTION_KEY before connecting accounts"})
                config = DouyinConfig.from_env()
                vault = TokenVault()
                repository = AccountRepository(self.server.service.db, vault)
                transaction = create_oauth_transaction(
                    redirect_uri=config.redirect_uri,
                    allowed_redirect_uris=[config.redirect_uri],
                    ttl_seconds=600,
                )
                repository.save_oauth_transaction("douyin", transaction)
                return self._json(200, {
                    "authorization_url": config.authorization_url(transaction["state"]),
                    "expires_at": transaction["expires_at"],
                    "scopes": list(config.scopes),
                    "notice": "请在抖音授权页核对账号和权限；MediaForge 不会接收或保存你的抖音密码。",
                })
            if path == "/api/ai/settings/test":
                body = self._read_json() if int(self.headers.get("Content-Length", "0") or "0") else {}
                env_config = AIConfig.from_env()
                existing = read_local_ai_settings()
                if env_config.configured:
                    config = env_config
                elif body.get("base_url") or body.get("model"):
                    base_url = str(body.get("base_url") or existing.get("base_url", "")).strip().rstrip("/")
                    model = str(body.get("model") or existing.get("model", "")).strip()
                    if not base_url or not model:
                        raise ValueError("请先填写接口地址（Base URL）和模型名称，再测试连接")
                    allow_local_http = bool(body.get("allow_local_http", existing.get("allow_local_http", False)))
                    base_url = validate_ai_base_url(base_url, allow_local_http)
                    api_key = existing.get("api_key", "")
                    if isinstance(body.get("api_key"), str) and body["api_key"].strip():
                        api_key = body["api_key"].strip()
                    config = AIConfig(base_url=base_url, model=model, api_key=api_key,
                                      timeout=30.0, allow_local_http=allow_local_http, source="unsaved")
                else:
                    config = resolve_ai_config()
                if not config.configured:
                    raise ValueError("尚未配置 AI 模型：请填写接口地址和模型名称，或先保存配置")
                try:
                    result = test_ai_connection(config)
                except AIProviderError as exc:
                    message = str(exc)
                    if "HTTP 401" in message or "HTTP 403" in message:
                        message += "（请检查 API Key 是否正确、是否有该模型权限）"
                    elif "HTTP 404" in message:
                        message += "（请检查 Base URL 是否以 /v1 结尾、模型名称是否存在）"
                    return self._json(400, {"error": f"AI 连接失败：{message}"})
                return self._json(200, result)
            if path == "/api/content/diagnose":
                body = self._read_json(MAX_DRAFT_REQUEST_BYTES)
                result = diagnose_content(body)
                result["source_urls"] = validate_source_urls(body.get("source_urls"))
                return self._json(200, result)
            validate_match = re.fullmatch(r"/api/platforms/([^/]+)/validate", path)
            if validate_match:
                body = self._read_json(MAX_DRAFT_REQUEST_BYTES)
                try:
                    result = validate_against_rules(validate_match.group(1), body)
                except ValueError as exc:
                    return self._json(400, {"error": str(exc)})
                return self._json(200, result)
            if path == "/api/profile/analyze":
                client = OpenAICompatibleClient(resolve_ai_config())
                articles = self.server.service.db.get_creator_article_texts(10)
                if not articles:
                    return self._json(400, {"error": "Import creator-owned articles before profile analysis"})
                style_signature = ArticleLibrary(self.server.service.db).analyze(limit=10).get("style_signature", {})
                suggestion = analyze_creator_profile(client, articles, style_signature)
                return self._json(200, {
                    "suggestion": suggestion,
                    "notice": "这是基于已导入文章的 AI 建议，不会自动覆盖账号画像；请核对后手动应用并保存。",
                })
            if path == "/api/calendar":
                body = self._read_json()
                entry = self.server.service.db.create_calendar_entry(body)
                return self._json(201, {"entry": entry})
            if path == "/api/analytics/import":
                body = self._read_json(MAX_IMPORT_REQUEST_BYTES)
                records = normalize_analytics_records(body.get("records"))
                result = self.server.service.db.import_creator_analytics(records)
                return self._json(201, {
                    "import": result,
                    "notice": "数据已按统一指标结构保存。数据来源为用户导入，不代表平台 API 实时同步；请核对平台、账号、日期和指标口径。",
                })
            if path == "/api/articles/import":
                body = self._read_json(MAX_IMPORT_REQUEST_BYTES)
                result = ArticleLibrary(self.server.service.db).import_articles(body.get("articles"))
                return self._json(201, result)
            if path == "/api/quick-create":
                body = self._read_json(MAX_DRAFT_REQUEST_BYTES)
                db = self.server.service.db
                profile = db.get_profile()
                mode = str(body.get("mode") or "local").strip().lower()
                if mode in {"offline", "rule"}:
                    mode = "local"
                if mode not in {"local", "ai", "llm"}:
                    raise ValueError("mode must be local or ai")
                topic = None
                if body.get("topic_id") not in (None, ""):
                    try:
                        topic_id = int(body["topic_id"])
                    except (TypeError, ValueError) as exc:
                        raise ValueError("topic_id 必须是数字") from exc
                    topic = db.get_topic_detail(topic_id)
                    if topic is None:
                        raise ValueError("你选择的选题不存在，可能已被删除。")
                idea = str(body.get("idea") or "").strip()
                notes = str(body.get("notes") or "").strip()
                if topic is not None:
                    idea = idea or str(topic.get("title") or "").strip()
                    if not notes:
                        notes = "\n".join(
                            str(item.get("summary") or "").strip()
                            for item in (topic.get("evidence") or [])
                            if str(item.get("summary") or "").strip()
                        )[:1500]
                if not idea:
                    raise ValueError("请先写一句你的内容想法，或从选题库里选一个已有选题。")
                platform_id = get_platform_profile(str(body.get("platform") or "xiaohongshu"))["id"]
                goal = normalize_goal(body.get("goal"))
                tone = str(body.get("tone") or "").strip()[:100]
                kit = build_local_content_kit(idea, notes, platform_id, goal, tone, profile)
                kit["tone"] = kit["tone"] or "清楚、真诚"
                client = None
                if mode in {"ai", "llm"}:
                    # Resolve config before creating any topic/draft rows so an
                    # unconfigured AI request has no side effects.
                    client = OpenAICompatibleClient(resolve_ai_config())
                if topic is None:
                    topic = db.create_manual_topic(
                        kit["draft_title"], notes,
                        f"{kit['goal_label']} · {kit['platform_label']} · 来自快速创作",
                    )
                if mode in {"ai", "llm"}:
                    brief = attach_creator_context(db, ResearchBriefBuilder(db).build(topic["id"]))
                    brief["quick_create"] = {
                        "idea": kit["idea"], "notes": kit["material"], "goal": kit["goal_label"],
                        "tone": kit["tone"], "platform": kit["platform_label"],
                    }
                    instruction = (
                        f"请用中文写一篇面向普通读者的{kit['goal_label']}，目标平台是{kit['platform_label']}，"
                        f"语气：{kit['tone']}。\n内容想法：{kit['idea']}\n"
                        "用户提供的素材笔记（只能据此扩写；没有写的数字、个人经历、案例不要编造）：\n"
                        + ("\n".join(f"- {item}" for item in kit["material"]) if kit["material"] else "（用户暂未填写素材，请给出诚实、可执行的实用框架，并明确哪些地方需要读者替换成自己的例子）")
                        + "\n请直接输出 Markdown，第一行用「# 标题」作为文章标题，正文使用清晰的二级小标题。"
                    )
                    draft_text = generate_article_draft(client, brief, instruction)
                    parsed_text = draft_text.strip()
                    title = kit["draft_title"]
                    first_line = next((line.strip() for line in parsed_text.splitlines() if line.strip()), "")
                    if first_line.startswith("# ") and not first_line.startswith("## "):
                        title = first_line[2:].strip().strip("#").strip() or title
                    else:
                        parsed_text = f"# {title}\n\n{parsed_text}"
                    kit = enrich_kit_with_ai_draft(kit, title, parsed_text)
                    draft = db.save_draft(topic["id"], kit["draft_title"], kit["draft_markdown"], client.config.model)
                    variant_text = generate_platform_variant(client, draft, brief, get_platform_profile(platform_id))
                    variant = db.save_draft_variant(draft["id"], platform_id, variant_text, client.config.model)
                    notice = "AI 已生成完整内容包和平台版本并保存为草稿。请逐条核对事实、数字与来源；AI 可能出错，发布前必须人工确认。"
                else:
                    draft = db.save_draft(topic["id"], kit["draft_title"], kit["draft_markdown"], "local-content-kit-v1")
                    variant_text = build_local_platform_variant(draft, platform_id, profile)
                    variant = db.save_draft_variant(draft["id"], platform_id, variant_text, "local-adapter-v1")
                    notice = "已用本地内容包生成完整初稿和平台版本并保存为草稿（未调用 AI、未上传任何素材）；请核对后修改。"
                return self._json(201, {
                    "kit": kit, "draft": draft, "variant": variant, "topic": topic,
                    "notice": notice,
                })
            match_bulk = re.fullmatch(r"/api/drafts/(\d+)/variants/bulk", path)
            if match_bulk:
                draft_id = int(match_bulk.group(1))
                draft = self.server.service.db.get_draft(draft_id)
                if draft is None:
                    return self._json(404, {"error": "Draft not found"})
                body = self._read_json() if int(self.headers.get("Content-Length", "0") or "0") else {}
                if str(body.get("mode") or "local").strip().lower() not in {"local", "offline", "rule", ""}:
                    raise ValueError("批量平台版本目前仅支持本地适配（免 AI）")
                profile = self.server.service.db.get_profile()
                created = []
                for platform in list_platform_profiles():
                    text = build_local_platform_variant(draft, platform["id"], profile)
                    created.append(self.server.service.db.save_draft_variant(
                        draft_id, platform["id"], text, "local-adapter-v1"))
                return self._json(201, {
                    "variants": created,
                    "notice": "已生成全部 7 个平台的本地适配版本（免 AI），每个版本都会保留在草稿版本记录中。",
                })
            if path.startswith("/api/drafts/") and path.endswith("/variants"):
                draft_id = int(path[len("/api/drafts/"):-len("/variants")])
                draft = self.server.service.db.get_draft(draft_id)
                if draft is None:
                    return self._json(404, {"error": "Draft not found"})
                body = self._read_json()
                platform = get_platform_profile(str(body.get("platform", "")))
                mode = str(body.get("mode", "ai")).strip().lower()
                if mode in {"local", "offline", "rule"}:
                    variant_text = build_local_platform_variant(
                        draft, platform["id"], self.server.service.db.get_profile(),
                    )
                    variant = self.server.service.db.save_draft_variant(
                        draft_id, platform["id"], variant_text, "local-adapter-v1")
                    return self._json(201, {
                        "variant": variant,
                        "notice": "已按平台结构做本地规则适配（未调用 AI、未改写事实）；请核对内容后复制到平台或再生成 AI 版本。",
                    })
                if mode not in {"ai", "llm", ""}:
                    raise ValueError("mode must be ai or local")
                client = OpenAICompatibleClient(resolve_ai_config())
                brief = ResearchBriefBuilder(self.server.service.db).build(draft["topic_id"])
                brief = attach_creator_context(self.server.service.db, brief)
                if draft.get("research_analysis_id"):
                    saved_analysis = self.server.service.db.get_research_analysis(draft["research_analysis_id"])
                    if saved_analysis is not None and saved_analysis.get("topic_id") == draft["topic_id"]:
                        brief["ai_evidence_analysis"] = {
                            "record_id": saved_analysis["id"],
                            "model": saved_analysis["model"],
                            "created_at": saved_analysis["created_at"],
                            "analysis": saved_analysis["analysis"],
                        }
                variant_text = generate_platform_variant(client, draft, brief, platform)
                variant = self.server.service.db.save_draft_variant(
                    draft_id, platform["id"], variant_text, client.config.model)
                return self._json(201, {"variant": variant, "notice": "仅生成排版/改写版本，尚未发布。"})
            if path.startswith("/api/topics/") and path.endswith("/brief/analyze"):
                parts = path.strip("/").split("/")
                if len(parts) != 5 or parts[0:2] != ["api", "topics"] or parts[3:] != ["brief", "analyze"]:
                    return self._json(404, {"error": "Research analysis route not found"})
                topic_id = int(parts[2])
                brief = ResearchBriefBuilder(self.server.service.db).build(topic_id)
                client = OpenAICompatibleClient(resolve_ai_config())
                analysis = analyze_research_brief(client, brief)
                record = self.server.service.db.save_research_analysis(
                    topic_id, client.config.model, analysis,
                )
                return self._json(200, {
                    "analysis": analysis,
                    "record": record,
                    "notice": "分析仅在你主动请求时调用已配置模型；结果已保存在本地分析历史中。引文经过本地逐字匹配，但不代表原文完整或事实已核验。",
                })
            match_outline = re.fullmatch(r"/api/topics/(\d+)/outline", path)
            if match_outline:
                topic_id = int(match_outline.group(1))
                detail = self.server.service.db.get_topic_detail(topic_id)
                if detail is None:
                    return self._json(404, {"error": "Topic not found"})
                brief = attach_creator_context(
                    self.server.service.db, ResearchBriefBuilder(self.server.service.db).build(topic_id))
                body = self._read_json() if int(self.headers.get("Content-Length", "0") or "0") else {}
                outline = build_local_outline(detail, brief, self.server.service.db.get_profile())
                if isinstance(body.get("instruction"), str) and body["instruction"].strip():
                    outline["body_markdown"] += (
                        "\n\n## 补充写作要求（来自你）\n"
                        + body["instruction"].strip()[:1000] + "\n"
                    )
                draft = self.server.service.db.save_draft(
                    topic_id, outline["title"], outline["body_markdown"], outline["model"])
                if detail.get("status") == "suggested":
                    self.server.service.db.update_topic_status(topic_id, "in_progress")
                return self._json(201, {
                    "draft": draft,
                    "outline": {k: outline[k] for k in ("model", "source_count", "evidence_count")},
                    "notice": "已生成免 AI 的本地写作提纲并保存为草稿。提纲只整理已采集来源，所有事实与数字仍需打开原文核实。",
                })
            match = re.fullmatch(r"/api/items/(\d+)/topic", path)
            if match:
                item = self.server.service.db.get_item(int(match.group(1)))
                if item is None:
                    return self._json(404, {"error": "Item not found"})
                topic = TopicEngine(self.server.service.db).candidate_from_item(item)
                return self._json(201, {
                    "topic": topic,
                    "notice": "已从该热点生成选题候选；选题分数为规则打分，不是流量预测，单一来源仍需交叉核实。",
                })
            match = re.fullmatch(r"/api/drafts/(\d+)/compose", path)
            if match:
                draft = self.server.service.db.get_draft(int(match.group(1)))
                if draft is None:
                    return self._json(404, {"error": "Draft not found"})
                body = self._read_json()
                action = str(body.get("action", "")).strip().lower()
                client = OpenAICompatibleClient(resolve_ai_config())
                if action == "titles":
                    titles = suggest_draft_titles(client, draft, int(body.get("count", 5) or 5))
                    return self._json(200, {
                        "action": "titles", "titles": titles,
                        "notice": "标题由 AI 生成，请核对是否夸大或偏离正文；不会自动覆盖当前标题。",
                    })
                if action not in {"polish", "shorten", "expand", "outline", "hook"}:
                    return self._json(400, {"error": "action 支持 titles / polish / shorten / expand / outline / hook"})
                result = compose_draft_text(client, draft, action)
                return self._json(200, {
                    "action": action, "result": result,
                    "notice": "AI 改写结果不会自动保存；请在编辑器中确认后再应用并保存修订。",
                })
            if path == "/api/drafts/generate":
                body = self._read_json()
                topic_id = int(body.get("topic_id", 0))
                client = OpenAICompatibleClient(resolve_ai_config())
                brief = ResearchBriefBuilder(self.server.service.db).build(topic_id)
                brief = attach_creator_context(self.server.service.db, brief)
                used_research_analysis = False
                research_analysis_id = None
                if body.get("use_latest_research_analysis") is True:
                    history = self.server.service.db.list_research_analyses(topic_id, limit=1)
                    if not history:
                        return self._json(400, {
                            "error": "Run and save AI evidence analysis for this topic before generating an evidence-assisted draft",
                        })
                    saved_analysis = self.server.service.db.get_research_analysis(history[0]["id"])
                    if saved_analysis is None or saved_analysis.get("topic_id") != topic_id:
                        return self._json(409, {"error": "Saved research analysis is unavailable for this topic"})
                    brief["ai_evidence_analysis"] = {
                        "record_id": saved_analysis["id"],
                        "model": saved_analysis["model"],
                        "created_at": saved_analysis["created_at"],
                        "analysis": saved_analysis["analysis"],
                    }
                    research_analysis_id = saved_analysis["id"]
                    used_research_analysis = True
                draft_text = generate_article_draft(client, brief, str(body.get("instruction", "")))
                first_line = next((line.strip() for line in draft_text.splitlines() if line.strip()), "未命名草稿")
                title = first_line.lstrip("# ").strip()[:300]
                draft = self.server.service.db.save_draft(
                    topic_id, title, draft_text, client.config.model,
                    research_analysis_id=research_analysis_id,
                )
                notice = "AI 草稿必须逐条核实来源和事实；尚未发布。"
                if used_research_analysis:
                    notice += " 本草稿使用了已保存的 AI 证据分析；模型的摘录判断不是事实核验，冲突与待核实项必须人工复核。"
                return self._json(201, {
                    "draft": draft,
                    "used_research_analysis": used_research_analysis,
                    "notice": notice,
                })
            if path == "/api/sources/import-opml":
                body = self._read_json(MAX_OPML_REQUEST_BYTES)
                entries = parse_opml(str(body.get("opml", "")))
                added, skipped, errors = 0, 0, []
                for entry in entries:
                    try:
                        self.server.service.add_source(entry["name"], entry["url"])
                        added += 1
                    except ValueError as exc:
                        if "already exists" in str(exc):
                            skipped += 1
                        else:
                            errors.append(str(exc)[:200])
                return self._json(201, {"discovered": len(entries), "added": added,
                                        "duplicates": skipped, "errors": errors[:20]})
            if path == "/api/sources/import":
                body = self._read_json(MAX_IMPORT_REQUEST_BYTES)
                result = import_items(self.server.service.db, body)
                return self._json(201, result)
            if path == "/api/sources":
                body = self._read_json()
                source = self.server.service.add_source(
                    str(body.get("name", "")), str(body.get("url", "")),
                    source_type=str(body.get("source_type", "rss") or "rss"),
                    base_url=body.get("base_url"),
                )
                return self._json(201, {"source": source})
            if path == "/api/sources/sync":
                return self._json(200, {"results": self.server.service.sync_all()})
            if path == "/api/topics/generate":
                body = self._read_json() if int(self.headers.get("Content-Length", "0") or "0") else {}
                return self._json(200, TopicEngine(self.server.service.db).generate(
                    int(body.get("limit", 50))))
            prefix, suffix = "/api/sources/", "/sync"
            if path.startswith(prefix) and path.endswith(suffix):
                source_id = int(path[len(prefix):-len(suffix)])
                return self._json(200, self.server.service.sync_source(source_id))
            return self._json(404, {"error": "API endpoint not found"})
        except AIProviderError as exc:
            status = 503 if "not configured" in str(exc).lower() else 502
            return self._json(status, {"error": str(exc)})
        except ValueError as exc:
            return self._json(400, {"error": str(exc)})
        except ManualImportError as exc:
            return self._json(400, {"error": str(exc)})
        except KeyError as exc:
            return self._json(404, {"error": str(exc)})
        except Exception as exc:
            return self._json(502, {"error": str(exc)[:500]})

    def log_message(self, fmt: str, *args: object) -> None:
        if urlparse(self.path).path == "/oauth/douyin/callback":
            print("[mediaforge] Douyin OAuth callback received")
            return
        print("[mediaforge] " + fmt % args)


def main() -> None:
    ensure_safe_bind(HOST, AUTH_TOKEN, ALLOW_LOCAL_CONTAINER_BIND)
    ensure_persistent_token_key()
    service = IngestionService(Database(DB_PATH))
    server = MediaForgeHTTPServer((HOST, PORT), Handler, service)
    print(f"DSH MediaForge MVP: http://{HOST}:{PORT}")
    print(f"SQLite database: {DB_PATH}")
    print("Implemented: RSS/Atom ingestion, canonical URL deduplication and SQLite storage.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\\nShutting down MediaForge...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
