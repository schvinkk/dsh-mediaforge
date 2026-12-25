"""Source-grounded editorial research briefs."""
from __future__ import annotations

from datetime import datetime, timezone

from .storage import Database
from .articles import ArticleLibrary


def _md(value: object) -> str:
    return str(value or "").replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def attach_creator_context(database: Database, brief: dict, style_limit: int = 10) -> dict:
    """Attach user-authored profile and aggregate style signals without article bodies."""
    profile = database.get_profile()
    brief["creator_profile"] = {
        "niche": profile.get("niche", ""),
        "audience": profile.get("audience", ""),
        "tone": profile.get("tone", ""),
        "keywords": profile.get("keywords", []),
        "excluded_keywords": profile.get("excluded_keywords", []),
    }
    style = ArticleLibrary(database).analyze(limit=style_limit)
    brief["creator_style_signature"] = style.get("style_signature", {})
    brief["creator_context_notice"] = (
        "Creator profile is user-authored; writing-style metrics are aggregate descriptive signals only. "
        "Do not infer demographics, identity or writing quality, and do not copy source article wording."
    )
    return brief


class ResearchBriefBuilder:
    def __init__(self, database: Database):
        self.db = database

    def build(self, topic_id: int) -> dict:
        topic = self.db.get_topic_detail(topic_id)
        if topic is None:
            raise KeyError(f"Topic {topic_id} does not exist")
        evidence = topic["evidence"]
        source_ids = {item["source_id"] for item in evidence}
        source_names = sorted({item["source_name"] for item in evidence})
        source_count = len(source_ids)
        if source_count <= 1:
            evidence_status = "单一来源：不能视为交叉验证"
        else:
            evidence_status = f"{source_count} 个来源出现相似内容：仍需逐条核对原文"
        return {
            "topic_id": topic["id"],
            "title": topic["title"],
            "suggested_angle": topic["suggested_angle"],
            "rule_score": topic["score"],
            "score_breakdown": topic["score_breakdown"],
            "evidence_status": evidence_status,
            "source_count": source_count,
            "evidence_count": topic["evidence_count"],
            "sources": evidence,
            "verification_checklist": [
                "打开每个来源的原始页面，确认标题、发布时间和上下文。",
                "涉及数字、价格、版本、性能或日期时，找到官方公告或一手资料。",
                "对比不同来源是否独立，避免多个网站转载同一篇稿件被误认为独立证据。",
                "查找反例、限制条件和后续更正，记录仍无法确认的内容。",
                "写作时区分已证实事实、合理推断和个人观点。",
            ],
            "limitations": [
                "候选分数是规则排序，不是阅读量、热度或流量预测。",
                "标题相似聚类不等于事实核验；转载内容可能共享同一上游来源。",
                "RSS 摘要可能不完整，必须阅读原文后再引用或作事实判断。",
            ],
            "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }

    def to_markdown(self, brief: dict) -> str:
        lines = [
            f"# {brief['title']}",
            "",
            f"**选题角度：** {brief['suggested_angle']}",
            f"**规则排序分：** {brief['rule_score']}/100（不是流量预测）",
            f"**证据状态：** {brief['evidence_status']}",
            f"**生成时间：** {brief['generated_at']}",
            "",
            "## 来源证据",
            "",
        ]
        for index, source in enumerate(brief["sources"], 1):
            lines.extend([
                f"### {index}. {_md(source['title'])}",
                f"- 来源：{_md(source['source_name'])}",
                f"- 发布时间：{_md(source.get('published_at') or '未知')}",
                f"- 原文：{source['url']}",
                f"- 作者：{_md(source.get('author') or '未知')}",
                f"- RSS 摘要（可能不完整）：{_md(source.get('summary') or '无摘要')}",
                "",
            ])
        lines.extend(["## 发布前核查清单", ""])
        lines.extend(f"- [ ] {item}" for item in brief["verification_checklist"])
        lines.extend(["", "## 限制与注意事项", ""])
        lines.extend(f"- {item}" for item in brief["limitations"])
        lines.extend(["", "---", "MediaForge Research Brief · Source-grounded draft"])
        return "\n".join(lines) + "\n"
