"""静态 JSON 产物导出测试：平台规则清单与发布状态清单。

保证两份产物都从领域层单一真相生成、``--check`` 能发现篡改，且不可信平台
不被塞入未核实的上限。
"""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RULES_JSON = REPO_ROOT / "mediaforge" / "platform_rules.json"
STATES_JSON = REPO_ROOT / "mediaforge" / "publish_states.json"
EXPORT_SCRIPT = REPO_ROOT / "scripts" / "export_capabilities.py"

sys.path.insert(0, str(REPO_ROOT))

from mediaforge import publish_state  # noqa: E402
from mediaforge.platform_rules import PLATFORM_RULES  # noqa: E402


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


class PlatformRulesJsonTests(unittest.TestCase):
    def setUp(self):
        self.data = _load(RULES_JSON)

    def test_schema_and_platform_count(self):
        self.assertEqual(self.data["schema_version"], "1.0")
        self.assertEqual(len(self.data["platforms"]), 7)
        self.assertEqual({p["id"] for p in self.data["platforms"]}, set(PLATFORM_RULES))

    def test_trusted_platforms_exactly_two(self):
        trusted = {p["id"] for p in self.data["platforms"] if p["trusted"]}
        self.assertEqual(trusted, {"wechat", "douyin"})
        for p in self.data["platforms"]:
            if p["trusted"]:
                self.assertFalse(p["needs_verification"])
                self.assertTrue(p["source_url"].startswith("http"))
            else:
                # 未核实平台必须原样标记待复核，不许为凑数写入上限。
                self.assertFalse(p["trusted"])
                self.assertTrue(p["needs_verification"])
                self.assertIsNone(p["source_url"])
                c = p["constraints"]
                self.assertIsNone(c["title_max_chars"])
                self.assertIsNone(c["body_max_chars"])
                self.assertIsNone(c["images_max_count"])

    def test_trusted_constraints_match_source_truth(self):
        by_id = {p["id"]: p for p in self.data["platforms"]}
        wechat = by_id["wechat"]
        self.assertEqual(wechat["constraints"]["title_max_chars"], 32)
        self.assertEqual(wechat["constraints"]["body_max_chars"], 20000)
        douyin = by_id["douyin"]
        self.assertEqual(douyin["constraints"]["images_max_count"], 30)
        self.assertEqual(douyin["constraints"]["images_max_bytes"], 20 * 1024 * 1024)

    def test_generated_from_platform_rules_truth(self):
        # 与领域层逐条对齐，避免产物与真相漂移。
        for p in self.data["platforms"]:
            truth = PLATFORM_RULES[p["id"]]
            self.assertEqual(p["trusted"], truth["trusted"])
            self.assertEqual(p["needs_verification"], truth["needs_verification"])
            self.assertEqual(p["source_url"], truth["source_url"])


class PublishStatesJsonTests(unittest.TestCase):
    def setUp(self):
        self.data = _load(STATES_JSON)

    def test_schema_and_state_count(self):
        self.assertEqual(self.data["schema_version"], "1.0")
        self.assertEqual(len(self.data["states"]), 7)
        self.assertEqual({s["id"] for s in self.data["states"]}, set(publish_state.ALL_STATES))

    def test_unknown_outcome_not_retryable(self):
        by_id = {s["id"]: s for s in self.data["states"]}
        unknown = by_id["unknown_outcome"]
        self.assertFalse(unknown["retry_allowed"])
        self.assertFalse(unknown["terminal"])
        self.assertIn("核对", self.data["unknown_outcome_note"])

    def test_terminal_state_matches_machine(self):
        terminals = {s["id"] for s in self.data["states"] if s["terminal"]}
        self.assertEqual(terminals, {"published"})
        for s in self.data["states"]:
            self.assertEqual(s["terminal"], publish_state.is_terminal(s["id"]))
            self.assertEqual(s["retry_allowed"],
                             publish_state.can_transition(s["id"], publish_state.SUBMITTED))

    def test_state_labels_present(self):
        for s in self.data["states"]:
            self.assertTrue(s["label"])
            self.assertTrue(s["note"])


class ExportCheckTests(unittest.TestCase):
    def _run_check(self) -> int:
        result = subprocess.run(
            [sys.executable, str(EXPORT_SCRIPT), "--check"],
            capture_output=True, text=True, cwd=str(REPO_ROOT),
        )
        return result.returncode

    def test_check_passes_on_clean_tree(self):
        self.assertEqual(self._run_check(), 0)

    def test_check_fails_when_product_tampered(self):
        original = RULES_JSON.read_text(encoding="utf-8")
        try:
            tampered = json.loads(original)
            tampered["platforms"][0]["trusted"] = True
            RULES_JSON.write_text(json.dumps(tampered, ensure_ascii=False), encoding="utf-8")
            self.assertNotEqual(self._run_check(), 0)
        finally:
            RULES_JSON.write_text(original, encoding="utf-8")
        self.assertEqual(self._run_check(), 0)


if __name__ == "__main__":
    unittest.main()
