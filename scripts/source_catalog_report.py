"""生成可信源目录报告 ``docs/SOURCE_CATALOG.md``。

目的：让"可信源数量 / 分类覆盖"这两个指标可被外部复算，数字一律由脚本计算，
不在 Markdown 里手写统计值。

数据来源：

- 模板数量与分类/语言/地区分布：``mediaforge/catalog.py`` 的 ``SOURCE_TEMPLATES``；
- "近 30 天有成功抓取"的可用源：本地 SQLite 的 ``sources`` 表健康指标
  （``last_success_at`` / ``consecutive_failures`` 等）。

用法：
    python scripts/source_catalog_report.py            # 写出报告
    python scripts/source_catalog_report.py --check   # 校验报告与当前数据一致（CI 用）
"""
from __future__ import annotations

import re
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from mediaforge.catalog import SOURCE_TEMPLATES  # noqa: E402

MD_OUTPUT = REPO_ROOT / "docs" / "SOURCE_CATALOG.md"
DEFAULT_DB = REPO_ROOT / "mediaforge" / "mediaforge.db"

CJK = re.compile(r"[一-鿿]")
# 常见中文站点域名（启发式，用于语言/地区归类，不作为权威判定）。
ZH_DOMAINS = {
    "tmtpost.com", "huxiu.com", "ifanr.com", "ithome.com", "sspai.com",
    "woshipm.com", "oschina.net", "juejin.cn", "ruanyifeng.com", "solidot.org",
}


def _lang_region(item: dict) -> tuple[str, str]:
    name = item["name"]
    host = re.sub(r"^https?://", "", item["url"]).split("/")[0]
    if CJK.search(name) or any(d in host for d in ZH_DOMAINS):
        return "zh", "cn"
    return "en", "international"


def _aggregate_templates() -> dict:
    by_category: dict[str, int] = {}
    by_lang: dict[str, int] = {}
    by_region: dict[str, int] = {}
    rows: list[dict] = []
    for item in SOURCE_TEMPLATES:
        lang, region = _lang_region(item)
        by_category[item["category"]] = by_category.get(item["category"], 0) + 1
        by_lang[lang] = by_lang.get(lang, 0) + 1
        by_region[region] = by_region.get(region, 0) + 1
        rows.append({**item, "language": lang, "region": region})
    return {
        "total": len(SOURCE_TEMPLATES),
        "by_category": dict(sorted(by_category.items())),
        "by_lang": dict(sorted(by_lang.items())),
        "by_region": dict(sorted(by_region.items())),
        "rows": rows,
    }


def _recent_live_sources(db_path: Path, days: int = 30) -> list[dict]:
    if not db_path.is_file():
        return []
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """SELECT name, url, source_type, last_success_at, consecutive_failures,
                      total_fetches, total_failures
               FROM sources
               WHERE last_success_at IS NOT NULL AND last_success_at >= ?
               ORDER BY last_success_at DESC""",
            (since,),
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def _table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join(" --- " for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(cell.replace("|", "\\|") for cell in row) + " |")
    return "\n".join(lines)


def render_report(agg: dict, live: list[dict], generated_at: str) -> str:
    lines: list[str] = []
    lines.append("# 可信源目录（Source Catalog）")
    lines.append("")
    lines.append("> 本文件由 `scripts/source_catalog_report.py` 生成，统计数字由脚本计算，")
    lines.append("> 请勿手工修改表格中的计数。模板来自 `mediaforge/catalog.py`；")
    lines.append("> 可用源来自本地数据库的来源健康指标。")
    lines.append("")
    lines.append(f"- 报告生成时间：{generated_at}")
    lines.append(f"- 预设模板总数：{agg['total']}")
    lines.append(f"- 近 {30} 天有成功抓取的源：{len(live)}")
    lines.append("")

    lines.append("## 按分类分布")
    lines.append("")
    lines.append(_table(
        ["分类", "模板数"],
        [[cat, str(count)] for cat, count in agg["by_category"].items()],
    ))
    lines.append("")

    lines.append("## 按语言 / 地区分布（启发式归类）")
    lines.append("")
    lines.append(_table(
        ["维度", "取值", "数量"],
        [["语言", lang, str(count)] for lang, count in agg["by_lang"].items()]
        + [["地区", region, str(count)] for region, count in agg["by_region"].items()],
    ))
    lines.append("")

    lines.append("## 模板明细")
    lines.append("")
    lines.append(_table(
        ["ID", "名称", "分类", "语言", "地区", "URL"],
        [[r["id"], r["name"], r["category"], r["language"], r["region"], r["url"]]
         for r in agg["rows"]],
    ))
    lines.append("")

    lines.append("## 近 30 天成功抓取的源（来自本地健康指标）")
    lines.append("")
    if live:
        lines.append(_table(
            ["名称", "类型", "最近成功时间", "连续失败", "总抓取", "失败次数"],
            [[s["name"], s.get("source_type") or "rss", s["last_success_at"] or "",
              str(s["consecutive_failures"]), str(s["total_fetches"]),
              str(s["total_failures"])] for s in live],
        ))
    else:
        lines.append("- 当前数据库中没有近 30 天成功抓取记录；这既不代表源不可用，也不代表已验证。")
    lines.append("")

    lines.append("## 口径与限制")
    lines.append("")
    lines.append("- 模板仅为建议订阅源，不会被自动抓取；"
                 "分类/语言/地区为按名称与域名的启发式归类。")
    lines.append("- “可用源”只统计本地数据库中近期成功抓取过的源；"
                 "未在本机同步过的模板不计入可用数。")
    lines.append("- 健康判定与错误分类口径见 `mediaforge/source_health.py`。")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    generated_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    agg = _aggregate_templates()
    live = _recent_live_sources(DEFAULT_DB)
    report = render_report(agg, live, generated_at)
    if "--check" in argv:
        if not MD_OUTPUT.is_file() or MD_OUTPUT.read_text(encoding="utf-8") != report:
            print("[source-catalog] 报告与当前数据不一致；请运行 "
                  "`python scripts/source_catalog_report.py` 重新生成。", file=sys.stderr)
            return 1
        print("[source-catalog] 报告与当前数据一致")
        return 0
    MD_OUTPUT.write_text(report, encoding="utf-8")
    print(f"[source-catalog] 已写出 {MD_OUTPUT.name}：模板 {agg['total']}，"
          f"近期可用源 {len(live)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
