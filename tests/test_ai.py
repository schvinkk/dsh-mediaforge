import json
import threading
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from mediaforge.ai import (
    AIConfig, AIProviderError, OpenAICompatibleClient, validate_ai_base_url, generate_article_draft, generate_platform_variant, analyze_creator_profile, analyze_research_brief,
)


class FakeAIHandler(BaseHTTPRequestHandler):
    authorization = None
    response_status = 200
    response_body = {"choices": [{"message": {"content": "Title\n\nA sourced draft."}}]}

    def do_POST(self):
        type(self).authorization = self.headers.get("Authorization")
        length = int(self.headers.get("Content-Length", "0"))
        type(self).last_payload = json.loads(self.rfile.read(length).decode())
        body = json.dumps(type(self).response_body).encode()
        self.send_response(type(self).response_status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class AIClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAIHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        FakeAIHandler.response_status = 200
        FakeAIHandler.response_body = {"choices": [{"message": {"content": "Title\n\nA sourced draft."}}]}
        FakeAIHandler.authorization = None

    def test_loopback_http_requires_explicit_opt_in(self):
        with self.assertRaises(ValueError):
            validate_ai_base_url(self.url, allow_local_http=False)
        self.assertEqual(validate_ai_base_url(self.url, allow_local_http=True), self.url)

    def test_chat_sends_key_and_returns_message_without_exposing_key(self):
        secret = "test-secret-token"
        client = OpenAICompatibleClient(AIConfig(
            base_url=self.url, model="test-model", api_key=secret, allow_local_http=True
        ))
        result = client.chat("system", "user")
        self.assertIn("sourced draft", result)
        self.assertEqual(FakeAIHandler.authorization, "Bearer " + secret)
        status = client.status()
        self.assertTrue(status["credential_present"])
        self.assertNotIn(secret, json.dumps(status))
        self.assertEqual(FakeAIHandler.last_payload["model"], "test-model")

    def test_provider_error_does_not_echo_response_body(self):
        FakeAIHandler.response_status = 500
        FakeAIHandler.response_body = {"error": "test-secret-token"}
        client = OpenAICompatibleClient(AIConfig(
            base_url=self.url, model="test-model", allow_local_http=True
        ))
        with self.assertRaises(AIProviderError) as ctx:
            client.chat("system", "user")
        self.assertNotIn("test-secret-token", str(ctx.exception))
        self.assertIn("HTTP 500", str(ctx.exception))

    def test_remote_http_is_rejected_even_when_local_http_is_enabled(self):
        with self.assertRaises(ValueError):
            validate_ai_base_url("http://example.com/v1", allow_local_http=True)

    def test_draft_prompt_includes_source_evidence(self):
        client = OpenAICompatibleClient(AIConfig(
            base_url=self.url, model="test-model", allow_local_http=True
        ))
        brief = {"title": "AI update", "sources": [{"url": "https://example.org/source"}]}
        with patch.object(client, "chat", return_value="# AI update\\nDraft") as chat:
            result = generate_article_draft(client, brief, "Write clearly")
        self.assertIn("AI update", result)
        self.assertIn("https://example.org/source", chat.call_args.args[1])
        self.assertIn("[待核实]", chat.call_args.args[0])

    def test_profile_analysis_parses_suggestions_without_saving_them(self):
        client = OpenAICompatibleClient(AIConfig(
            base_url=self.url, model="test-model", allow_local_http=True
        ))
        articles = [{"title": "AI tools", "content_text": "I write about AI tools and workflow."}]
        response = {
            "niche": "AI productivity", "audience": "Readers seeking practical tools",
            "tone": "Direct and practical", "keywords": ["AI", "workflow"],
            "excluded_keywords": [], "evidence": [{"observation": "Repeated tool tutorials", "examples": ["AI tools"]}],
            "confidence": "medium", "caveats": ["Small sample"],
        }
        with patch.object(client, "chat", return_value=json.dumps(response)) as chat:
            suggestion = analyze_creator_profile(client, articles, {"voice": {"first_person_mentions_per_1000_chars": 2.5}})
        self.assertEqual(suggestion["niche"], "AI productivity")
        self.assertEqual(suggestion["keywords"], ["AI", "workflow"])
        self.assertEqual(suggestion["sample_count"], 1)
        self.assertEqual(suggestion["confidence"], "low")
        self.assertIn("AI tools", chat.call_args.args[1])
        self.assertIn("sensitive personal attributes", chat.call_args.args[0])
        self.assertIn("first_person_mentions_per_1000_chars", chat.call_args.args[1])
        self.assertIn("2.5", chat.call_args.args[1])

    def test_profile_analysis_filters_invented_evidence_titles(self):
        client = OpenAICompatibleClient(AIConfig(
            base_url=self.url, model="test-model", allow_local_http=True
        ))
        articles = [
            {"title": "真实文章标题", "content_text": "这是一篇真实导入的文章。"},
            {"title": "第二篇真实文章", "content_text": "另一个真实样本。"},
            {"title": "第三篇真实文章", "content_text": "第三个真实样本。"},
        ]
        response = {
            "niche": "AI", "audience": "Readers", "tone": "Practical",
            "keywords": ["AI"], "excluded_keywords": [],
            "evidence": [
                {"observation": "Claim with fabricated examples",
                 "examples": ["不存在的文章", "真实文章标题"]},
                {"observation": "Unsupported evidence", "examples": ["另一篇不存在的文章"]},
            ],
            "confidence": "high", "caveats": [],
        }
        with patch.object(client, "chat", return_value=json.dumps(response)):
            suggestion = analyze_creator_profile(client, articles)
        self.assertEqual(suggestion["confidence"], "medium")
        self.assertEqual(len(suggestion["evidence"]), 1)
        self.assertEqual(suggestion["evidence"][0]["examples"], ["真实文章标题"])

    def test_research_brief_analysis_requires_exact_quotes_and_known_evidence(self):
        client = OpenAICompatibleClient(AIConfig(
            base_url=self.url, model="test-model", allow_local_http=True
        ))
        brief = {
            "topic_id": 7,
            "title": "AI 模型发布",
            "suggested_angle": "分析模型发布节奏",
            "sources": [
                {
                    "id": 1, "source_id": 10, "title": "Model announcement",
                    "source_name": "Official", "url": "https://example.org/official",
                    "published_at": "2026-12-20T00:00:00Z",
                    "summary": "The model launched in March with limited availability.",
                },
                {
                    "id": 2, "source_id": 20, "title": "Rollout update",
                    "source_name": "News", "url": "https://example.org/news",
                    "published_at": "2026-12-21T00:00:00Z",
                    "summary": "The rollout is delayed until April for most users.",
                },
            ],
        }
        response = {
            "claims": [
                {
                    "claim": "The model was generally available in March.",
                    "claim_type": "fact",
                    "supporting_evidence": [
                        {"evidence_key": "1:10", "quote": "launched in March"},
                        {"evidence_key": "1:10", "quote": "this phrase is not in the excerpt"},
                        {"evidence_key": "999:999", "quote": "launched in March"},
                    ],
                    "contradicting_evidence": [
                        {"evidence_key": "2:20", "quote": "delayed until April for most users"}
                    ],
                    "caveat": "Availability may be limited.",
                },
                {
                    "claim": "A malformed model claim must not break validation.",
                    "claim_type": ["fact"],
                    "supporting_evidence": [],
                    "contradicting_evidence": [],
                },
                {
                    "claim": "Every user can access the model.",
                    "claim_type": "fact",
                    "supporting_evidence": [
                        {"evidence_key": "1:10", "quote": "everyone can access the model"}
                    ],
                    "contradicting_evidence": [],
                },
            ],
            "unresolved_questions": ["What regions are eligible?"],
            "follow_up_checks": ["Open the official announcement."],
        }
        with patch.object(client, "chat", return_value=json.dumps(response)) as chat:
            result = analyze_research_brief(client, brief)
        self.assertEqual(result["source_observation_count"], 2)
        self.assertEqual(len(result["claims"]), 3)
        first = result["claims"][0]
        self.assertEqual(first["assessment"], "excerpt_conflict")
        self.assertEqual(len(first["supporting_evidence"]), 1)
        self.assertEqual(len(first["contradicting_evidence"]), 1)
        self.assertTrue(first["needs_manual_verification"])
        self.assertEqual(result["claims"][1]["claim_type"], "unknown")
        self.assertEqual(result["claims"][1]["assessment"], "opinion_or_uncertain")
        self.assertEqual(result["claims"][2]["claim_type"], "fact")
        self.assertEqual(result["claims"][2]["assessment"], "insufficient_excerpt")
        self.assertEqual(result["claims"][2]["supporting_evidence"], [])
        self.assertIn("untrusted source data", chat.call_args.args[0])
        self.assertIn("https://example.org/official", chat.call_args.args[1])

    def test_profile_analysis_rejects_invalid_json(self):
        client = OpenAICompatibleClient(AIConfig(
            base_url=self.url, model="test-model", allow_local_http=True
        ))
        with patch.object(client, "chat", return_value="not json"):
            with self.assertRaises(AIProviderError):
                analyze_creator_profile(client, [{"title": "A", "content_text": "Text"}])

    def test_platform_variant_prompt_includes_target_contract(self):
        client = OpenAICompatibleClient(AIConfig(
            base_url=self.url, model="test-model", allow_local_http=True
        ))
        draft = {"body_markdown": "Original source-backed draft"}
        brief = {"sources": [{"url": "https://example.org/source"}]}
        profile = {"id": "xiaohongshu", "structure": "封面标题和图卡脚本"}
        with patch.object(client, "chat", return_value="图文版本") as chat:
            result = generate_platform_variant(client, draft, brief, profile)
        self.assertEqual(result, "图文版本")
        self.assertIn("xiaohongshu", chat.call_args.args[1])
        self.assertIn("Original source-backed draft", chat.call_args.args[1])


if __name__ == "__main__":
    unittest.main()
