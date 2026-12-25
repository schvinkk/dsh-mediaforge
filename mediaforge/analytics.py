"""Normalize creator-supplied platform analytics without inventing metrics."""
from __future__ import annotations

import hashlib
import json
import math
import re
from datetime import date

PLATFORMS = {
    "wechat", "douyin", "xiaohongshu", "weibo",
    "zhihu", "toutiao", "baijiahao", "other",
}
METRICS = {
    "impressions": "次", "views": "次", "reads": "次", "readers": "人",
    "likes": "次", "comments": "条", "shares": "次", "sharers": "人",
    "saves": "次", "followers": "人", "profile_visits": "次",
    "clicks": "次",
}
ALIASES = {
    "阅读量": "reads", "阅读人数": "readers", "播放量": "views",
    "播放次数": "views", "曝光量": "impressions", "曝光次数": "impressions",
    "点赞": "likes", "点赞数": "likes", "评论": "comments", "评论数": "comments",
    "分享": "shares", "分享数": "shares", "分享人数": "sharers", "收藏": "saves", "收藏数": "saves",
    "粉丝": "followers", "粉丝数": "followers", "主页访问": "profile_visits",
    "主页访问量": "profile_visits", "点击": "clicks", "点击量": "clicks",
}


def normalize_analytics_records(records: object) -> list[dict]:
    """Validate a bounded list of user-provided metric observations."""
    if not isinstance(records, list) or not records or len(records) > 500:
        raise ValueError("records must be a non-empty array containing at most 500 observations")
    normalized = []
    for index, raw in enumerate(records):
        if not isinstance(raw, dict):
            raise ValueError(f"records[{index}] must be an object")
        platform = str(raw.get("platform", "")).strip().lower()
        if platform not in PLATFORMS:
            raise ValueError(f"records[{index}].platform is unsupported")
        published_date = str(raw.get("date", raw.get("published_date", ""))).strip()
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", published_date):
                raise ValueError("date format")
            date.fromisoformat(published_date)
        except ValueError as exc:
            raise ValueError(f"records[{index}].date must use YYYY-MM-DD") from exc
        metric_input = str(raw.get("metric", raw.get("metric_name", ""))).strip().lower()
        metric = ALIASES.get(metric_input, metric_input)
        if metric not in METRICS:
            raise ValueError(f"records[{index}].metric is unsupported")
        value = raw.get("value", raw.get("metric_value"))
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"records[{index}].value must be a non-negative number")
        if not math.isfinite(float(value)) or value < 0:
            raise ValueError(f"records[{index}].value must be a finite non-negative number")
        unit = str(raw.get("unit") or METRICS[metric]).strip()[:24]
        if not unit:
            raise ValueError(f"records[{index}].unit cannot be empty")
        account_label = str(raw.get("account_label", raw.get("account", ""))).strip()[:128]
        post_id = str(raw.get("post_id", "")).strip()[:256]
        post_title = str(raw.get("post_title", raw.get("title", ""))).strip()[:500]
        source = str(raw.get("source", "manual_import")).strip()[:128]
        notes = str(raw.get("notes", "")).strip()[:1000]
        if not source:
            raise ValueError(f"records[{index}].source cannot be empty")
        item = {
            "platform": platform, "account_label": account_label,
            "published_date": published_date, "post_id": post_id,
            "post_title": post_title, "metric_name": metric,
            "metric_value": float(value), "metric_unit": unit,
            "source": source, "notes": notes,
        }
        digest = hashlib.sha256(json.dumps(
            item, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")).hexdigest()
        item["record_hash"] = digest
        normalized.append(item)
    return normalized
