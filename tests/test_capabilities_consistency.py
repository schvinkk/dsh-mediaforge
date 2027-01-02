"""能力清单四方对齐一致性测试（P0-C）。

对齐四方：
- ``mediaforge/capabilities.json``（机读产物）
- ``mediaforge/feature_status.py``（登记处）
- ``mediaforge/integrations.py``（平台连接器目录）
- ``dsh-plugin/index.js``（DSH 工具）与 ``mediaforge/mcp_server.py``（MCP 工具）

并校验：能力状态不夸大、人读文档 ``docs/FEATURE_STATUS.md`` 覆盖全部条目、
``GET /api/capabilities`` 返回与登记处一致的数据。
"""
from __future__ import annotations

import json
import re
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import urlopen

from mediaforge import feature_status
from mediaforge.__main__ import Handler
from mediaforge.integrations import PLATFORM_INTEGRATIONS

ROOT = Path(__file__).resolve().parent.parent
CAPABILITIES_JSON = ROOT / "mediaforge" / "capabilities.json"
FEATURE_MD = ROOT / "docs" / "FEATURE_STATUS.md"
DSH_JS = ROOT / "dsh-plugin" / "index.js"
MCP_SRC = ROOT / "mediaforge" / "mcp_server.py"


def _registry() -> dict:
    return feature_status.build_capabilities()


def _registry_index() -> dict[str, dict]:
    return {e["capability_id"]: e for e in _registry()["entries"]}


def _dsh_tools_from_source() -> set[str]:
    text = DSH_JS.read_text(encoding="utf-8")
    return set(re.findall(r'name:\s*"(mediaforge_[a-z_]+)"', text))


def _mcp_tools_from_source() -> set[str]:
    text = MCP_SRC.read_text(encoding="utf-8")
    return set(re.findall(r"@server\.tool\(\)\s*\n\s*def (\w+)\(", text))


class CapabilityConsistencyTests(unittest.TestCase):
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

    def test_capabilities_json_matches_registry(self):
        data = json.loads(CAPABILITIES_JSON.read_text(encoding="utf-8"))
        self.assertEqual(data, _registry())

    def test_capability_ids_are_unique(self):
        ids = [e["capability_id"] for e in _registry()["entries"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_all_statuses_belong_to_vocabulary(self):
        for entry in _registry()["entries"]:
            self.assertIn(entry["status"], feature_status.KNOWN_STATUSES, entry["capability_id"])

    def test_every_integration_platform_is_listed(self):
        index = _registry_index()
        for integration in PLATFORM_INTEGRATIONS:
            capability_id = f"connector:{integration['id']}"
            self.assertIn(capability_id, index, f"缺少连接器能力 {capability_id}")

    def test_unimplemented_connectors_are_not_exaggerated(self):
        index = _registry_index()
        for integration in PLATFORM_INTEGRATIONS:
            entry = index[f"connector:{integration['id']}"]
            if integration["connector_status"] == "not_implemented":
                self.assertEqual(
                    entry["status"], feature_status.STATUS_PLANNED,
                    f"{integration['id']} 未实现，不能登记为已实现/已验证",
                )
            else:
                # 已落地连接器未用真实账号验收，不得标成已自动化验证。
                self.assertIn(
                    entry["status"],
                    {feature_status.STATUS_NEEDS_CREDENTIALS, feature_status.STATUS_IMPLEMENTED},
                    f"{integration['id']} 连接器状态夸大",
                )

    def test_every_dsh_tool_is_listed_without_excess(self):
        index = _registry_index()
        dsh_tools = _dsh_tools_from_source()
        self.assertTrue(dsh_tools, "未从 DSH 插件解析到工具")
        for tool in dsh_tools:
            self.assertIn(f"dsh:{tool}", index, f"缺少 DSH 工具能力 dsh:{tool}")
        registered_dsh = {k.removeprefix("dsh:") for k in index if k.startswith("dsh:")}
        self.assertEqual(registered_dsh, dsh_tools)

    def test_every_mcp_tool_is_listed_without_excess(self):
        index = _registry_index()
        mcp_tools = _mcp_tools_from_source()
        self.assertTrue(mcp_tools, "未从 MCP 服务解析到工具")
        for tool in mcp_tools:
            self.assertIn(f"mcp:{tool}", index, f"缺少 MCP 工具能力 mcp:{tool}")
        registered_mcp = {k.removeprefix("mcp:") for k in index if k.startswith("mcp:")}
        self.assertEqual(registered_mcp, mcp_tools)

    def test_featur_status_doc_covers_every_id(self):
        doc = FEATURE_MD.read_text(encoding="utf-8")
        for entry in _registry()["entries"]:
            self.assertIn(entry["capability_id"], doc, f"文档缺少 {entry['capability_id']}")

    def test_api_capabilities_returns_registry(self):
        with urlopen(self.base + "/api/capabilities", timeout=5) as response:
            self.assertEqual(response.status, 200)
            data = json.loads(response.read().decode("utf-8"))
        self.assertEqual(data, _registry())

    def test_adaptation_and_connector_are_distinct(self):
        index = _registry_index()
        for integration in PLATFORM_INTEGRATIONS:
            self.assertIn(f"adaptation:{integration['id']}", index)
            self.assertIn(f"connector:{integration['id']}", index)


if __name__ == "__main__":
    unittest.main()
