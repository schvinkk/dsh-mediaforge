"""来源健康度判定（可观测，不是大概）。

健康状态由 ``sources`` 表中已落库的抓取指标确定性计算，不做网络探测：

- ``never_fetched``：从未成功发起过抓取（``total_fetches = 0``）；
- ``ok``：最近一次抓取成功，且连续失败次数为 0；
- ``degraded``：最近连续失败 1–2 次；
- ``failing``：连续失败达到或超过 3 次。

``reason`` 是供 Web 端直接渲染的中文说明与可执行建议；``error_kind`` 沿用
``dns / tls / http / timeout / auth / rate_limit / parse_error / route_not_found``。
"""
from __future__ import annotations

from typing import Any

FAILING_THRESHOLD = 3

ERROR_KIND_LABELS = {
    "dns": "域名解析失败",
    "tls": "TLS/SSL 握手失败",
    "http": "HTTP 响应异常",
    "timeout": "抓取超时",
    "auth": "需要授权或凭据无效（401/403）",
    "rate_limit": "被限流（429）",
    "parse_error": "Feed 内容无法解析（坏 XML）",
    "route_not_found": "路由不存在（404）",
}

# 不同错误类型对应的可执行建议。
ERROR_KIND_SUGGESTIONS = {
    "dns": "检查源地址域名是否拼写正确、DNS 是否可解析；本机网络恢复后再试。",
    "tls": "检查目标站点证书是否过期或链不完整；若实例为自建，确认 HTTPS 配置。",
    "http": "查看源站点是否临时故障；稍后重试，或更换同主题其他公开源。",
    "timeout": "源站响应较慢，可稍后重试；持续超时说明实例不可达，需检查地址。",
    "auth": "该源需要登录或专用凭据，公开抓取无法获取；请改用人工导入或可公开访问的地址。",
    "rate_limit": "请求过于频繁被限流，稍后重试；不要缩短抓取间隔。",
    "parse_error": "返回内容不是合法 RSS/Atom，可能是站点改版或地址指向网页而非 Feed；请核对源地址。",
    "route_not_found": "RSSHub 路由在该实例上返回 404：核对路由路径是否正确，或确认自建实例已安装对应路由适配器。",
}


def classify_source(source: dict[str, Any]) -> dict[str, Any]:
    """把单个源的指标整理成健康判定结果。"""
    total_fetches = int(source.get("total_fetches") or 0)
    consecutive_failures = int(source.get("consecutive_failures") or 0)
    error_kind = source.get("last_error_kind")
    last_error = source.get("last_error")

    if total_fetches == 0:
        health = "never_fetched"
        reason = "该源尚未发起过抓取；启用后首次同步会写入指标。"
        suggestion = "确认源地址可用后执行一次同步。"
    elif consecutive_failures >= FAILING_THRESHOLD:
        health = "failing"
        label = ERROR_KIND_LABELS.get(error_kind, "连续抓取失败")
        reason = f"连续 {consecutive_failures} 次抓取失败（{label}）。"
        suggestion = ERROR_KIND_SUGGESTIONS.get(error_kind,
                                               "查看错误详情，核对地址与可用性后重试。")
    elif consecutive_failures >= 1:
        health = "degraded"
        label = ERROR_KIND_LABELS.get(error_kind, "最近一次抓取失败")
        reason = f"最近连续失败 {consecutive_failures} 次（{label}），历史抓取曾成功。"
        suggestion = ERROR_KIND_SUGGESTIONS.get(error_kind,
                                                "稍后重试；持续失败时更换公开源或人工导入。")
    else:
        health = "ok"
        reason = "最近一次抓取成功。"
        suggestion = ""

    return {
        "health": health,
        "reason": reason,
        "suggestion": suggestion,
        "last_error_kind": error_kind,
        "last_error": (str(last_error)[:500] if last_error else None),
    }


def source_health_record(source: dict[str, Any]) -> dict[str, Any]:
    """组装对外暴露的完整健康记录（原始指标 + 判定）。"""
    record = {
        "id": source["id"],
        "name": source["name"],
        "url": source["url"],
        "source_type": source.get("source_type") or source.get("kind") or "rss",
        "enabled": bool(source.get("enabled")),
        "last_fetch_at": source.get("last_fetched_at"),
        "last_success_at": source.get("last_success_at"),
        "consecutive_failures": int(source.get("consecutive_failures") or 0),
        "last_http_status": source.get("last_http_status"),
        "last_latency_ms": source.get("last_latency_ms"),
        "total_fetches": int(source.get("total_fetches") or 0),
        "total_failures": int(source.get("total_failures") or 0),
        "last_error_kind": source.get("last_error_kind"),
    }
    record.update(classify_source(source))
    return record
