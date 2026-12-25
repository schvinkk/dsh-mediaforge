"""Explainable creator performance summaries over imported observations."""
from __future__ import annotations

from collections import defaultdict
from statistics import mean


def build_performance_report(records: list[dict]) -> dict:
    """Summarize only like-for-like metrics; never sum snapshots or mix units."""
    metric_groups: dict[tuple, list[dict]] = defaultdict(list)
    post_groups: dict[tuple, list[dict]] = defaultdict(list)

    for row in records:
        metric_key = (
            row["platform"], row["account_label"], row["metric_name"], row["metric_unit"]
        )
        metric_groups[metric_key].append(row)

        # Account-level observations are not attributed to an individual post.
        identity = row.get("post_id") or row.get("post_title")
        if identity:
            post_key = metric_key + (("id", row["post_id"]) if row.get("post_id")
                                     else ("title", row["post_title"]))
            post_groups[post_key].append(row)

    def summarize(rows: list[dict]) -> dict:
        ordered = sorted(rows, key=lambda item: (item["published_date"], item.get("id", 0)))
        values = [float(item["metric_value"]) for item in ordered]
        latest = ordered[-1]
        return {
            "observations": len(rows),
            "first_date": ordered[0]["published_date"],
            "latest_date": latest["published_date"],
            "latest_value": float(latest["metric_value"]),
            "average_value": round(mean(values), 4),
            "min_value": min(values),
            "max_value": max(values),
            "sources": sorted({item["source"] for item in rows}),
        }

    metrics = []
    for key, rows in metric_groups.items():
        platform, account, metric, unit = key
        metrics.append({
            "platform": platform, "account_label": account,
            "metric_name": metric, "metric_unit": unit, **summarize(rows),
        })
    metrics.sort(key=lambda item: (
        item["platform"], item["account_label"], item["metric_name"], item["metric_unit"]
    ))

    posts = []
    for key, rows in post_groups.items():
        platform, account, metric, unit, identity_type, identity = key
        post_id = identity if identity_type == "id" else ""
        post_title = next((row.get("post_title", "") for row in rows if row.get("post_title")), "")
        posts.append({
            "platform": platform, "account_label": account,
            "metric_name": metric, "metric_unit": unit,
            "post_id": post_id, "post_title": post_title or (identity if identity_type == "title" else ""),
            **summarize(rows),
        })
    posts.sort(key=lambda item: (
        item["platform"], item["metric_name"], -item["latest_value"],
        item["post_title"], item["post_id"],
    ))

    return {
        "observation_count": len(records),
        "metric_groups": metrics,
        "post_performance": posts,
        "methodology": {
            "grouping": "平台、账号、指标名称和单位完全一致时才归为同组。",
            "aggregation": "展示观测数、均值、最小值、最大值和最新观测；不把不同日期的快照相加。",
            "attribution": "仅使用明确 post_id 或作品标题归属；没有作品标识的账号级指标不会分配给作品。",
            "limitations": "数据来自已导入记录；不同平台统计定义可能不同。相关性和样本量不足以证明内容导致表现变化。",
        },
    }
