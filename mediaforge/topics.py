"""Transparent rule-based topic suggestions (not an AI model)."""
from __future__ import annotations

from datetime import datetime, timezone

from .storage import Database


def _matches(text: str, keywords: list[str]) -> list[str]:
    haystack = text.casefold()
    return [word for word in keywords if word.casefold() in haystack]


class TopicEngine:
    """Generate explainable candidate topics from collected feed items."""

    def __init__(self, database: Database):
        self.db = database

    def generate(self, limit: int = 50) -> dict:
        profile = self.db.get_profile()
        items = self.db.list_items(max(1, min(limit, 100)))
        candidates = []
        skipped_excluded = 0
        for item in items:
            searchable = f"{item['title']} {item.get('summary', '')}"
            excluded = _matches(searchable, profile["excluded_keywords"])
            if excluded:
                skipped_excluded += 1
                continue

            preferred = profile["keywords"][:]
            if profile["niche"]:
                preferred.append(profile["niche"])
            matched = _matches(searchable, preferred)
            relevance = round(100 * len(set(matched)) / max(1, len(set(preferred)))) if preferred else 15

            published = item.get("published_at")
            freshness = 5
            if published:
                try:
                    stamp = datetime.fromisoformat(published.replace("Z", "+00:00"))
                    age_hours = max(0.0, (datetime.now(timezone.utc) - stamp).total_seconds() / 3600)
                    freshness = 30 if age_hours <= 24 else 20 if age_hours <= 168 else 5
                except ValueError:
                    freshness = 5

            evidence = 10  # One source is evidence, not cross-source confirmation.
            completeness = 10 if item.get("summary") else 4
            score = round(relevance * 0.45 + freshness * 0.25 + evidence * 0.20 + completeness * 0.10)
            audience = profile["audience"] or "目标读者"
            niche = profile["niche"] or "你的内容方向"
            angle = f"面向{audience}，从{niche}视角解读：{item['title']}"
            if profile["tone"]:
                angle += f"；表达风格：{profile['tone']}"
            reasons = [
                f"账号关键词匹配：{', '.join(matched) if matched else '未命中已设置关键词'}",
                f"时效分：{freshness}/30（依据来源发布时间）",
                "证据分：10/20（目前仅有单一来源，尚未交叉验证）",
                f"摘要完整度分：{completeness}/10",
            ]
            candidates.append({
                "content_item_id": item["id"], "title": item["title"],
                "suggested_angle": angle, "score": max(0, min(100, score)),
                "score_breakdown": {"relevance": relevance, "freshness": freshness,
                                    "source_evidence": evidence, "completeness": completeness,
                                    "matched_keywords": matched},
                "rationale": "；".join(reasons),
            })
        inserted = self.db.save_topic_candidates(candidates)
        return {"generated": len(candidates), "inserted": inserted,
                "skipped_excluded": skipped_excluded,
                "scoring": "transparent_rules_v1",
                "notice": "规则建议不是 AI 判断；单一来源未构成交叉验证，分数不是流量预测。"}
