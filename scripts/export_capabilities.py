"""把 ``mediaforge.feature_status`` 的能力清单导出为机读 JSON 与人读 Markdown。

同时从领域层单一真相导出两份静态 JSON 产物，供不跑 Python 的环境（网站
Cloudflare Worker、Supabase Edge）直接按 commit pin 拉取：

- ``mediaforge/platform_rules.json``：平台规则可信度与约束（源自 ``platform_rules.py``）；
- ``mediaforge/publish_states.json``：发布状态机清单（源自 ``publish_state.py``）。

产物：
- ``mediaforge/capabilities.json``：机读，供嵌入网站板块消费；
- ``docs/FEATURE_STATUS.md``：人读说明，关键字段与 JSON 对齐。

用法：
    python scripts/export_capabilities.py            # 写出 JSON + Markdown
    python scripts/export_capabilities.py --check   # 只校验产物与登记处一致（CI 用）
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
JSON_OUTPUT = REPO_ROOT / "mediaforge" / "capabilities.json"
MD_OUTPUT = REPO_ROOT / "docs" / "FEATURE_STATUS.md"
RULES_OUTPUT = REPO_ROOT / "mediaforge" / "platform_rules.json"
STATES_OUTPUT = REPO_ROOT / "mediaforge" / "publish_states.json"

sys.path.insert(0, str(REPO_ROOT))

from mediaforge.feature_status import build_capabilities  # noqa: E402
from mediaforge.platform_rules import PLATFORM_RULES, RULES_VERIFIED_DATE  # noqa: E402
from mediaforge import publish_state  # noqa: E402

STATUS_LABELS = {
    "automated_verified": "已自动化验证",
    "implemented": "已实现",
    "needs_real_credentials": "需真实凭据",
    "planned": "仅计划",
}

KIND_LABELS = {
    "platform_adaptation": "平台内容适配",
    "platform_connector": "平台连接器",
    "dsh_tool": "DSH 插件工具",
    "mcp_tool": "MCP 工具",
    "core_feature": "核心工作流",
}


def _payload() -> dict:
    return build_capabilities()


def _rules_payload() -> dict:
    """从 ``PLATFORM_RULES`` 直接生成平台规则静态清单；不手写第二份真相。"""
    platforms = []
    for rule in PLATFORM_RULES.values():
        constraints = rule["constraints"]
        images = constraints["images"]
        platforms.append({
            "id": rule["platform_id"],
            "label": rule["label"],
            "trusted": bool(rule["trusted"]),
            "needs_verification": bool(rule["needs_verification"]),
            "source_url": rule["source_url"],
            "verified_date": rule["verified_date"],
            "account_types": list(rule["account_types"]),
            "notes": rule["notes"],
            "constraints": {
                "title_max_chars": constraints["title"]["max_chars"],
                "title_min_chars": constraints["title"]["min_chars"],
                "body_max_chars": constraints["body"]["max_chars"],
                "body_min_chars": constraints["body"]["min_chars"],
                "images_max_count": images["max_count"],
                "images_max_width": images["max_width"],
                "images_max_height": images["max_height"],
                "images_max_bytes": images["max_bytes"],
                "images_allowed_formats": list(images["allowed_formats"]),
                "hashtags_max_count": constraints["hashtags"]["max_count"],
                "external_links_allowed": constraints["external_links"]["allowed"],
                "external_links_note": constraints["external_links"]["note"],
            },
            "ai_labeling_note": rule.get("ai_labeling", {}).get("note", ""),
        })
    return {
        "schema_version": "1.0",
        "verified_date": RULES_VERIFIED_DATE,
        "platforms": platforms,
    }


def _states_payload() -> dict:
    """从 ``publish_state`` 状态机生成发布状态静态清单，七状态一条不漏。"""
    states = []
    for state_id in publish_state.ALL_STATES:
        states.append({
            "id": state_id,
            "label": publish_state.describe(state_id),
            "terminal": publish_state.is_terminal(state_id),
            # 是否可直接回到提交态：由真实迁移表判定；unknown_outcome 必然为 False。
            "retry_allowed": publish_state.can_transition(state_id, publish_state.SUBMITTED),
            "note": publish_state.describe(state_id),
        })
    return {
        "schema_version": "1.0",
        "states": states,
        "unknown_outcome_note": "去平台核对后再决定，不要重复提交",
    }


def _json_text(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def _md_text(payload: dict) -> str:
    lines: list[str] = []
    lines.append("# 能力清单（Feature Status）")
    lines.append("")
    lines.append("> 本文件与 `mediaforge/capabilities.json`、`GET /api/capabilities` 由同一登记处")
    lines.append("> `mediaforge/feature_status.py` 生成。状态含义：")
    lines.append("")
    for key in ("automated_verified", "implemented", "needs_real_credentials", "planned"):
        lines.append(f"> - **{STATUS_LABELS[key]}**（`{key}`）")
    lines.append("")
    lines.append(f"- 清单生成基准日期：{payload['verification_date']}")
    lines.append(f"- 能力条目总数：{len(payload['entries'])}")
    lines.append("")
    lines.append("## 能力分级原则")
    lines.append("")
    lines.append("- **内容适配 / 人工发布 / 官方账号连接 / 自动发布与数据读取** 是四种不同能力，分别登记，不互相替代。")
    lines.append("- 连接器代码已存在但未用真实平台账号验收的，状态为 **需真实凭据**，不得宣传为“已打通 / 可自动发布”。")
    lines.append("- 仅计划表示仓库内没有可用实现；Mock 或契约测试不能代替真实环境验收。")
    lines.append("- 热点雷达为 RSS/Atom 与公开源聚合，不是各平台实时热榜；选题规则打分不是流量预测。")
    lines.append("")

    by_kind: dict[str, list[dict]] = {}
    for entry in payload["entries"]:
        by_kind.setdefault(entry["kind"], []).append(entry)

    for kind in ("core_feature", "platform_adaptation", "platform_connector", "dsh_tool", "mcp_tool"):
        entries = by_kind.get(kind, [])
        if not entries:
            continue
        lines.append(f"## {KIND_LABELS[kind]}（{len(entries)}）")
        lines.append("")
        lines.append("| capability_id | 名称 | 代码入口 | 形态 | 状态 | 必需条件/权限 | 已知限制 | 对应测试 |")
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for e in entries:
            row = [
                e["capability_id"],
                e["name"],
                e["code_entry"],
                ", ".join(e["shapes"]),
                f"{STATUS_LABELS[e['status']]} (`{e['status']}`)",
                ", ".join(e["requires"]) or "—",
                "<br>".join(e["limitations"]) or "—",
                ", ".join(e["tests"]) or "—",
            ]
            lines.append("| " + " | ".join(cell.replace("|", "\\|").replace("\n", " ") for cell in row) + " |")
        lines.append("")

    lines.append("## 未覆盖 / 受限项")
    lines.append("")
    lines.append("- 真实平台账号授权、实际发布结果、审核状态与线上数据读取，均未在本仓库内用真实凭据验收。")
    lines.append("- 托管 Edge Function 与本地 Python 服务能力存在差异，详见 README 边界说明。")
    lines.append("- 本清单随代码更新；新增平台、DSH 工具或 MCP 工具必须同步登记并通过一致性测试。")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    payload = _payload()
    rules_payload = _rules_payload()
    states_payload = _states_payload()
    json_text = _json_text(payload)
    rules_text = _json_text(rules_payload)
    states_text = _json_text(states_payload)
    md_text = _md_text(payload)
    if "--check" in argv:
        problems = []
        if not JSON_OUTPUT.is_file() or JSON_OUTPUT.read_text(encoding="utf-8") != json_text:
            problems.append("mediaforge/capabilities.json")
        if not MD_OUTPUT.is_file() or MD_OUTPUT.read_text(encoding="utf-8") != md_text:
            problems.append("docs/FEATURE_STATUS.md")
        if not RULES_OUTPUT.is_file() or RULES_OUTPUT.read_text(encoding="utf-8") != rules_text:
            problems.append("mediaforge/platform_rules.json")
        if not STATES_OUTPUT.is_file() or STATES_OUTPUT.read_text(encoding="utf-8") != states_text:
            problems.append("mediaforge/publish_states.json")
        if problems:
            print("[export-capabilities] 产物与登记处不一致：" + ", ".join(problems) +
                  "；请运行 python scripts/export_capabilities.py 重新生成。", file=sys.stderr)
            return 1
        print("[export-capabilities] JSON、Markdown、平台规则与状态清单均与登记处一致")
        return 0
    JSON_OUTPUT.write_text(json_text, encoding="utf-8")
    RULES_OUTPUT.write_text(rules_text, encoding="utf-8")
    STATES_OUTPUT.write_text(states_text, encoding="utf-8")
    MD_OUTPUT.write_text(md_text, encoding="utf-8")
    print(f"[export-capabilities] 已写出 JSON（{len(payload['entries'])} 条）、平台规则 "
          f"（{len(rules_payload['platforms'])} 个）、状态清单（{len(states_payload['states'])} 个）与 FEATURE_STATUS.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
