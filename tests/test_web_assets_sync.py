"""前端静态资源单一源码与镜像一致性测试（P0-A）。

根目录 ``web/`` 是唯一源码，``mediaforge/web/`` 是单向生成镜像；两份必须逐字节一致，
且 provenance 水印与元数据不得在同步中丢失。
"""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
PKG_WEB = ROOT / "mediaforge" / "web"
ASSETS = ("index.html", "app.js", "style.css")


class WebAssetMirrorTests(unittest.TestCase):
    def test_assets_are_byte_identical(self):
        for name in ASSETS:
            self.assertEqual(
                (WEB / name).read_bytes(),
                (PKG_WEB / name).read_bytes(),
                f"{name} 两份镜像不一致；请修改 web/ 后运行 scripts/sync_web_assets.py",
            )

    def test_sync_check_exit_code_is_zero(self):
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "sync_web_assets.py"), "--check"],
            capture_output=True, text=True, cwd=str(ROOT),
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_provenance_metadata_and_footer_preserved(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn("SCHVINKK-ZFLUENTK-PROVENANCE", html)
        self.assertIn('data-provenance="SZ-MEDIAFORGE"', html)
        self.assertIn("Schvinkk · ZFluentK", html)
        self.assertIn("github.com/schvinkk/dsh-mediaforge", html)

    def test_assets_use_relative_references(self):
        html = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn('<base href="./">', html)
        # 样式/脚本必须走相对路径，不能写死本机绝对地址。
        self.assertIn('href="style.css"', html)
        self.assertIn('src="app.js"', html)

    def test_no_hardcoded_localhost_asset_urls(self):
        # 实际资源引用（script/link/img）不能指向本机绝对地址；帮助文案里的举例不算。
        for name in ASSETS:
            text = (WEB / name).read_text(encoding="utf-8")
            for tag in ('src="http://', "src='http://", 'href="http://', "href='http://"):
                self.assertNotIn(tag, text, f"{name} 存在指向 http 的绝对资源引用")
        appjs = (WEB / "app.js").read_text(encoding="utf-8")
        # 前端请求一律走相对路径 /api/...，不得写死本机回环地址。
        self.assertNotIn('"http://127.0.0.1:', appjs)
        self.assertNotIn("'http://127.0.0.1:", appjs)

    def test_mirror_directory_contains_all_assets(self):
        for name in ASSETS:
            self.assertTrue((PKG_WEB / name).is_file(), f"镜像缺少 {name}")


if __name__ == "__main__":
    unittest.main()
