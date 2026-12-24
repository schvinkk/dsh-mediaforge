"""Editable platform output contracts for copy-ready variants.

These are editorial structures, not claims about current platform character limits or API rules.
"""
from __future__ import annotations


PLATFORM_PROFILES = {
    "wechat": {
        "label": "微信公众号",
        "format": "长篇公众号文章",
        "structure": "提供标题候选、摘要、导语、清晰小标题、完整正文、结尾和来源列表。",
        "style": "信息密度高、逻辑完整、适合连续阅读；避免夸张标题和空洞分段。",
    },
    "xiaohongshu": {
        "label": "小红书",
        "format": "图文笔记与卡片脚本",
        "structure": "提供封面标题候选、开头钩子、短段落正文、5至8页图卡脚本（每页标题与要点）、结尾互动问题和话题标签。",
        "style": "具体、易读、有场景感；避免虚假体验、虚构亲测和无依据种草。",
    },
    "douyin": {
        "label": "抖音",
        "format": "图文/短视频内容包",
        "structure": "提供开场钩子、分镜或图卡序列、每段画面说明、字幕/旁白、发布配文和话题标签。",
        "style": "节奏清楚、开头直接；不制造误导性悬念，不虚构人物经历。",
    },
    "weibo": {
        "label": "微博",
        "format": "短内容与话题",
        "structure": "提供一条主文案、一个补充信息点、可选话题标签和来源链接。",
        "style": "简洁、重点突出；不要把未经核实的传闻写成事实。",
    },
    "baijiahao": {
        "label": "百度百家号",
        "format": "资讯/观点文章",
        "structure": "提供标题候选、导语、分段正文、背景说明、结论和来源列表。",
        "style": "事实与评论分开，避免重复堆砌关键词。",
    },
    "zhihu": {
        "label": "知乎",
        "format": "问答式深度内容",
        "structure": "以明确问题切入，给出结论摘要、分层论证、案例/证据、限制条件和参考来源。",
        "style": "重视论证过程和反例，不以个人权威替代证据。",
    },
    "toutiao": {
        "label": "今日头条",
        "format": "资讯/解读文章",
        "structure": "提供标题候选、导语、分段正文、背景和来源说明。",
        "style": "易读、结构清晰，避免标题党和无来源数字。",
    },
}


def get_platform_profile(platform: str) -> dict:
    key = platform.strip().lower()
    if key not in PLATFORM_PROFILES:
        raise ValueError("Unsupported platform. Choose one of: " + ", ".join(PLATFORM_PROFILES))
    return {"id": key, **PLATFORM_PROFILES[key]}


def list_platform_profiles() -> list[dict]:
    return [{"id": key, **value} for key, value in PLATFORM_PROFILES.items()]
