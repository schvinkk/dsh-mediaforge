import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from mediaforge.ai import (
    AIConfig, AIProviderError, OpenAICompatibleClient, validate_ai_base_url,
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


if __name__ == "__main__":
    unittest.main()
