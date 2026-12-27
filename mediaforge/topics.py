"""Explainable clustering and rule-based topic opportunity scoring."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from datetime import datetime, timezone

from .storage import Database


def _matches(text: str, keywords: list[str]) -> list[str]:
    haystack = text.casefold()
    return [word for word in keywords if word.casefold() in haystack]


def _similarity(left: str, right: str) -> float:
    a = re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", left.casefold())
    b = re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", right.casefold())
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 0.95
    def bigrams(value: str) -> set[str]:
        if len(value) < 2:
            return {value}
        return {value[i:i + 2] for i in range(len(value) - 1)}
    aa, bb = bigrams(a), bigrams(b)
    overlap = len(aa & bb) / max(1, len(aa | bb))
    sequence = SequenceMatcher(None, a, b).ratio() * 0.85
    return max(overlap, sequence)


def _cluster_items(items: list[dict], threshold: float = 0.48) -> list[list[dict]]:
    clusters: list[list[dict]] = []
    for item in items:
        best_cluster = None
        best_score = threshold
        for cluster in clusters:
            similarity = max(_similarity(item["title"], member["title"]) for member in cluster)
            if similarity >= best_score:
                best_cluster, best_score = cluster, similarity
        if best_cluster is None:
            clusters.append([item])
        else:
            best_cluster.append(item)
    return clusters


def _latest_timestamp(items: list[dict]) -> datetime | None:
    stamps = []
    for item in items:
        value = item.get("published_at")
        if not value:
            continue
        try:
            stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=timezone.utc)
            stamps.append(stamp.astimezone(timezone.utc))
        except ValueError:
            continue
    return max(stamps) if stamps else None


class TopicEngine:
    """Generate deterministic topic candidates with source-evidence explanations."""

    def __init__(self, database: Database):
        self.db = database

    def generate(self, limit: int = 100) -> dict:
        profile = self.db.get_profile()
        items = self.db.list_items(max(1, min(limit, 200)))
        clusters = _cluster_items(items)
        candidates = []
        skipped_excluded = 0
        for cluster in clusters:
            combined_text = " ".join(
                f"{item['title']} {item.get('summary', '')}" for item in cluster
            )
            if _matches(combined_text, profile["excluded_keywords"]):
                skipped_excluded += len(cluster)
                continue

            preferred = list(dict.fromkeys(profile["keywords"] + ([profile["niche"]] if profile["niche"] else [])))
            matched = _matches(combined_text, preferred)
            relevance = round(100 * len(set(matched)) / max(1, len(set(preferred)))) if preferred else 15

            latest = _latest_timestamp(cluster)
            freshness = 5
            if latest:
                age_hours = max(0.0, (datetime.now(timezone.utc) - latest).total_seconds() / 3600)
                freshness = 30 if age_hours <= 24 else 20 if age_hours <= 168 else 5

            source_ids = {
                source_id
                for item in cluster
                for source_id in item.get("source_ids", [item["source_id"]])
            }
            source_count = len(source_ids)
            evidence = min(20, 10 + (source_count - 1) * 5)
            completeness = 10 if any(item.get("summary") for item in cluster) else 4
            score = round(relevance * 0.45 + freshness * 0.25 + evidence * 0.20 + completeness * 0.10)

            # Stable representative: earliest persisted item keeps the candidate ID stable.
            representative = min(cluster, key=lambda item: item["id"])
            audience = profile["audience"] or "目标读者"
            niche = profile["niche"] or "你的内容方向"
            angle = f"面向{audience}，从{niche}视角解读：{representative['title']}"
            if profile["tone"]:
                angle += f"；表达风格：{profile['tone']}"
            evidence_note = (
                "单一来源，尚未交叉验证"
                if source_count == 1
                else f"相似内容来自 {source_count} 个来源；仍需逐条核对，不能视为事实已交叉验证"
            )
            reasons = [
                f"账号关键词匹配：{', '.join(matched) if matched else '未命中已设置关键词'}",
                f"时效分：{freshness}/30（依据簇内最新来源发布时间）",
                f"来源证据：{len(cluster)} 条相似内容，{evidence_note}",
                f"摘要完整度分：{completeness}/10",
            ]
            candidates.append({
                "content_item_id": representative["id"],
                "evidence_item_ids": [item["id"] for item in cluster],
                "title": representative["title"],
                "suggested_angle": angle,
                "score": max(0, min(100, score)),
                "score_breakdown": {
                    "relevance": relevance, "freshness": freshness,
                    "source_evidence": evidence, "source_count": source_count,
                    "evidence_count": len(cluster), "matched_keywords": matched,
                },
                "rationale": "；".join(reasons),
            })
        inserted = self.db.save_topic_candidates(candidates)
        return {
            "generated": len(candidates), "inserted": inserted,
            "skipped_excluded": skipped_excluded,
            "scoring": "transparent_cluster_rules_v2",
            "notice": "基于标题相似度的规则聚类与关键词/时效排序；相似报道不代表事实交叉验证，分数不是流量预测。",
        }

    def candidate_from_item(self, item: dict) -> dict:
        """把一个采集条目直接变成一个选题候选（单条证据的快速转化）。"""
        profile = self.db.get_profile()
        combined_text = f"{item['title']} {item.get('summary', '')}"
        if _matches(combined_text, profile["excluded_keywords"]):
            raise ValueError("该条目命中账号的排除关键词，已跳过；可在账号画像中调整排除词")
        preferred = list(dict.fromkeys(profile["keywords"] + ([profile["niche"]] if profile["niche"] else [])))
        matched = _matches(combined_text, preferred)
        relevance = round(100 * len(set(matched)) / max(1, len(set(preferred)))) if preferred else 15
        latest = _latest_timestamp([item])
        freshness = 5
        if latest:
            age_hours = max(0.0, (datetime.now(timezone.utc) - latest).total_seconds() / 3600)
            freshness = 30 if age_hours <= 24 else 20 if age_hours <= 168 else 5
        completeness = 10 if item.get("summary") else 4
        score = round(relevance * 0.45 + freshness * 0.25 + 10 * 0.20 + completeness * 0.10)
        audience = profile["audience"] or "目标读者"
        niche = profile["niche"] or "你的内容方向"
        angle = f"面向{audience}，从{niche}视角解读：{item['title']}"
        if profile["tone"]:
            angle += f"；表达风格：{profile['tone']}"
        candidate = {
            "content_item_id": item["id"],
            "evidence_item_ids": [item["id"]],
            "title": item["title"],
            "suggested_angle": angle,
            "score": max(0, min(100, score)),
            "score_breakdown": {
                "relevance": relevance, "freshness": freshness,
                "source_evidence": 10, "source_count": 1,
                "evidence_count": 1, "matched_keywords": matched,
            },
            "rationale": (
                f"手动从热点条目转化；账号关键词匹配：{', '.join(matched) if matched else '未命中'}；"
                f"时效分：{freshness}/30；单一来源，尚未交叉验证"
            ),
        }
        self.db.save_topic_candidates([candidate])
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT id FROM topic_candidates WHERE content_item_id=?",
                (item["id"],),
            ).fetchone()
        return self.db.get_topic_detail(row["id"]) if row else candidate
