"""结构化平台规则库与规则校验器（Phase 2：可信回填 + 规则分级）。

设计原则（见审查建议 3.7 / 工程 D）：

- 每条规则带来源 URL、验证日期、适用账号类型；没有权威来源的数字一律
  ``trusted=False`` / ``needs_verification=True``，并在消息里标注"待复核"。
- **不在本仓库编造平台官方字符数、图片尺寸、数量上限**。无法从权威官方文档核实的字段，
  约束值留空（``None``），校验器对空约束不发声；等拿到官方来源后再回填。
- 校验器只做结构化、可解释的检查，返回 issue 列表；它不代表平台官方审核，也不做事实核验。

可信分级与发声规则：

- ``trusted=False`` 的规则即使命中超限约束，也只能产出 ``warning``（不得产出 ``error``），
  因为约束本身待复核；
- ``trusted=True`` 且确实超限，才允许产出 ``error``；
- 规则条目缺 ``source_url`` 或 ``verified_date`` 时，按不可信处理（测试会强制校验完整性）。

issue 结构::

    {
        "level": "error" | "warning" | "info",
        "field": "title" | "body" | "images" | "hashtags" | "external_links",
        "code": str,
        "message": str,
        "suggestion": str,
        "rule_trusted": bool,
    }
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


# 规则验证日期：本仓库最近一次人工核对规则元数据的日期；不是平台规则发布日期。
RULES_VERIFIED_DATE = "2027-01-02"


@dataclass(frozen=True)
class RuleConstraint:
    """单字段约束。值为 None 表示该限制数据不可得，校验器跳过。"""

    min_chars: int | None = None
    max_chars: int | None = None
    min_count: int | None = None
    max_count: int | None = None
    max_width: int | None = None
    max_height: int | None = None
    max_bytes: int | None = None
    allowed_formats: tuple[str, ...] = field(default_factory=tuple)


def _rule(
    platform_id: str,
    label: str,
    account_types: list[str],
    source_url: str | None,
    notes: str,
    title: RuleConstraint,
    body: RuleConstraint,
    images: RuleConstraint,
    hashtags: RuleConstraint,
    external_links_allowed: bool | None,
    external_links_note: str,
    ai_labeling_note: str = "",
) -> dict[str, Any]:
    # 没有权威来源 URL 时，规则一律标记为待复核、不可信。
    trusted = source_url is not None
    return {
        "platform_id": platform_id,
        "label": label,
        "account_types": list(account_types),
        "source_url": source_url,
        "verified_date": RULES_VERIFIED_DATE if trusted else None,
        "trusted": trusted,
        "needs_verification": not trusted,
        "notes": notes,
        "constraints": {
            "title": {
                "min_chars": title.min_chars,
                "max_chars": title.max_chars,
            },
            "body": {
                "min_chars": body.min_chars,
                "max_chars": body.max_chars,
            },
            "images": {
                "min_count": images.min_count,
                "max_count": images.max_count,
                "max_width": images.max_width,
                "max_height": images.max_height,
                "max_bytes": images.max_bytes,
                "allowed_formats": list(images.allowed_formats),
            },
            "hashtags": {"max_count": hashtags.max_count},
            "external_links": {
                "allowed": external_links_allowed,
                "note": external_links_note,
            },
        },
        "ai_labeling": {"note": ai_labeling_note},
    }


# 可信回填说明（2027-01-02 人工核对）：
#
# wechat（微信公众号）：来源为微信开放文档「新增草稿」服务端接口；
#   title ≤32 字、content <2 万字符且 <1M；摘要 digest ≤120 字；图片消息最多 20 张。
#   注意：编辑器端标题可能显示更紧的限制，正文内图片数量未在该接口文档列明。
# douyin（抖音）：来源为抖音开放平台「创建图文」接口；
#   单张图片 ≤20M，每次最多上传 30 张；配文字数上限未在该接口页面列明。
# 其余平台（小红书 / 微博 / 知乎 / 百家号 / 头条）：未取得可直接打开且含明确数值的
#   现行官方文档（微博头条文章接口文档已标注作废），约束保持空值、trusted=False。
PLATFORM_RULES: dict[str, dict[str, Any]] = {}

PLATFORM_RULES["wechat"] = _rule(
    "wechat", "微信公众号", ["订阅号", "服务号"],
    "https://developers.weixin.qq.com/doc/subscription/api/draftbox/draftmanage/api_draft_add",
    "约束来自公众号草稿箱服务端接口文档；编辑器端标题/摘要显示限制可能更紧，正文内图片数量未在该接口列明。",
    title=RuleConstraint(max_chars=32),
    body=RuleConstraint(max_chars=20000),
    images=RuleConstraint(),
    hashtags=RuleConstraint(),
    external_links_allowed=None,
    external_links_note="正文去除 JS，外部图片 URL 会被过滤；「阅读原文」地址另受 1KB 限制。",
    ai_labeling_note="涉及 AI 生成内容时按平台最新声明要求标注；本仓库未回填具体标识入口。",
)

PLATFORM_RULES["douyin"] = _rule(
    "douyin", "抖音", ["个人号", "企业号"],
    "https://developer.open-douyin.com/docs/resource/zh-CN/dop/develop/openapi/video-management",
    "约束来自抖音开放平台「创建图文」接口文档；配文字数上限未在该接口页面列明。",
    title=RuleConstraint(),
    body=RuleConstraint(),
    images=RuleConstraint(max_count=30, max_bytes=20 * 1024 * 1024),
    hashtags=RuleConstraint(),
    external_links_allowed=None,
    external_links_note="外链与导流受平台审核规则约束，具体以发布页与审核规范为准。",
    ai_labeling_note="涉及 AI 生成内容时按平台最新声明要求标注；本仓库未回填具体标识入口。",
)

for _pid, _label, _accounts, _notes in [
    ("xiaohongshu", "小红书", ["个人号", "专业号"],
     "笔记标题/正文/图卡数量与尺寸限制需以官方创作中心与开放平台最新规范为准；本次未取得可直接核对的现行官方数值文档。"),
    ("weibo", "微博", ["个人号", "认证号"],
     "短微博字数、话题与外链限制受账号类型和会员等级影响；开放平台头条文章接口文档已标注作废，需复核现行规范。"),
    ("baijiahao", "百度百家号", ["个人号", "机构号"],
     "标题/正文/图片限制需按百家号最新创作规范复核；本次未取得含明确数值的官方文档。"),
    ("zhihu", "知乎", ["个人号", "机构号"],
     "回答/文章字数、配图与外链规则需以知乎官方规范为准；本次未取得含明确数值的官方文档。"),
    ("toutiao", "今日头条", ["个人号", "机构号"],
     "文章/微头条字数与配图限制需按头条最新规范复核；视频规则与文章规则不同，本次未取得官方数值文档。"),
]:
    PLATFORM_RULES[_pid] = _rule(
        _pid, _label, _accounts, None, _notes,
        title=RuleConstraint(),
        body=RuleConstraint(),
        images=RuleConstraint(),
        hashtags=RuleConstraint(),
        external_links_allowed=None,
        external_links_note="外链是否允许、以何种形式呈现待按官方规范复核。",
        ai_labeling_note="涉及 AI 生成内容时按平台最新声明要求标注；本仓库未回填具体标识入口。",
    )


def list_platform_rules() -> list[dict[str, Any]]:
    """返回防御性副本的全部规则。"""
    return [dict(rule) for rule in PLATFORM_RULES.values()]


def get_platform_rule(platform: str) -> dict[str, Any]:
    key = str(platform).strip().lower()
    if key not in PLATFORM_RULES:
        raise ValueError("Unsupported platform rule: " + key)
    return dict(PLATFORM_RULES[key])


def _issue(level: str, field: str, code: str, message: str,
           suggestion: str, rule_trusted: bool) -> dict[str, Any]:
    return {
        "level": level,
        "field": field,
        "code": code,
        "message": message,
        "suggestion": suggestion,
        "rule_trusted": rule_trusted,
    }


def _cap_level(level: str, trusted: bool) -> str:
    """不可信规则不得产出 error；error 降级为 warning。"""
    if not trusted and level == "error":
        return "warning"
    return level


def validate_against_rules(platform: str, payload: dict[str, Any],
                           rule: dict[str, Any] | None = None) -> dict[str, Any]:
    """按规则校验一份待发布内容，返回结构化 issue 列表。

    ``payload`` 字段（全部可选，缺省按空处理）：

    - ``title``: str
    - ``body``: str
    - ``images``: list[dict]，每项可含 ``width``/``height``/``format``/``bytes``
    - ``hashtags``: list[str] 或逗号分隔字符串
    - ``external_links``: list[str]

    ``rule`` 可注入临时规则用于测试；缺省使用平台规则库。
    """
    if rule is None:
        rule = get_platform_rule(platform)
    constraints = rule["constraints"]
    trusted = bool(rule["trusted"])
    issues: list[dict[str, Any]] = []

    title = str(payload.get("title", "")).strip()
    body = str(payload.get("body", payload.get("content", ""))).strip()
    images = payload.get("images", []) or []
    if isinstance(images, dict):
        images = [images]
    hashtags = payload.get("hashtags", []) or []
    if isinstance(hashtags, str):
        hashtags = [tag.strip() for tag in hashtags.replace("，", ",").split(",") if tag.strip()]
    external_links = payload.get("external_links", []) or []

    def add(level: str, field: str, code: str, message: str, suggestion: str) -> None:
        issues.append(_issue(_cap_level(level, trusted), field, code, message, suggestion, trusted))

    if not title and rule["platform_id"] != "douyin":
        add("warning", "title", "title_missing",
            "缺少标题。", "先明确作品核心信息，再写一个具体、准确的标题。")

    title_rule = constraints["title"]
    if title:
        if title_rule["max_chars"] is not None and len(title) > title_rule["max_chars"]:
            add("error", "title", "title_too_long",
                f"标题 {len(title)} 字符，超过规则上限 {title_rule['max_chars']}。",
                "压缩背景信息，把主题和最重要的价值前置。")
        if title_rule["min_chars"] is not None and len(title) < title_rule["min_chars"]:
            add("info", "title", "title_too_short",
                f"标题 {len(title)} 字符，少于建议下限 {title_rule['min_chars']}。",
                "补充主题对象或读者收益，避免空洞词语。")

    body_rule = constraints["body"]
    if body:
        if body_rule["max_chars"] is not None and len(body) > body_rule["max_chars"]:
            add("error", "body", "body_too_long",
                f"正文 {len(body)} 字符，超过规则上限 {body_rule['max_chars']}。",
                "拆分长文或删减重复论述。")
        if body_rule["min_chars"] is not None and len(body) < body_rule["min_chars"]:
            add("info", "body", "body_too_short",
                f"正文 {len(body)} 字符，少于建议下限 {body_rule['min_chars']}。",
                "补充背景、关键事实、分析依据或下一步建议。")
    elif rule["platform_id"] != "douyin":
        add("warning", "body", "body_missing",
            "缺少正文。", "补充正文内容后再做平台适配。")

    image_rule = constraints["images"]
    if image_rule["max_count"] is not None and len(images) > image_rule["max_count"]:
        add("error", "images", "image_too_many",
            f"图片 {len(images)} 张，超过规则上限 {image_rule['max_count']}。",
            "删减非必要图片，保留信息量最高的图。")
    for index, image in enumerate(images):
        if not isinstance(image, dict):
            continue
        width = image.get("width")
        height = image.get("height")
        fmt = str(image.get("format", "")).lower()
        size_bytes = image.get("bytes") or image.get("size_bytes")
        if image_rule["allowed_formats"] and fmt and fmt not in image_rule["allowed_formats"]:
            add("warning", "images", "image_format_unsupported",
                f"第 {index + 1} 张图片格式 {fmt} 不在允许列表内。",
                "转换为平台允许的图片格式后再上传。")
        if width is not None and image_rule["max_width"] is not None and width > image_rule["max_width"]:
            add("warning", "images", "image_width_exceeded",
                f"第 {index + 1} 张图片宽度 {width}px 超过上限 {image_rule['max_width']}px。",
                "压缩或裁剪到规则宽度以内。")
        if height is not None and image_rule["max_height"] is not None and height > image_rule["max_height"]:
            add("warning", "images", "image_height_exceeded",
                f"第 {index + 1} 张图片高度 {height}px 超过上限 {image_rule['max_height']}px。",
                "压缩或裁剪到规则高度以内。")
        if size_bytes is not None and image_rule.get("max_bytes") is not None \
                and int(size_bytes) > image_rule["max_bytes"]:
            add("warning", "images", "image_size_exceeded",
                f"第 {index + 1} 张图片体积 {int(size_bytes)}B 超过上限 {image_rule['max_bytes']}B。",
                "压缩图片体积后再上传。")

    hashtag_rule = constraints["hashtags"]
    if hashtag_rule["max_count"] is not None and len(hashtags) > hashtag_rule["max_count"]:
        add("warning", "hashtags", "too_many_hashtags",
            f"话题标签 {len(hashtags)} 个，超过规则上限 {hashtag_rule['max_count']}。",
            "只保留与内容最相关的少数话题标签。")

    link_rule = constraints["external_links"]
    if external_links and link_rule["allowed"] is False:
        add("error", "external_links", "external_link_not_allowed",
            "该平台规则不允许在正文放置外链。",
            "移除外链，或按平台允许的方式引导读者。")

    summary = {
        "issue_count": len(issues),
        "errors": sum(i["level"] == "error" for i in issues),
        "warnings": sum(i["level"] == "warning" for i in issues),
        "infos": sum(i["level"] == "info" for i in issues),
    }
    return {
        "platform": rule["platform_id"],
        "label": rule["label"],
        "rules_trusted": trusted,
        "needs_verification": rule["needs_verification"],
        "source_url": rule["source_url"],
        "verified_date": rule["verified_date"],
        "ai_labeling": rule.get("ai_labeling", {"note": ""}),
        "issues": issues,
        "summary": summary,
        "limitations": [
            "规则库未回填官方字符/图片/数量上限时，对应校验不发声；不要把缺失限制理解为“无限制”。",
            "不可信（待复核）规则命中超限只会给出 warning，不会给出 error。",
            "本校验为结构化检查，不代表平台官方审核，也不做事实核验。",
        ],
    }
