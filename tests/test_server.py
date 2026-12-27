import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import urlopen

from mediaforge.__main__ import Handler


class ServerSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_health_endpoint(self):
        with urlopen(self.base + "/api/health", timeout=3) as response:
            self.assertEqual(response.status, 200)
            data = json.loads(response.read().decode("utf-8"))
        self.assertTrue(data["ok"])
        self.assertEqual(data["name"], "DSH MediaForge")
        self.assertIn("stage", data)

    def test_workspace_is_served(self):
        with urlopen(self.base + "/", timeout=3) as response:
            body = response.read().decode("utf-8")
        self.assertIn("小K自媒体工坊", body)
        self.assertIn("热点雷达", body)
        self.assertIn('data-view="overview"', body)
        self.assertIn('data-view="calendar"', body)


if __name__ == "__main__":
    unittest.main()
