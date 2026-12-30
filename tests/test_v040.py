import hashlib
import json
import os
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mediaforge.__main__ import Handler
from mediaforge.catalog import list_source_templates
from mediaforge.ingestion import IngestionService
from mediaforge.storage import Database
from mediaforge.topics import TopicEngine

ROOT = Path(__file__).resolve().parent.parent


class FakeAIHandler(BaseHTTPRequestHandler):
    response_body = {"choices": [{"message": {"content": "[]"}}]}

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length:
            self.rfile.read(length)
        body = json.dumps(type(self).response_body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class MediaForgeV040Tests(unittest.TestCase):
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
        cls.ai_url = f"http://127.0.0.1:{cls.ai_server.server_port}/v1"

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
        FakeAIHandler.response_body = {"choices": [{"message": {"content": "[]"}}]}

    # ---- helpers -----------------------------------------------------------
    def request(self, method, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(self.base + path, data=data, method=method,
                      headers={"Content-Type": "application/json"} if data is not None else {})
        try:
            with urlopen(req, timeout=5) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            return error.code, json.loads(error.read().decode("utf-8") or "{}")

    def get_json(self, path):
        return self.request("GET", path)

    def post_json(self, path, payload=None):
        return self.request("POST", path, payload if payload is not None else {})

    def add_source(self, name="测试源", url="https://example.com/feed"):
        return self.db.add_source(name, url)

    def add_item(self, source_id, title, url, summary="摘要文本", published_at="2026-12-27T08:00:00Z"):
        inserted = self.db.save_items(source_id, [{
            "title": title, "url": url, "canonical_url": url, "summary": summary,
            "author": "", "published_at": published_at, "fetched_at": "2026-12-27T09:00:00Z",
            "content_hash": hashlib.sha256(url.encode()).hexdigest(),
        }])
        self.assertEqual(inserted, 1)
        items = self.db.list_items(limit=200, source_id=source_id)
        return next(item for item in items if item["url"] == url)

    def seed_topic_and_draft(self):
        source = self.add_source()
        item = self.add_item(source["id"], "AI 工具如何重塑创作者工作流", "https://example.com/a")
        self.db.update_profile({"niche": "AI 工具", "audience": "创作者", "tone": "实用",
                                "keywords": ["AI", "创作者"], "excluded_keywords": []})
        self.db.save_topic_candidates([{
            "content_item_id": item["id"], "evidence_item_ids": [item["id"]],
            "title": "AI 工具如何重塑创作者工作流", "suggested_angle": "面向创作者的实操拆解",
            "score": 78, "score_breakdown": {"relevance": 40, "freshness": 20, "source_evidence": 10,
                                             "source_count": 1, "evidence_count": 1, "matched_keywords": ["AI"]},
            "rationale": "测试用选题",
        }])
        topic = self.db.list_topics(limit=5)[0]
        draft = self.db.save_draft(topic["id"], "原标题", "# 正文\n\n这是一段原始正文。", "demo-model")
        return topic, draft

    # ---- tests -------------------------------------------------------------
    def test_health_reports_v040_capabilities(self):
        status, data = self.get_json("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["version"], "0.5.1")
        for capability in ("overview_dashboard", "source_templates", "item_to_topic", "draft_compose", "full_backup_export"):
            self.assertIn(capability, data["capabilities"])

    def test_overview_aggregates_workspace_stats(self):
        source = self.add_source()
        self.add_item(source["id"], "AI 工具如何重塑创作者工作流", "https://example.com/a")
        self.add_item(source["id"], "另一条热点内容", "https://example.com/b", published_at="2026-12-26T08:00:00Z")
        self.db.update_profile({"keywords": ["AI"], "excluded_keywords": []})
        TopicEngine(self.db).generate(limit=50)
        topic = self.db.list_topics(limit=5)[0]
        draft = self.db.save_draft(topic["id"], "标题", "正文", "demo-model")
        self.db.save_draft_variant(draft["id"], "xiaohongshu", "小红书版本", "demo-model")
        soon = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        later = (datetime.now(timezone.utc) + timedelta(days=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.db.create_calendar_entry({"title": "近期排期", "platform": "wechat", "scheduled_at": soon})
        self.db.create_calendar_entry({"title": "远期排期", "platform": "wechat", "scheduled_at": later})

        status, data = self.get_json("/api/overview")
        self.assertEqual(status, 200)
        self.assertEqual(data["sources_total"], 1)
        self.assertEqual(data["items_total"], 2)
        self.assertEqual(data["drafts_saved"], 1)
        self.assertEqual(data["variants_total"], 1)
        self.assertEqual(data["calendar_pending"], 2)
        self.assertEqual(len(data["trend"]), 14)
        self.assertTrue(all("date" in point and "count" in point for point in data["trend"]))
        self.assertEqual(len(data["upcoming_calendar"]), 2)
        self.assertEqual(data["upcoming_calendar"][0]["title"], "近期排期")
        self.assertEqual(data["top_sources"][0]["item_count"], 2)
        self.assertEqual(len(data["recent_items"]), 2)
        self.assertTrue(data["recent_topics"])

    def test_source_templates_catalog(self):
        status, data = self.get_json("/api/sources/templates")
        self.assertEqual(status, 200)
        self.assertEqual(data["count"], 51)
        self.assertEqual(len(data["categories"]), 9)
        total = 0
        for category in data["categories"]:
            self.assertTrue(category["name"])
            self.assertTrue(category["items"])
            for item in category["items"]:
                self.assertTrue(item["id"] and item["name"] and item["desc"])
                self.assertTrue(item["url"].startswith("https://"))
                self.assertEqual(item["category"], category["name"])
                total += 1
        self.assertEqual(total, data["count"])
        self.assertEqual(data["count"], len(list_source_templates()["categories"][0]["items"]) +
                         sum(len(c["items"]) for c in data["categories"][1:]))

    def test_items_source_filter_and_pagination(self):
        s1 = self.add_source("源一", "https://example.com/feed1")
        s2 = self.add_source("源二", "https://example.com/feed2")
        self.add_item(s1["id"], "源一的文章一", "https://example.com/1")
        self.add_item(s1["id"], "源一的文章二", "https://example.com/2")
        self.add_item(s2["id"], "源二的文章", "https://example.com/3")

        status, data = self.get_json(f"/api/items?source_id={s1['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(data["count"], 2)
        self.assertEqual(len(data["items"]), 2)
        self.assertEqual({item["source_name"] for item in data["items"]}, {"源一"})

        status, data = self.get_json(f"/api/items?source_id={s2['id']}")
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["items"][0]["title"], "源二的文章")

        status, data = self.get_json("/api/items?limit=1&offset=1")
        self.assertEqual(data["count"], 3)
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["offset"], 1)
        self.assertEqual(data["limit"], 1)

        from urllib.parse import quote
        status, data = self.get_json("/api/items?q=" + quote("源一"))
        self.assertEqual(data["count"], 2)

    def test_item_to_topic_endpoint(self):
        source = self.add_source()
        item = self.add_item(source["id"], "AI 编程工具进入团队协作时代", "https://example.com/agent")
        self.db.update_profile({"niche": "AI 工具", "audience": "开发者", "tone": "直接",
                                "keywords": ["AI", "编程"], "excluded_keywords": ["八卦"]})

        status, data = self.post_json(f"/api/items/{item['id']}/topic")
        self.assertEqual(status, 201)
        topic = data["topic"]
        self.assertEqual(topic["title"], "AI 编程工具进入团队协作时代")
        self.assertGreater(topic["score"], 0)
        self.assertEqual(len(topic["evidence"]), 1)
        self.assertEqual(topic["evidence"][0]["url"], "https://example.com/agent")
        self.assertIn("notice", data)

        status, data = self.post_json("/api/items/999999/topic")
        self.assertEqual(status, 404)

        excluded_source = self.add_source("八卦源", "https://example.com/gossip")
        excluded_item = self.add_item(excluded_source["id"], "明星八卦合集", "https://example.com/gossip/1")
        status, data = self.post_json(f"/api/items/{excluded_item['id']}/topic")
        self.assertEqual(status, 400)
        self.assertIn("排除关键词", data["error"])

    def test_calendar_upcoming_window(self):
        def stamp(delta):
            return (datetime.now(timezone.utc) + delta).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.db.create_calendar_entry({"title": "一天后计划", "platform": "wechat", "scheduled_at": stamp(timedelta(days=1))})
        self.db.create_calendar_entry({"title": "三天后准备完成", "platform": "douyin", "scheduled_at": stamp(timedelta(days=3))})
        self.db.create_calendar_entry({"title": "二十天后远期", "platform": "wechat", "scheduled_at": stamp(timedelta(days=20))})
        self.db.create_calendar_entry({"title": "已发布", "platform": "wechat", "scheduled_at": stamp(timedelta(days=2)), "status": "published"})

        status, data = self.get_json("/api/calendar/upcoming?days=7")
        self.assertEqual(status, 200)
        self.assertEqual(data["count"], 2)
        titles = [entry["title"] for entry in data["entries"]]
        self.assertIn("一天后计划", titles)
        self.assertIn("三天后准备完成", titles)
        self.assertNotIn("二十天后远期", titles)
        self.assertNotIn("已发布", titles)

        status, data = self.get_json("/api/calendar/upcoming?days=999")
        self.assertEqual(status, 200)
        self.assertEqual(data["days"], 60)

    def test_backup_export_endpoint(self):
        topic, draft = self.seed_topic_and_draft()
        with urlopen(self.base + "/api/backup", timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("application/json", response.headers.get("Content-Type", ""))
            payload = json.loads(response.read().decode("utf-8"))
        self.assertEqual(payload["app"], "MediaForge")
        self.assertEqual(payload["format_version"], 1)
        self.assertTrue(payload["exported_at"].endswith("Z"))
        self.assertEqual(payload["counts"]["drafts"], 1)
        self.assertEqual(payload["counts"]["sources"], 1)
        self.assertEqual(len(payload["data"]["drafts"]), 1)
        self.assertEqual(payload["data"]["drafts"][0]["title"], "原标题")
        for table in ("sources", "content_items", "topic_candidates", "drafts", "calendar_entries", "creator_analytics"):
            self.assertIn(table, payload["data"])

    def test_compose_titles_and_polish_with_fake_ai(self):
        topic, draft = self.seed_topic_and_draft()
        with patch.dict(os.environ, {"MEDIAFORGE_AI_API_KEY": "test-key", "MEDIAFORGE_AI_BASE_URL": self.ai_url,
                                     "MEDIAFORGE_AI_MODEL": "fake-model",
                                     "MEDIAFORGE_AI_ALLOW_LOCAL_HTTP": "true"}, clear=False):
            FakeAIHandler.response_body = {"choices": [{"message": {"content": '["标题甲", "标题乙", "标题丙"]'}}]}
            status, data = self.post_json(f"/api/drafts/{draft['id']}/compose", {"action": "titles", "count": 3})
            self.assertEqual(status, 200)
            self.assertEqual(data["action"], "titles")
            self.assertEqual(data["titles"], ["标题甲", "标题乙", "标题丙"])

            FakeAIHandler.response_body = {"choices": [{"message": {"content": "润色后的完整正文"}}]}
            status, data = self.post_json(f"/api/drafts/{draft['id']}/compose", {"action": "polish"})
            self.assertEqual(status, 200)
            self.assertEqual(data["action"], "polish")
            self.assertEqual(data["result"], "润色后的完整正文")

            FakeAIHandler.response_body = {"choices": [{"message": {"content": "1. 开头\n2. 正文\n3. 结尾"}}]}
            status, data = self.post_json(f"/api/drafts/{draft['id']}/compose", {"action": "outline"})
            self.assertEqual(status, 200)
            self.assertIn("开头", data["result"])

            # Legacy JSON-array hook responses must be normalized into Markdown that can be inserted into the draft.
            FakeAIHandler.response_body = {"choices": [{"message": {"content": '["开头甲", "开头乙", "开头丙"]'}}]}
            status, data = self.post_json(f"/api/drafts/{draft['id']}/compose", {"action": "hook"})
            self.assertEqual(status, 200)
            self.assertIn("### 开头方案 1", data["result"])
            self.assertIn("开头甲", data["result"])
            self.assertNotIn('["开头甲"', data["result"])

            FakeAIHandler.response_body = {"choices": [{"message": {"content": "#### 直接 Markdown 开头\n\n正文"}}]}
            status, data = self.post_json(f"/api/drafts/{draft['id']}/compose", {"action": "hook"})
            self.assertEqual(status, 200)
            self.assertEqual(data["result"], "#### 直接 Markdown 开头\n\n正文")

            status, data = self.post_json(f"/api/drafts/{draft['id']}/compose", {"action": "unknown"})
            self.assertEqual(status, 400)

            status, data = self.post_json("/api/drafts/999999/compose", {"action": "polish"})
            self.assertEqual(status, 404)

    def test_compose_without_ai_returns_503(self):
        topic, draft = self.seed_topic_and_draft()
        with patch.dict(os.environ, {}, clear=False):
            for key in ("MEDIAFORGE_AI_API_KEY", "MEDIAFORGE_AI_BASE_URL", "MEDIAFORGE_AI_MODEL"):
                os.environ.pop(key, None)
            status, data = self.post_json(f"/api/drafts/{draft['id']}/compose", {"action": "polish"})
        self.assertEqual(status, 503)
        self.assertIn("not configured", data["error"].lower())

    def test_web_assets_are_v040_spa_and_mirrored(self):
        index = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        appjs = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        for view in ("overview", "radar", "profile", "topics", "editor",
                     "format", "calendar", "review", "publish", "settings"):
            self.assertIn(f'data-view="{view}"', index)
        for element_id in ("calendar-grid", "drawer-body", "compose-tools", "template-list",
                           "format-draft-select", "settings-status", "topic-sort", "ov-trend"):
            self.assertIn(f'id="{element_id}"', index)
        self.assertNotIn("开发中", index)
        self.assertIn("小K自媒体工坊", index)
        self.assertIn("mfActivateView", appjs)
        self.assertIn("/api/overview", appjs)
        self.assertIn("/api/sources/templates", appjs)
        self.assertIn("/api/calendar", appjs)
        for name in ("index.html", "app.js", "style.css"):
            self.assertEqual((ROOT / "web" / name).read_bytes(),
                             (ROOT / "mediaforge" / "web" / name).read_bytes(),
                             f"{name} 未同步到 mediaforge/web/")

    def test_workspace_html_served_via_http(self):
        with urlopen(self.base + "/", timeout=5) as response:
            html = response.read().decode("utf-8")
        self.assertIn("小K自媒体工坊", html)
        self.assertIn('data-view="calendar"', html)
        self.assertIn("id=\"calendar-grid\"", html)


if __name__ == "__main__":
    unittest.main()