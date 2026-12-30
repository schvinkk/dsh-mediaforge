"""Contract tests for the 0.6.0 ContentKit, visual asset pack and quick create."""
from __future__ import annotations

import io
import json
import threading
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mediaforge.__main__ import Handler
from mediaforge.ai import AIProviderError
from mediaforge.creator_kit import (
    build_local_content_kit,
    enrich_kit_with_ai_draft,
    normalize_goal,
    parse_notes,
)
from mediaforge.ingestion import IngestionService
from mediaforge.local_writer import build_local_platform_variant
from mediaforge.storage import Database
from mediaforge.topics import TopicEngine
from mediaforge.visual_assets import build_visual_assets, export_asset_pack, list_themes


class CreatorKitUnitTests(unittest.TestCase):
    def sample_kit(self):
        return build_local_content_kit(
            "为什么孩子背单词总记不住？",
            "每天背20个，第二天只剩3个\n问题不在记忆力，而是没有复习节奏\n"
            "按 1/3/7 天回滚复习，每次 5 分钟\n先测再背，只背不会的",
            "xiaohongshu", "tutorial", "温和但直接",
            {"keywords": ["背单词", "家庭教育"]},
        )

    def test_local_kit_turns_notes_into_clean_structure(self):
        kit = self.sample_kit()
        self.assertFalse(kit["used_ai"])
        self.assertEqual(kit["platform"], "xiaohongshu")
        self.assertEqual(kit["goal"], "tutorial")
        self.assertEqual(kit["goal_label"], "干货教程")
        self.assertEqual(len(kit["titles"]), 5)
        self.assertTrue(all("？：" not in title for title in kit["titles"]))
        self.assertTrue(all("？？" not in hook for hook in kit["hooks"]))
        self.assertIn("：4 个能马上用的小方法", kit["titles"][1])
        self.assertGreaterEqual(len(kit["card_points"]), 4)
        self.assertTrue(any(item.startswith("#") for item in kit["hashtags"]))
        self.assertTrue(kit["summary"].startswith("每天背20个"))
        self.assertIn("01 为什么值得做", kit["draft_markdown"])
        self.assertIn("03 容易踩的坑", kit["draft_markdown"])
        # The opening lead must not be repeated inside the first section.
        self.assertEqual(kit["draft_markdown"].count("每天背20个，第二天只剩3个"), 1)
        for section in kit["outline"]:
            self.assertTrue(section["heading"])
            self.assertTrue(section["points"])

    def test_local_kit_without_notes_still_returns_useful_sections(self):
        kit = build_local_content_kit("如何提高孩子的专注力", "", "zhihu", "checklist")
        self.assertEqual(kit["goal"], "checklist")
        self.assertEqual(len(kit["titles"]), 5)
        self.assertEqual(len(kit["outline"]), 3)
        self.assertIn("01 先给出使用场景", kit["draft_markdown"])
        self.assertIn("03 提醒最容易被忽略的一项", kit["draft_markdown"])
        self.assertNotIn("[待核实]", kit["draft_markdown"])
        self.assertGreaterEqual(len(kit["card_points"]), 3)

    def test_local_kit_single_note_uses_framework_not_losing_note(self):
        kit = build_local_content_kit("孩子背单词总记不住", "每天背20个，第二天只剩3个", "wechat", "tutorial")
        body = kit["draft_markdown"]
        self.assertEqual(body.count("每天背20个，第二天只剩3个"), 1)
        self.assertIn("02 拆成一个马上能做的小步骤", body)
        self.assertIn("03 复盘时只改一个变量", body)

    def test_title_subject_strips_interrogative_wrappers(self):
        kit = build_local_content_kit("如何提高孩子的专注力？", "", "wechat", "opinion")
        self.assertIn("「提高孩子的专注力」", kit["titles"][1])
        self.assertNotIn("如何提高孩子的专注力？：", kit["titles"][1])
        self.assertEqual(normalize_goal("清单盘点"), "checklist")
        self.assertEqual(normalize_goal("unknown"), "tutorial")

    def test_parse_notes_strips_bullets_and_splits_long_paragraph(self):
        notes = parse_notes("- 第一点\n2. 第二点\n\n• 第三点\n" + "这是一个很长的句子。" * 30)
        self.assertEqual(notes[:3], ["第一点", "第二点", "第三点"])
        self.assertLessEqual(len(notes), 8)
        self.assertTrue(all(len(item) <= 140 for item in notes))

    def test_enrich_kit_with_ai_draft_keeps_structure_and_updates_draft(self):
        kit = self.sample_kit()
        ai_text = "# AI 新标题\n\n第一段开头钩子。\n\n## 01 小节\n\n这是 AI 写的正文段落，超过八个字。\n\n- 第二段要点内容也足够长。"
        enriched = enrich_kit_with_ai_draft(kit, "AI 新标题", ai_text)
        self.assertTrue(enriched["used_ai"])
        self.assertEqual(enriched["draft_title"], "AI 新标题")
        self.assertEqual(enriched["titles"][0], "AI 新标题")
        self.assertEqual(enriched["draft_markdown"], ai_text)
        self.assertIn("第一段开头钩子。", enriched["hooks"][0])
        self.assertIn("这是 AI 写的正文段落，超过八个字", enriched["card_points"])


class VisualAssetUnitTests(unittest.TestCase):
    def draft(self):
        kit = build_local_content_kit(
            "刚工作怎么存下第一个 1 万块？",
            "工资到账先存 20%\n单独开一张不绑支付的储蓄卡\n记账只记大额支出\n每季度复盘利率",
            "xiaohongshu", "tutorial",
        )
        return {"id": 7, "title": kit["draft_title"], "body_markdown": kit["draft_markdown"],
                "sources": [{"url": "https://example.org/source"}]}, kit

    def test_visual_assets_return_cover_and_substantive_cards(self):
        draft, _ = self.draft()
        visuals = build_visual_assets(draft, "xiaohongshu", "forest")
        self.assertEqual(visuals["theme"], "forest")
        self.assertEqual(len(visuals["themes"]), 4)
        self.assertEqual((visuals["cover"]["width"], visuals["cover"]["height"]), (1080, 1440))
        self.assertTrue(visuals["cover"]["svg"].startswith("<svg"))
        self.assertGreaterEqual(len(visuals["cards"]), 3)
        self.assertEqual(visuals["svg_count"], 1 + len(visuals["cards"]))
        self.assertIn("<text", visuals["cards"][0]["svg"])
        # Unknown theme safely falls back rather than failing the whole kit.
        fallback = build_visual_assets(draft, "wechat", "does-not-exist")
        self.assertEqual(fallback["theme"], "forest")
        self.assertEqual((fallback["cover"]["width"], fallback["cover"]["height"]), (1080, 460))
        # User-provided titles must never break out of SVG attributes.
        nasty = dict(draft, title='x" onload="alert(1) <script>bad</script>')
        safe = build_visual_assets(nasty, "xiaohongshu", "forest")
        self.assertNotIn('onload="alert', safe["cover"]["svg"])
        self.assertIn("&quot;", safe["cover"]["svg"])
        self.assertNotIn("<script>", safe["cover"]["svg"])

    def test_asset_pack_is_valid_zip_with_copy_visuals_and_checklist(self):
        draft, kit = self.draft()
        variant = build_local_platform_variant(draft, "xiaohongshu")
        filename, payload = export_asset_pack(draft, "xiaohongshu", "ocean", variant_body=variant)
        self.assertEqual(filename, "mediaforge-xiaohongshu-7.zip")
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            self.assertIsNone(archive.testzip())
            names = archive.namelist()
            self.assertIn("README.txt", names)
            self.assertIn("01-文案-xiaohongshu.md", names)
            self.assertIn("01-文案-xiaohongshu.txt", names)
            self.assertIn("02-发布检查清单.md", names)
            self.assertIn("03-视觉图卡/封面.svg", names)
            self.assertIn("03-视觉图卡/图卡-01.svg", names)
            self.assertIn("metadata.json", names)
            metadata = json.loads(archive.read("metadata.json").decode("utf-8"))
            self.assertEqual(metadata["theme"], "ocean")
            self.assertEqual(metadata["platform"], "xiaohongshu")
            self.assertIn("https://example.org/source", metadata["sources"])
            self.assertIn("发布前检查清单", archive.read("02-发布检查清单.md").decode("utf-8"))
            self.assertNotIn("##", archive.read("01-文案-xiaohongshu.txt").decode("utf-8"))
        self.assertEqual(len(list_themes()), 4)


class QuickCreateAPITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class TestServer(ThreadingHTTPServer):
            daemon_threads = True
        cls.server = TestServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        self.db = Database(":memory:")
        self.server.service = IngestionService(self.db)

    def request_json(self, path, payload=None, method=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(self.base + path, data=data, method=method,
                      headers={"Content-Type": "application/json"} if data else {})
        with urlopen(req, timeout=5) as response:
            return response.status, json.loads(response.read().decode())

    def test_quick_create_local_saves_topic_draft_variant_visuals_and_pack(self):
        status, data = self.request_json("/api/quick-create", {
            "idea": "为什么孩子背单词总记不住？",
            "notes": "每天背20个，第二天只剩3个\n问题不在记忆力，而是没有复习节奏\n按 1/3/7 天回滚复习\n先测再背，只背不会的",
            "platform": "xiaohongshu", "goal": "tutorial", "tone": "温和但直接", "mode": "local",
        })
        self.assertEqual(status, 201)
        kit, draft, variant, topic = data["kit"], data["draft"], data["variant"], data["topic"]
        self.assertFalse(kit["used_ai"])
        self.assertEqual(draft["model"], "local-content-kit-v1")
        self.assertEqual(variant["model"], "local-adapter-v1")
        self.assertEqual(variant["platform"], "xiaohongshu")
        self.assertEqual(draft["topic_id"], topic["id"])
        self.assertTrue(topic["score_breakdown"].get("manual"))
        self.assertEqual(topic["evidence"][0]["source_name"], "我的灵感（手动输入）")
        self.assertIn("## 02 具体步骤", draft["body_markdown"])
        # Internal manual source must not leak into the visible source manager.
        with urlopen(self.base + "/api/sources", timeout=3) as response:
            sources = json.loads(response.read().decode())["sources"]
        self.assertFalse(any(source.get("kind") == "manual" for source in sources))
        status, topics_data = self.request_json("/api/topics")
        self.assertEqual(status, 200)
        self.assertTrue(any(item["id"] == topic["id"] for item in topics_data["topics"]))

        with urlopen(self.base + f"/api/drafts/{draft['id']}/visuals?platform=xiaohongshu&theme=ocean", timeout=3) as response:
            visuals = json.loads(response.read().decode())["visuals"]
        self.assertEqual(visuals["theme"], "ocean")
        self.assertGreaterEqual(len(visuals["cards"]), 3)
        self.assertEqual(visuals["cover"]["width"], 1080)

        with urlopen(self.base + f"/api/drafts/{draft['id']}/asset-pack?platform=xiaohongshu&theme=ocean", timeout=5) as response:
            self.assertIn("application/zip", response.headers.get("Content-Type", ""))
            self.assertIn("mediaforge-xiaohongshu-", response.headers.get("Content-Disposition", ""))
            payload = response.read()
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            self.assertIsNone(archive.testzip())
            self.assertIn("03-视觉图卡/封面.svg", archive.namelist())
            self.assertIn("02-发布检查清单.md", archive.namelist())

        status, bulk = self.request_json(f"/api/drafts/{draft['id']}/variants/bulk", {"mode": "local"})
        self.assertEqual(status, 201)
        self.assertEqual(len(bulk["variants"]), 7)
        self.assertEqual({item["platform"] for item in bulk["variants"]},
                         {"wechat", "xiaohongshu", "douyin", "weibo", "baijiahao", "zhihu", "toutiao"})
        for item in bulk["variants"]:
            self.assertTrue(item["body_markdown"].strip())

    def test_quick_create_from_existing_topic_reuses_evidence(self):
        source = self.db.add_source("教育观察", "https://example.org/feed.xml")
        self.db.update_profile({"niche": "教育", "keywords": ["背单词"]})
        self.db.save_items(source["id"], [{
            "title": "孩子背单词总忘怎么办", "url": "https://example.org/a",
            "canonical_url": "https://example.org/a",
            "summary": "间隔复习比一次背很多更有效。", "author": "编辑",
            "published_at": "2026-12-29T10:00:00Z", "fetched_at": "2026-12-29T10:05:00Z",
            "content_hash": "quick-topic-source",
        }])
        TopicEngine(self.db).generate()
        topic = self.db.list_topics()[0]
        status, data = self.request_json("/api/quick-create", {
            "topic_id": topic["id"], "platform": "wechat", "goal": "checklist", "mode": "local",
        })
        self.assertEqual(status, 201)
        self.assertEqual(data["topic"]["id"], topic["id"])
        self.assertIn("间隔复习比一次背很多更有效", "\n".join(data["kit"]["material"]))
        self.assertEqual(data["draft"]["topic_id"], topic["id"])

    def test_quick_create_validates_input_and_unconfigured_ai(self):
        with self.assertRaises(HTTPError) as empty:
            self.request_json("/api/quick-create", {"idea": "", "platform": "wechat", "mode": "local"})
        self.assertEqual(empty.exception.code, 400)
        self.assertIn("请先写一句", json.loads(empty.exception.read().decode())["error"])

        with patch("mediaforge.__main__.resolve_ai_config",
                   side_effect=AIProviderError("AI provider is not configured")):
            with self.assertRaises(HTTPError) as missing:
                self.request_json("/api/quick-create", {
                    "idea": "孩子背单词总记不住怎么办", "platform": "wechat", "mode": "ai",
                })
        self.assertEqual(missing.exception.code, 503)
        self.assertIn("not configured", json.loads(missing.exception.read().decode())["error"])
        # No topic or draft should be left behind by an unconfigured AI call.
        self.assertEqual(self.db.list_drafts(), [])
        self.assertEqual(self.db.list_topics(), [])

    def test_quick_create_ai_mode_stores_ai_draft_and_variant(self):
        class FakeAIHandler(BaseHTTPRequestHandler):
            calls = 0

            def do_POST(self):
                type(self).calls += 1
                length = int(self.headers.get("Content-Length", "0") or "0")
                if length:
                    self.rfile.read(length)
                if type(self).calls == 1:
                    content = "# 孩子背单词的三个关键习惯\n\n每天背很多不如按节奏复习。\n\n## 01 先测再背\n\n只背不会的词，减少无效重复。"
                else:
                    content = "封面标题：孩子背单词的三个关键习惯\n\n正文\n每天背很多不如按节奏复习。"
                body = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        ai_server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAIHandler)
        thread = threading.Thread(target=ai_server.serve_forever, daemon=True)
        thread.start()
        try:
            from mediaforge.ai import AIConfig
            cfg = AIConfig(
                base_url=f"http://127.0.0.1:{ai_server.server_port}/v1", model="fake-model",
                api_key="test-key", timeout=5, allow_local_http=True,
            )
            with patch("mediaforge.__main__.resolve_ai_config", return_value=cfg):
                status, data = self.request_json("/api/quick-create", {
                    "idea": "孩子背单词总记不住", "notes": "先测再背\n按节奏复习",
                    "platform": "xiaohongshu", "goal": "tutorial", "mode": "ai",
                })
            self.assertEqual(status, 201)
            self.assertTrue(data["kit"]["used_ai"])
            self.assertEqual(data["draft"]["title"], "孩子背单词的三个关键习惯")
            self.assertEqual(data["draft"]["model"], "fake-model")
            self.assertEqual(data["variant"]["model"], "fake-model")
            self.assertIn("只背不会的词", data["draft"]["body_markdown"])
            self.assertEqual(FakeAIHandler.calls, 2)
        finally:
            ai_server.shutdown()
            ai_server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
