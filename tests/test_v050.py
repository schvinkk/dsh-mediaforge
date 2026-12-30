"""Contract tests for the 0.5.0 '创作者编辑部' release.

Covers what a non-technical creator relies on every day without an AI key:
- the expanded 51-source / 9-category starter catalog;
- richer creator profile (track, primary platform, platforms, goals) with migration;
- local-only AI settings saved beside the database (never returned to the browser,
  environment variables always win, connection testing with a real request);
- offline drafting helpers: local outline from a topic and rule-based platform variants;
- the publishing checklist JSON contract used by the publishing assistant.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
import threading
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mediaforge.__main__ import Handler
from mediaforge.ai import (
    AIConfig,
    AI_PROVIDER_PRESETS,
    read_local_ai_settings,
    resolve_ai_config,
    write_local_ai_settings,
)
from mediaforge.catalog import list_source_templates
from mediaforge.ingestion import IngestionService
from mediaforge.storage import Database

ROOT = Path(__file__).resolve().parent.parent
AI_ENV_KEYS = (
    "MEDIAFORGE_AI_API_KEY", "MEDIAFORGE_AI_BASE_URL", "MEDIAFORGE_AI_MODEL",
    "MEDIAFORGE_AI_TIMEOUT", "MEDIAFORGE_AI_ALLOW_LOCAL_HTTP",
)


class FakeAIHandler(BaseHTTPRequestHandler):
    response_body = {"choices": [{"message": {"content": "OK"}}]}
    response_status = 200
    last_authorization = ""
    last_path = ""
    last_payload = None
    calls = 0

    def do_POST(self):
        cls = type(self)
        cls.calls += 1
        cls.last_authorization = self.headers.get("Authorization", "")
        cls.last_path = self.path
        length = int(self.headers.get("Content-Length", "0"))
        if length:
            raw = self.rfile.read(length)
            try:
                cls.last_payload = json.loads(raw.decode("utf-8"))
            except ValueError:
                cls.last_payload = None
        body = json.dumps(cls.response_body).encode()
        self.send_response(cls.response_status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@contextmanager
def isolated_ai_env(data_dir: Path, extra: dict | None = None):
    keys = AI_ENV_KEYS + ("MEDIAFORGE_DATA_DIR",)
    saved = {key: os.environ.get(key) for key in keys}
    for key in AI_ENV_KEYS:
        os.environ.pop(key, None)
    os.environ["MEDIAFORGE_DATA_DIR"] = str(data_dir)
    if extra:
        os.environ.update(extra)
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


class MediaForgeV050Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.server.service = IngestionService(Database(":memory:"))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

        cls.ai_server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAIHandler)
        cls.ai_thread = threading.Thread(target=cls.ai_server.serve_forever, daemon=True)
        cls.ai_thread.start()
        cls.ai_port = cls.ai_server.server_port
        cls.ai_url = f"http://127.0.0.1:{cls.ai_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.ai_server.shutdown()
        cls.ai_server.server_close()
        cls.ai_thread.join(timeout=2)

    def setUp(self):
        self.db = Database(":memory:")
        self.server.service = IngestionService(self.db)
        self.tmp = tempfile.TemporaryDirectory(prefix="mf050-")
        self.data_dir = Path(self.tmp.name)
        self.env_ctx = isolated_ai_env(self.data_dir)
        self.env_ctx.__enter__()
        FakeAIHandler.response_body = {"choices": [{"message": {"content": "OK"}}]}
        FakeAIHandler.response_status = 200
        FakeAIHandler.last_authorization = ""
        FakeAIHandler.last_path = ""
        FakeAIHandler.last_payload = None
        FakeAIHandler.calls = 0

    def tearDown(self):
        self.env_ctx.__exit__(None, None, None)
        self.tmp.cleanup()

    # ---- helpers -----------------------------------------------------------
    def request(self, method: str, path: str, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(self.base + path, data=data, method=method,
                      headers={"Content-Type": "application/json"} if data is not None else {})
        try:
            with urlopen(req, timeout=8) as response:
                raw = response.read().decode("utf-8")
                return response.status, json.loads(raw) if raw else {}
        except HTTPError as error:
            raw = error.read().decode("utf-8") or "{}"
            try:
                body = json.loads(raw)
            except ValueError:
                body = {"raw": raw}
            return error.code, body

    def get_json(self, path):
        return self.request("GET", path)

    def post_json(self, path, payload=None):
        return self.request("POST", path, payload if payload is not None else {})

    def put_json(self, path, payload):
        return self.request("PUT", path, payload)

    def delete_json(self, path):
        return self.request("DELETE", path)

    def add_source(self, name="测试源", url="https://example.com/feed"):
        return self.db.add_source(name, url)

    def add_item(self, source_id, title, url, summary="这是采集到的摘要线索，包含需要核实的数字和结论。",
                 published_at="2026-12-29T08:00:00Z"):
        inserted = self.db.save_items(source_id, [{
            "title": title, "url": url, "canonical_url": url, "summary": summary,
            "author": "测试作者", "published_at": published_at,
            "fetched_at": "2026-12-30T09:00:00Z",
            "content_hash": hashlib.sha256(url.encode()).hexdigest(),
        }])
        self.assertEqual(inserted, 1)
        return next(item for item in self.db.list_items(limit=200, source_id=source_id) if item["url"] == url)

    def seed_topic_and_draft(self):
        source = self.add_source("测试源", "https://example.com/feed")
        item = self.add_item(source["id"], "AI Agent 如何进入普通人的办公桌", "https://example.com/agent-office")
        self.db.update_profile({
            "niche": "AI 工具与效率", "audience": "想用 AI 提效的职场人", "tone": "直接、实用",
            "keywords": ["AI", "Agent", "效率"], "excluded_keywords": ["八卦"],
            "track_key": "ai_tools", "primary_platform": "xiaohongshu",
            "platforms": ["xiaohongshu", "wechat", "zhihu"], "goals": ["grow", "authority"],
        })
        self.db.save_topic_candidates([{
            "content_item_id": item["id"], "evidence_item_ids": [item["id"]],
            "title": "AI Agent 进入办公场景：普通人先学会哪 3 件事？",
            "suggested_angle": "从真实工作流切入，给出今天就能照做的三个步骤。",
            "score": 86,
            "score_breakdown": {"relevance": 40, "freshness": 20, "source_evidence": 10,
                                "source_count": 1, "evidence_count": 1, "matched_keywords": ["AI", "Agent"]},
            "rationale": "命中账号关键词，适合教程体承接。",
        }])
        topic = self.db.list_topics(limit=5)[0]
        draft = self.db.save_draft(
            topic["id"], "原标题：把重复动作交给 AI",
            "# 原标题：把重复动作交给 AI\n\n> 摘要：先从每天重复三次的动作开始。\n\n## 01 为什么是现在\n\n每天复制粘贴三次以上的动作，就是最值得交给 Agent 的入口。\n\n## 02 三个步骤\n\n1. 拆清输入、处理、输出\n2. 保留来源链接：https://example.com/agent-office\n3. 先跑一个小流程，记录省下的时间\n\n## 03 常见误区\n\n- 一次就想全自动，结果连输入都没理清\n\n## 参考来源\n\n- https://example.com/agent-office\n",
            "local-outline-v1",
        )
        return topic, draft

    # ---- catalog -----------------------------------------------------------
    def test_catalog_has_51_sources_in_9_categories(self):
        status, data = self.get_json("/api/sources/templates")
        self.assertEqual(status, 200)
        self.assertEqual(data["count"], 51)
        self.assertEqual(len(data["categories"]), 9)
        ids, urls, total = set(), set(), 0
        expected_categories = {
            "科技与商业", "产品与创作", "开发与技术", "国际视野", "财经与职场",
            "教育与健康", "生活方式与亲子", "影视娱乐与体育", "设计·数码·汽车",
        }
        self.assertEqual({c["name"] for c in data["categories"]}, expected_categories)
        for category in data["categories"]:
            self.assertTrue(category["items"])
            for item in category["items"]:
                self.assertTrue(item["id"] and item["name"] and item["desc"])
                self.assertTrue(item["url"].startswith("https://"))
                self.assertEqual(item["category"], category["name"])
                self.assertNotIn(item["id"], ids)
                self.assertNotIn(item["url"], urls)
                ids.add(item["id"])
                urls.add(item["url"])
                total += 1
        self.assertEqual(total, data["count"])
        self.assertEqual(total, len(list_source_templates()["categories"][0]["items"]) +
                         sum(len(c["items"]) for c in data["categories"][1:]))

    # ---- profile -----------------------------------------------------------
    def test_profile_extended_fields_roundtrip_and_validation(self):
        status, data = self.put_json("/api/profile", {
            "niche": "教育与学习", "audience": "备考学生和家长", "tone": "耐心、具体",
            "keywords": ["备考", "学习方法", "备考"],
            "track_key": "education", "primary_platform": "xiaohongshu",
            "platforms": ["xiaohongshu", "wechat", "xiaohongshu", " "],
            "goals": ["grow", "authority", "grow"],
        })
        self.assertEqual(status, 200)
        profile = data["profile"]
        self.assertEqual(profile["track_key"], "education")
        self.assertEqual(profile["primary_platform"], "xiaohongshu")
        self.assertEqual(profile["platforms"], ["xiaohongshu", "wechat"])
        self.assertEqual(profile["goals"], ["grow", "authority"])
        self.assertEqual(profile["keywords"], ["备考", "学习方法"])

        status, data = self.get_json("/api/profile")
        self.assertEqual(status, 200)
        self.assertEqual(data["profile"]["track_key"], "education")
        self.assertEqual(data["profile"]["goals"], ["grow", "authority"])

        status, data = self.put_json("/api/profile", {"goals": "not-a-list"})
        self.assertEqual(status, 400)
        status, data = self.put_json("/api/profile", {"platforms": [1, 2]})
        self.assertEqual(status, 400)

    def test_legacy_profile_table_migrates_new_columns(self):
        with tempfile.TemporaryDirectory(prefix="mf-legacy-") as legacy_dir:
            db_path = Path(legacy_dir) / "legacy.sqlite3"
            conn = sqlite3.connect(db_path)
            conn.execute(
                "CREATE TABLE creator_profile (id INTEGER PRIMARY KEY CHECK (id = 1), "
                "niche TEXT NOT NULL DEFAULT '', audience TEXT NOT NULL DEFAULT '', "
                "tone TEXT NOT NULL DEFAULT '', keywords_json TEXT NOT NULL DEFAULT '[]', "
                "excluded_keywords_json TEXT NOT NULL DEFAULT '[]', "
                "updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))"
            )
            conn.execute("INSERT INTO creator_profile (id, niche) VALUES (1, '老账号')")
            conn.commit()
            conn.close()
            db = Database(str(db_path))
            profile = db.get_profile()
            self.assertEqual(profile["niche"], "老账号")
            self.assertEqual(profile["track_key"], "")
            self.assertEqual(profile["primary_platform"], "")
            self.assertEqual(profile["goals"], [])
            self.assertEqual(profile["platforms"], [])
            updated = db.update_profile({"track_key": "finance_career", "goals": ["monetize"], "platforms": ["zhihu"]})
            self.assertEqual(updated["track_key"], "finance_career")
            self.assertEqual(updated["goals"], ["monetize"])

    # ---- AI settings -------------------------------------------------------
    def test_ai_settings_local_lifecycle_hides_key(self):
        status, data = self.get_json("/api/ai/status")
        self.assertEqual(status, 200)
        self.assertFalse(data["configured"])
        self.assertEqual(data["source"], "none")
        self.assertFalse(data["env_locked"])
        self.assertEqual(len(data["presets"]), len(AI_PROVIDER_PRESETS))
        self.assertTrue(any(p["id"] == "deepseek" for p in data["presets"]))

        status, data = self.get_json("/api/ai/settings")
        self.assertEqual(status, 200)
        settings = data["settings"]
        self.assertFalse(settings["configured"])
        self.assertFalse(settings["env_locked"])
        self.assertNotIn("api_key", settings)
        self.assertEqual(settings["presets"], AI_PROVIDER_PRESETS)

        # Plain HTTP outside loopback is refused unless explicitly allowed for loopback only.
        status, data = self.put_json("/api/ai/settings", {
            "base_url": "http://example.com/v1", "model": "demo-model", "api_key": "sk-secret-123",
        })
        self.assertEqual(status, 400)
        self.assertFalse((self.data_dir / "ai_settings.json").exists())

        # Missing fields → friendly validation error.
        status, data = self.put_json("/api/ai/settings", {"base_url": "", "model": ""})
        self.assertEqual(status, 400)
        self.assertIn("接口地址", data["error"])

        # Save a loopback HTTP endpoint for the local fake provider.
        status, data = self.put_json("/api/ai/settings", {
            "base_url": self.ai_url, "model": "demo-model", "api_key": "sk-secret-123",
            "allow_local_http": True, "timeout": 20,
        })
        self.assertEqual(status, 200)
        saved = data["settings"]
        self.assertTrue(saved["configured"])
        self.assertEqual(saved["source"], "local_settings")
        self.assertEqual(saved["base_url"], self.ai_url)
        self.assertEqual(saved["model"], "demo-model")
        self.assertTrue(saved["api_key_configured"])
        self.assertTrue(saved["credential_present"])
        self.assertEqual(saved["credential_storage"], "local_file_0600")
        self.assertEqual(saved["timeout"], 20)
        self.assertNotIn("api_key", saved)
        self.assertNotIn("sk-secret-123", json.dumps(data, ensure_ascii=False))
        settings_file = self.data_dir / "ai_settings.json"
        self.assertTrue(settings_file.exists())
        stored = json.loads(settings_file.read_text(encoding="utf-8"))
        self.assertEqual(stored["api_key"], "sk-secret-123")
        self.assertEqual(stored["model"], "demo-model")

        # /api/ai/status reports the same non-secret state and the right storage kind.
        status, data = self.get_json("/api/ai/status")
        self.assertEqual(status, 200)
        self.assertTrue(data["configured"])
        self.assertEqual(data["source"], "local_settings")
        self.assertFalse(data["env_locked"])
        self.assertEqual(data["model"], "demo-model")
        self.assertEqual(data["credential_storage"], "local_file_0600")
        self.assertNotIn("api_key", data)
        self.assertNotIn("sk-secret-123", json.dumps(data, ensure_ascii=False))

        # Save again without api_key: existing key is preserved.
        status, data = self.put_json("/api/ai/settings", {
            "base_url": self.ai_url, "model": "demo-model-2", "allow_local_http": True,
        })
        self.assertEqual(status, 200)
        self.assertTrue(data["settings"]["api_key_configured"])
        self.assertEqual(read_local_ai_settings()["api_key"], "sk-secret-123")

        # Connection test uses the saved config and sends a minimal real chat request.
        status, data = self.post_json("/api/ai/settings/test", {})
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["model"], "demo-model-2")
        self.assertEqual(data["provider_host"], "127.0.0.1")
        self.assertIsInstance(data["latency_ms"], int)
        self.assertEqual(data["reply"], "OK")
        self.assertEqual(FakeAIHandler.calls, 1)
        self.assertEqual(FakeAIHandler.last_path, "/v1/chat/completions")
        self.assertEqual(FakeAIHandler.last_authorization, "Bearer sk-secret-123")
        self.assertEqual(FakeAIHandler.last_payload["model"], "demo-model-2")
        self.assertEqual(FakeAIHandler.last_payload["max_tokens"], 256)

        # Clearing the key keeps the endpoint but removes the credential.
        status, data = self.put_json("/api/ai/settings", {
            "base_url": self.ai_url, "model": "demo-model-2", "allow_local_http": True, "clear_api_key": True,
        })
        self.assertEqual(status, 200)
        self.assertFalse(data["settings"]["api_key_configured"])
        self.assertEqual(read_local_ai_settings()["api_key"], "")

        # Delete removes the local settings file and returns to unconfigured.
        status, data = self.delete_json("/api/ai/settings")
        self.assertEqual(status, 200)
        self.assertFalse(data["settings"]["configured"])
        self.assertFalse(settings_file.exists())
        status, data = self.get_json("/api/ai/settings")
        self.assertEqual(data["settings"]["source"], "none")

    def test_ai_settings_test_endpoint_handles_unsaved_form_and_errors(self):
        # Nothing configured yet.
        status, data = self.post_json("/api/ai/settings/test", {})
        self.assertEqual(status, 400)
        self.assertIn("尚未配置", data["error"])

        # Unsaved form values can be tested directly.
        status, data = self.post_json("/api/ai/settings/test", {
            "base_url": self.ai_url, "model": "demo-unsaved", "api_key": "sk-temp",
            "allow_local_http": True,
        })
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(data["model"], "demo-unsaved")
        self.assertEqual(FakeAIHandler.last_authorization, "Bearer sk-temp")
        # Testing must not persist anything.
        self.assertFalse((self.data_dir / "ai_settings.json").exists())

        # Invalid URL scheme is rejected before calling any provider.
        calls_before = FakeAIHandler.calls
        status, data = self.post_json("/api/ai/settings/test", {
            "base_url": "http://example.com/v1", "model": "demo", "allow_local_http": False,
        })
        self.assertEqual(status, 400)
        self.assertIn("HTTPS", data["error"])
        self.assertEqual(FakeAIHandler.calls, calls_before)

        # 401 from provider is translated into an actionable Chinese message.
        FakeAIHandler.response_status = 401
        FakeAIHandler.response_body = {"error": {"message": "invalid api key"}}
        status, data = self.post_json("/api/ai/settings/test", {
            "base_url": self.ai_url, "model": "demo", "api_key": "sk-bad", "allow_local_http": True,
        })
        self.assertEqual(status, 400)
        self.assertIn("AI 连接失败", data["error"])
        self.assertIn("API Key", data["error"])

    def test_environment_ai_settings_take_priority_and_lock_page_edits(self):
        status, _ = self.put_json("/api/ai/settings", {
            "base_url": self.ai_url, "model": "local-model", "api_key": "sk-local", "allow_local_http": True,
        })
        self.assertEqual(status, 200)
        self.assertTrue((self.data_dir / "ai_settings.json").exists())

        # Once env vars are present, they win over the saved file and the page is read-only.
        with patch.dict(os.environ, {
            "MEDIAFORGE_AI_BASE_URL": "https://api.example.com/v1",
            "MEDIAFORGE_AI_MODEL": "env-model",
            "MEDIAFORGE_AI_API_KEY": "sk-env-secret",
        }):
            resolved = resolve_ai_config()
            self.assertEqual(resolved.source, "environment")
            self.assertEqual(resolved.base_url, "https://api.example.com/v1")
            self.assertEqual(resolved.model, "env-model")
            self.assertEqual(resolved.api_key, "sk-env-secret")

            status, data = self.get_json("/api/ai/settings")
            self.assertEqual(status, 200)
            settings = data["settings"]
            self.assertTrue(settings["configured"])
            self.assertTrue(settings["env_locked"])
            self.assertEqual(settings["source"], "environment")
            self.assertEqual(settings["model"], "env-model")
            self.assertEqual(settings["credential_storage"], "environment_only")
            self.assertNotIn("sk-env-secret", json.dumps(data, ensure_ascii=False))

            status, data = self.get_json("/api/ai/status")
            self.assertEqual(status, 200)
            self.assertTrue(data["configured"])
            self.assertTrue(data["env_locked"])
            self.assertEqual(data["source"], "environment")
            self.assertEqual(data["credential_storage"], "environment_only")

            status, data = self.put_json("/api/ai/settings", {
                "base_url": "https://other.example.com/v1", "model": "page-model",
            })
            self.assertEqual(status, 409)
            self.assertIn("环境变量", data["error"])

            status, data = self.delete_json("/api/ai/settings")
            self.assertEqual(status, 409)
            self.assertIn("环境变量", data["error"])

        # After removing env vars the saved local file becomes active again.
        resolved = resolve_ai_config()
        self.assertEqual(resolved.source, "local_settings")
        self.assertEqual(resolved.model, "local-model")
        self.assertEqual(resolved.api_key, "sk-local")

    def test_local_ai_settings_file_helpers(self):
        target = self.data_dir / "nested" / "ai_settings.json"
        write_local_ai_settings({
            "base_url": "https://api.deepseek.com/v1/", "model": "deepseek-chat",
            "api_key": "sk-file", "timeout": 30, "allow_local_http": False,
        }, path=target)
        raw = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(raw["base_url"], "https://api.deepseek.com/v1")
        self.assertEqual(raw["api_key"], "sk-file")
        self.assertEqual(raw["timeout"], 30.0)
        self.assertTrue(raw["updated_at"].endswith("Z"))
        self.assertFalse(target.with_name(target.name + ".tmp").exists())
        resolved = resolve_ai_config(path=target)
        self.assertEqual(resolved.source, "local_settings")
        self.assertEqual(resolved.base_url, "https://api.deepseek.com/v1")

    # ---- offline drafting --------------------------------------------------
    def test_local_outline_creates_editable_draft_without_ai(self):
        topic, _ = self.seed_topic_and_draft()
        self.assertEqual(topic["status"], "suggested")
        status, data = self.post_json(f"/api/topics/{topic['id']}/outline", {"instruction": "多给一个学生党案例"})
        self.assertEqual(status, 201)
        draft = data["draft"]
        self.assertEqual(draft["model"], "local-outline-v1")
        self.assertEqual(draft["topic_id"], topic["id"])
        self.assertIn(topic["title"], draft["body_markdown"])
        self.assertIn("AI Agent 如何进入普通人的办公桌", draft["body_markdown"])
        self.assertIn("https://example.com/agent-office", draft["body_markdown"])
        self.assertIn("[待核实]", draft["body_markdown"])
        self.assertIn("[待补充]", draft["body_markdown"])
        self.assertIn("想用 AI 提效的职场人", draft["body_markdown"])
        self.assertIn("多给一个学生党案例", draft["body_markdown"])
        self.assertEqual(data["outline"]["model"], "local-outline-v1")
        self.assertGreaterEqual(data["outline"]["source_count"], 1)
        self.assertGreaterEqual(data["outline"]["evidence_count"], 1)
        self.assertIn("免 AI", data["notice"])
        # Topic moves from suggested to in_progress, and the draft is persisted.
        detail = self.db.get_topic_detail(topic["id"])
        self.assertIsNotNone(detail)
        self.assertEqual(detail["status"], "in_progress")
        saved = self.db.get_draft(draft["id"])
        self.assertIsNotNone(saved)
        self.assertEqual(saved["model"], "local-outline-v1")

        status, data = self.post_json("/api/topics/999999/outline", {})
        self.assertEqual(status, 404)

    def test_local_platform_variants_work_offline_and_keep_sources(self):
        _, draft = self.seed_topic_and_draft()
        FakeAIHandler.calls = 0

        status, data = self.post_json(f"/api/drafts/{draft['id']}/variants", {
            "platform": "wechat", "mode": "local",
        })
        self.assertEqual(status, 201)
        wechat = data["variant"]
        self.assertEqual(wechat["platform"], "wechat")
        self.assertEqual(wechat["model"], "local-adapter-v1")
        self.assertTrue(wechat["body_markdown"].startswith("# "))
        self.assertIn("https://example.com/agent-office", wechat["body_markdown"])
        self.assertIn("未调用 AI", data["notice"])

        status, data = self.post_json(f"/api/drafts/{draft['id']}/variants", {
            "platform": "xiaohongshu", "mode": "offline",
        })
        self.assertEqual(status, 201)
        xhs = data["variant"]
        self.assertEqual(xhs["model"], "local-adapter-v1")
        self.assertIn("话题标签", xhs["body_markdown"])
        self.assertIn("https://example.com/agent-office", xhs["body_markdown"])
        # Local adaptation must produce copy-ready text, not markdown scaffolding noise.
        self.assertNotIn("> 摘要", xhs["body_markdown"])
        self.assertNotIn("**封面标题", xhs["body_markdown"])
        self.assertNotIn("## 正文", xhs["body_markdown"])

        status, data = self.post_json(f"/api/drafts/{draft['id']}/variants", {
            "platform": "douyin", "mode": "rule",
        })
        self.assertEqual(status, 201)
        self.assertEqual(data["variant"]["model"], "local-adapter-v1")
        self.assertIn("分镜", data["variant"]["body_markdown"])
        self.assertIn("字幕 / 旁白", data["variant"]["body_markdown"])
        self.assertIn("| 7 | 结尾提问", data["variant"]["body_markdown"])
        self.assertEqual(FakeAIHandler.calls, 0)

        status, data = self.get_json(f"/api/drafts/{draft['id']}/variants")
        self.assertEqual(status, 200)
        self.assertEqual(len(data["variants"]), 3)

        # AI mode still requires a configured provider and does not silently fall back.
        status, data = self.post_json(f"/api/drafts/{draft['id']}/variants", {
            "platform": "wechat",
        })
        self.assertEqual(status, 503)
        self.assertIn("not configured", data["error"].lower())

        status, data = self.post_json(f"/api/drafts/{draft['id']}/variants", {
            "platform": "wechat", "mode": "nonsense",
        })
        self.assertEqual(status, 400)
        self.assertIn("mode", data["error"])

    def test_local_outline_then_local_variant_is_copy_ready(self):
        topic, _ = self.seed_topic_and_draft()
        status, data = self.post_json(f"/api/topics/{topic['id']}/outline", {})
        self.assertEqual(status, 201)
        draft = data["draft"]
        self.assertEqual(draft["model"], "local-outline-v1")

        status, data = self.post_json(f"/api/drafts/{draft['id']}/variants", {
            "platform": "xiaohongshu", "mode": "local",
        })
        self.assertEqual(status, 201)
        body = data["variant"]["body_markdown"]
        self.assertIn("封面标题：", body)
        self.assertIn("话题标签", body)
        self.assertIn("参考来源", body)
        self.assertIn("https://example.com/agent-office", body)
        # Outline scaffolding must not leak into platform copy as blockquotes/placeholders.
        self.assertNotIn("> 本地写作提纲", body)
        self.assertNotIn("[待核实]", body)
        self.assertNotIn("[数字/日期", body)
        self.assertNotIn("**", body)
        self.assertNotIn("## ", body)

    def test_local_outline_cleans_rss_html_and_unrelated_summary(self):
        from mediaforge.local_writer import build_local_outline, build_local_platform_variant

        topic = {"title": "小纸 Pico 墨水屏上架", "suggested_angle": "从通勤阅读场景切入"}
        profile = {"audience": "喜欢阅读的上班族", "niche": "数码与效率", "keywords": ["墨水屏", "阅读"]}
        unrelated = build_local_outline(topic, {"source_count": 1, "sources": [{
            "title": "小纸 Pico 墨水屏上架少数派",
            "source_name": "少数派",
            "published_at": "2026-12-29T00:26:12Z",
            "summary": "立刻前往购买 <a href=\"https://sspai.com/x\" targe…",
            "url": "https://sspai.com/post/1",
        }]}, profile)["body_markdown"]
        self.assertIn("小纸 Pico 墨水屏上架", unrelated)
        self.assertNotIn("<a", unrelated)
        self.assertNotIn("targe…", unrelated)
        self.assertNotIn("立刻前往", unrelated)
        self.assertIn("摘要信息较少", unrelated)

        relevant = build_local_outline(topic, {"source_count": 1, "sources": [{
            "title": "小纸 Pico 墨水屏上架",
            "source_name": "少数派",
            "published_at": "2026-12-29T00:26:12Z",
            "summary": "<p>小纸 <b>Pico</b> 墨水屏正式上架，售价 999 元。</p><script>alert(1)</script>",
            "url": "https://sspai.com/post/2",
        }]}, profile)["body_markdown"]
        self.assertIn("小纸 Pico 墨水屏正式上架，售价 999 元。", relevant)
        self.assertNotIn("<p>", relevant)
        self.assertNotIn("<script", relevant)
        variant = build_local_platform_variant(
            {"title": "小纸 Pico 墨水屏上架", "body_markdown": unrelated, "model": "local-outline-v1"},
            "xiaohongshu", profile,
        )
        self.assertNotIn("# 小纸", variant)
        self.assertIn("封面标题：", variant)
        self.assertNotIn("图卡脚本（5–8 页）\nP8", variant)

    # ---- checklist ---------------------------------------------------------
    def test_publishing_checklist_json_and_markdown_contracts(self):
        status, data = self.get_json("/api/publishing/checklist?platform=xiaohongshu&format=json")
        self.assertEqual(status, 200)
        self.assertEqual(data["platform"], "xiaohongshu")
        self.assertEqual(data["platform_label"], "小红书")
        self.assertIn("小红书", data["title"])
        self.assertGreaterEqual(len(data["steps"]), 4)
        self.assertTrue(all(isinstance(step, str) and step for step in data["steps"]))
        self.assertIn("人工发布辅助清单", data["notice"])
        self.assertNotIn("steps", data["steps"][0])

        with urlopen(self.base + "/api/publishing/checklist?platform=xiaohongshu", timeout=8) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("text/markdown", response.headers.get("Content-Type", ""))
            markdown = response.read().decode("utf-8")
        self.assertTrue(markdown.startswith("# 小红书发布前检查清单"))
        self.assertIn("- [ ]", markdown)

        status, data = self.get_json("/api/publishing/checklist?platform=unknown&format=json")
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()