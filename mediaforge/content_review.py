"""Deterministic editorial checks for creator-submitted content.

These checks are advisory heuristics, not platform-policy enforcement or fact verification.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit


PLATFORM_LABELS = {
    "wechat": "微信公众号",
    "xiaohongshu": "小红书",
    "douyin": "抖音",
    "weibo": "微博",
    "baijiahao": "百度百家号",
    "zhihu": "知乎",
    "toutiao": "今日头条",
}

SENSATIONAL_PATTERNS = (
    ("unsupported_superlative", re.compile(r"史上最强|全网第一|最牛|绝对领先|百分之百|100%")),
    ("urgency_bait", re.compile(r"震惊|速看|必看|不转不是中国人|错过后悔")),
    ("guarantee_language", re.compile(r"稳赚|保证有效|永久有效|零风险|包治")),
)
CLAIM_PATTERN = re.compile(
    r"(?:\d+(?:\.\d+)?\s*(?:%|％|倍|万|亿|元|美元|天|小时|分钟|人|家|个))"
    r"|(?:20\d{2}年\d{1,2}月)"
    r"|(?:首次|唯一|首个|最大|最小|最高|最低|完全取代|彻底解决)"
)


def _issue(code: str, severity: str, field: str, message: str,
           evidence: str = "", recommendation: str = "") -> dict:
    return {
        "code": code,
        "severity": severity,
        "field": field,
        "message": message,
        "evidence": evidence[:180],
        "recommendation": recommendation,
    }


def diagnose_content(payload: dict) -> dict:
    """Review a title/body pair and return explainable, non-authoritative suggestions."""
    if not isinstance(payload, dict):
        raise ValueError("Request must be a JSON object")
    title = str(payload.get("title", "")).strip()
    body = str(payload.get("body", payload.get("content", ""))).strip()
    platform = str(payload.get("platform", "")).strip().lower()
    if platform and platform not in PLATFORM_LABELS:
        raise ValueError("Unsupported platform: " + platform)
    if not title and not body:
        raise ValueError("Provide at least a title or body")
    if len(title) > 300 or len(body) > 300000:
        raise ValueError("Title or body exceeds the review size limit")

    issues = []
    if not title and platform != "douyin":
        issues.append(_issue(
            "missing_title", "warning", "title", "缺少标题。",
            recommendation="先明确作品的核心信息，再写一个具体、准确且能体现读者收益的标题。",
        ))
    elif title and platform != "douyin" and len(title) < 6:
        issues.append(_issue(
            "title_too_short", "info", "title", "标题信息量可能不足。",
            title, "补充主题对象或具体价值；避免为了凑字数添加空洞词语。",
        ))
    elif title and platform != "douyin" and len(title) > 60:
        issues.append(_issue(
            "title_too_long", "warning", "title", "标题较长，移动端展示时可能不够醒目。",
            title[:80], "尝试压缩背景信息，把主题和最重要的价值前置。",
        ))

    for code, pattern in SENSATIONAL_PATTERNS:
        match = pattern.search(title + "\n" + body)
        if match:
            issues.append(_issue(
                code, "warning", "content", "发现可能过度绝对化或诱导点击的表达。",
                match.group(0), "改成可验证、有限定条件的具体表述，并提供证据；如果确有依据，请保留来源。",
            ))

    claim = CLAIM_PATTERN.search(title + "\n" + body)
    if claim:
        issues.append(_issue(
            "claim_needs_source_check", "review", "content",
            "检测到数字、时间或强结论表达；仅凭文本无法验证其准确性。",
            claim.group(0), "逐项核对原始来源、统计口径、时间范围和适用条件；不要把推测写成事实。",
        ))

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    if body and len(body) < 120 and platform != "douyin":
        issues.append(_issue(
            "body_may_be_underdeveloped", "info", "body", "正文较短，可能缺少必要背景或论据。",
            recommendation="检查是否交代了背景、关键事实、分析依据和读者下一步可以做什么。",
        ))
    if len(paragraphs) == 1 and len(body) > 500:
        issues.append(_issue(
            "missing_paragraph_breaks", "warning", "body", "正文较长但没有明显分段。",
            recommendation="按一个核心观点一段拆分，并使用有信息量的小标题改善阅读节奏。",
        ))
    long_paragraphs = [p for p in paragraphs if len(p) > 500]
    if long_paragraphs:
        issues.append(_issue(
            "long_paragraph", "info", "body", "存在超过 500 字符的长段落。",
            long_paragraphs[0], "考虑拆分长段落，并让每段只承担一个主要论点。",
        ))
    if re.search(r"[!！?？]{3,}", title + body):
        issues.append(_issue(
            "excessive_punctuation", "info", "content", "存在连续多个感叹号或问号。",
            recommendation="减少连续标点，用事实、对比或明确结论制造重点。",
        ))
    if body and not re.search(r"https?://|来源[:：]|参考[:：]|据\s*[^，。；;]{2,20}", body):
        issues.append(_issue(
            "no_visible_sources", "review", "body", "正文中没有明显的来源标注。",
            recommendation="涉及新闻、数据、研究或他人观点时，在相关段落附近补充可访问的原始来源。",
        ))

    platform_label = PLATFORM_LABELS.get(platform, "")
    summary = {
        "issue_count": len(issues),
        "warnings": sum(item["severity"] == "warning" for item in issues),
        "review_items": sum(item["severity"] == "review" for item in issues),
        "info": sum(item["severity"] == "info" for item in issues),
    }
    return {
        "platform": platform,
        "platform_label": platform_label,
        "title_characters": len(title),
        "body_characters": len(body),
        "paragraph_count": len(paragraphs),
        "summary": summary,
        "issues": issues,
        "limitations": [
            "这是可解释的编辑质量启发式检查，不代表平台官方审核结果。",
            "未连接外部来源核查时，无法确认数字、引述、事件或事实是否真实。",
            "平台规则、账号资质和发布权限需要按官方文档及账号实际状态单独确认。",
        ],
        "next_step": "先处理 warning，再逐条核验 review 项；修改后重新检查。",
    }


def validate_source_urls(values: object) -> list[str]:
    """Normalize user-supplied evidence URLs without fetching them."""
    if values is None:
        return []
    if not isinstance(values, list) or len(values) > 50:
        raise ValueError("source_urls must be a list containing at most 50 URLs")
    result = []
    for value in values:
        if not isinstance(value, str):
            raise ValueError("Each source URL must be a string")
        parts = urlsplit(value.strip())
        if (parts.scheme not in {"http", "https"} or not parts.hostname
                or parts.username or parts.password):
            raise ValueError("Source URLs must be credential-free HTTP(S) URLs")
        result.append(value.strip())
    return list(dict.fromkeys(result))
