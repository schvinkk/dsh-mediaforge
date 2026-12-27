"""Contract tests that keep the hosted Supabase Edge Function in parity with the local workbench.

Two layers:
1. Static parity checks (always run): shared catalogs, publishing checklists, capability lists and
   the mirrored web assets must stay identical between the local Python backend and the hosted
   TypeScript Edge Function.
2. End-to-end contract harness (runs when Node.js >= 22.6 is available): drives the real Edge
   handler against an in-memory PostgREST / ai-auth / AI gateway stub. Skips cleanly on older Node.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

from mediaforge import publishing
from mediaforge.catalog import SOURCE_TEMPLATES
from mediaforge.platforms import PLATFORM_PROFILES

ROOT = Path(__file__).resolve().parent.parent
EDGE = ROOT / "supabase" / "functions" / "mediaforge-api" / "index.ts"
HARNESS = ROOT / "tests" / "hosted_edge_harness.mjs"


def _edge_text() -> str:
    return EDGE.read_text(encoding="utf-8")


def _node_binary() -> str | None:
    node = shutil.which("node")
    if not node:
        return None
    try:
        result = subprocess.run([node, "-v"], capture_output=True, text=True, timeout=10)
    except Exception:
        return None
    match = re.match(r"v(\d+)\.(\d+)", result.stdout.strip())
    if not match:
        return None
    major, minor = int(match.group(1)), int(match.group(2))
    if major > 22 or (major == 22 and minor >= 6):
        return node
    return None


class HostedEdgeStaticParityTests(unittest.TestCase):
    def test_source_templates_match_local_catalog(self):
        edge = _edge_text()
        pattern = re.compile(
            r'\{id:"([^"]+)",name:"([^"]+)",url:"([^"]+)",category:"([^"]+)",desc:"([^"]+)"\}'
        )
        hosted = [
            {"id": m[0], "name": m[1], "url": m[2], "category": m[3], "desc": m[4]}
            for m in pattern.findall(edge)
        ]
        self.assertEqual(hosted, SOURCE_TEMPLATES)

    def test_checklist_common_steps_match_local(self):
        edge = _edge_text()
        block = edge.split("const CHECKLIST_COMMON_STEPS = [", 1)[1].split("];", 1)[0]
        hosted_steps = re.findall(r'"([^"]+)"', block)
        self.assertEqual(hosted_steps, publishing.COMMON_STEPS)

    def test_checklist_platform_steps_match_local(self):
        edge = _edge_text()
        block = edge.split("const CHECKLIST_PLATFORM: Record<string,{label:string;steps:string[]}> = {", 1)[1]
        block = block.split("\n};", 1)[0]
        entries = re.findall(r'(\w+):\{label:"([^"]+)",steps:\[(.*?)\]\}', block, flags=re.S)
        hosted_platforms = {}
        for platform, label, steps in entries:
            hosted_platforms[platform] = (label, re.findall(r'"([^"]+)"', steps))
        self.assertEqual(set(hosted_platforms), set(publishing.PLATFORM_STEPS))
        for platform, (label, steps) in hosted_platforms.items():
            self.assertEqual(label, PLATFORM_PROFILES[platform]["label"], platform)
            self.assertEqual(steps, publishing.PLATFORM_STEPS[platform], platform)

    def test_capability_lists_feature_parity(self):
        edge = _edge_text()
        hosted_match = re.search(r'capabilities:\[([^\]]+)\]', edge)
        self.assertIsNotNone(hosted_match)
        hosted = re.findall(r'"([^"]+)"', hosted_match.group(1))
        local_source = (ROOT / "mediaforge" / "__main__.py").read_text(encoding="utf-8")
        local_match = re.search(r'"capabilities": \[([^\]]+)\]', local_source)
        self.assertIsNotNone(local_match)
        local = re.findall(r'"([^"]+)"', local_match.group(1))
        self.assertEqual(len(hosted), len(set(hosted)))
        self.assertEqual(len(local), len(set(local)))
        normalize = {"sqlite_persistence": "supabase_persistence", "openai_compatible_ai": "free_ai_gateway"}
        normalized_local = [normalize.get(item, item) for item in local]
        self.assertEqual(hosted, normalized_local)

    def test_hosted_routes_and_export_contracts_present(self):
        edge = _edge_text()
        for needle in (
            'route==="/api/overview"',
            'route==="/api/sources/templates"',
            'route==="/api/calendar/upcoming"',
            'route==="/api/backup"',
            'route==="/api/items"',
            'composeMatch=route.match(/^\\/api\\/drafts\\/([^/]+)\\/compose$/)',
            'itemTopicMatch=route.match(/^\\/api\\/items\\/([^/]+)\\/topic$/)',
            'route.startsWith("/api/draft-variants/")&&route.endsWith("/export")',
            'buildChecklistMarkdown(platform)',
            'renderWechatHtml(',
            'version:"0.4.1"',
        ):
            self.assertIn(needle, edge)
        self.assertNotIn('if(route==="/api/items")return json({items:[],count:0}', edge)
        self.assertNotIn('if(route==="/api/items?")', edge)

    def test_web_assets_mirrored_and_download_interceptor_present(self):
        for name in ("index.html", "app.js", "style.css"):
            self.assertEqual(
                (ROOT / "web" / name).read_bytes(),
                (ROOT / "mediaforge" / "web" / name).read_bytes(),
                f"{name} differs between web/ and mediaforge/web/",
            )
        app_js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn('document.addEventListener("click", (event) => {', app_js)
        self.assertIn("const key = siteAccountKey() || hostAccountKey;", app_js)
        self.assertIn('linkUrl.pathname.startsWith("/mediaforge/api/")', app_js)


class HostedEdgeContractHarnessTests(unittest.TestCase):
    def test_node_contract_harness(self):
        node = _node_binary()
        if node is None:
            self.skipTest("Node.js >= 22.6 is required to execute the TypeScript Edge Function harness")
        result = subprocess.run(
            [node, str(HARNESS)], cwd=str(ROOT), capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(
            result.returncode, 0,
            f"Hosted Edge harness failed:\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
        )
        self.assertIn("hosted Edge contract checks passed", result.stdout)


if __name__ == "__main__":
    unittest.main()