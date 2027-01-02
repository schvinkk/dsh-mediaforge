"""许可一致性测试（P0-B）。

现行许可是自定义非商业许可（SPDX LicenseRef-*），不是 MIT。测试守住：
- 包元数据声明 LicenseRef，LICENSE 含非商业条款；
- CI 不再硬编码 MIT 断言；
- 文档不把本项目原始代码说成 MIT（第三方依赖自身的 MIT 署名保留，不算违规）。
"""
from __future__ import annotations

import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class LicenseContractTests(unittest.TestCase):
    def test_pyproject_license_is_licenseref(self):
        metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        license_id = str(metadata["license"])
        self.assertTrue(license_id.startswith("LicenseRef-"))
        self.assertNotEqual(license_id, "MIT")
        self.assertIn("NonCommercial", license_id)

    def test_license_file_contains_noncommercial_clauses(self):
        text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("LicenseRef-Schvinkk-ZFluentK-NonCommercial-1.0", text)
        for clause in ("非商业", "禁止", "商业", "Schvinkk · ZFluentK"):
            self.assertIn(clause, text)

    def test_ci_does_not_hardcode_mit(self):
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertNotIn('metadata["license"] == "MIT"', ci)
        self.assertNotIn('license == "MIT"', ci)

    def test_core_docs_do_not_claim_mit_for_original_code(self):
        for rel in ("README.md", "docs/ROADMAP.md", "docs/ARCHITECTURE.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotIn("MIT license for original code", text, rel)
            self.assertNotIn("MIT License", text, rel)

    def test_license_body_keeps_provenance_and_noncommercial(self):
        text = (ROOT / "LICENSE").read_text(encoding="utf-8")
        # 既有条款实质内容不允许被改成宽松许可。
        self.assertIn("保留所有权利", text)
        self.assertIn("商业使用", text)
        self.assertIn("schvinkk@qq.com", text)

    def test_capabilities_json_does_not_name_mit(self):
        import json
        data = json.loads((ROOT / "mediaforge" / "capabilities.json").read_text(encoding="utf-8"))
        for entry in data["entries"]:
            self.assertNotIn("MIT", entry.get("name", ""))


if __name__ == "__main__":
    unittest.main()
