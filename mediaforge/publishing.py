"""Compliant, platform-aware manual publishing checklists."""
from __future__ import annotations

from .platforms import get_platform_profile
from . import publish_state


COMMON_STEPS = [
    "核对标题、正文中的事实、数字、日期、价格和版本信息；不确定内容先删除或明确标注。",
    "逐条打开来源原文，确认引用上下文、发布时间和来源独立性；保留必要的出处说明。",
    "确认图片、字体、音乐、商标和转载内容具有可用授权；删除未经许可的素材。",
    "检查是否包含个人隐私、联系方式、内部资料或不应公开的信息。",
    "检查标题与正文一致，不使用无法证明的绝对化、保证性或误导性表述。",
    "在目标平台的发布预览中检查排版、换行、链接、图片顺序、封面裁切和移动端可读性。",
    "确认账号、可见范围、定时设置、原创/转载声明及平台要求的内容标识。",
    "发布后回到平台页面确认实际状态；保存作品链接和平台返回的作品标识。",
]


PLATFORM_STEPS = {
    "wechat": [
        "检查公众号标题、摘要、封面图和正文首屏在微信移动端预览中的效果。",
        "确认正文图片已按公众号编辑器要求上传，图片清晰且顺序正确。",
        "区分保存草稿、提交发布任务和实际发布成功；以公众号后台状态为准。",
    ],
    "xiaohongshu": [
        "逐页检查图卡文字是否清晰、字号是否适合手机阅读，首图能否准确概括内容。",
        "确认笔记标题、正文、地点/商品信息和话题标签真实且彼此一致。",
        "避免把未实际体验的内容写成亲测、测评或个人经历。",
    ],
    "douyin": [
        "逐张检查图文图片顺序、清晰度、封面效果及配文与图片的一致性。",
        "确认作品可见范围和账号选择；提交后注意区分审核中与公开可见。",
        "在抖音创作者中心核对最终作品状态，不把提交受理当作审核通过。",
    ],
    "weibo": [
        "检查主文案是否完整，话题标签是否准确，外链是否可正常打开。",
        "确认转述的实时消息、数字和截图有可追溯来源。",
    ],
    "baijiahao": [
        "检查标题、导语、正文层级和封面是否匹配，避免关键词堆砌。",
        "核对引用、转载和图片来源，按平台要求填写原创或转载声明。",
    ],
    "zhihu": [
        "确认开头直接回答问题，论证、案例、数据和个人观点清楚区分。",
        "检查参考资料是否能支持对应论点，补充必要的限制条件与反例。",
        "避免无关引流、重复营销或把未经验证的经验包装成普遍结论。",
    ],
    "toutiao": [
        "检查标题、导语、封面和正文是否准确对应，避免夸张标题党。",
        "确认图片和引用素材来源，核对平台对内容类型及发布权限的要求。",
    ],
}


def build_manual_checklist(platform: str) -> dict:
    profile = get_platform_profile(platform)
    steps = COMMON_STEPS + PLATFORM_STEPS[profile["id"]]
    return {
        "platform": profile["id"],
        "platform_label": profile["label"],
        "title": f"{profile['label']}发布前检查清单",
        "steps": steps,
        "notice": "这是人工发布辅助清单，不代表平台官方审核规则，也不会代替平台预览、权限检查或发布状态确认。",
    }


def checklist_to_markdown(checklist: dict) -> str:
    lines = [
        f"# {checklist['title']}",
        "",
        f"> {checklist['notice']}",
        "",
        *[f"- [ ] {step}" for step in checklist["steps"]],
        "",
        "---",
        "DSH MediaForge · Manual Publishing Checklist",
        "",
    ]
    return "\n".join(lines)


def plan_publish_transition(current: str, target: str) -> dict:
    """校验一次发布状态迁移是否合法（领域层状态机，不改既有数据库状态取值）。"""
    return publish_state.transition_plan(current, target)


def assert_publish_transition(current: str, target: str) -> str:
    """执行迁移判定，非法时抛 :class:`publish_state.InvalidTransition`，成功返回新状态。"""
    return publish_state.transition(current, target)


def publication_state_summary() -> list[dict]:
    """返回规范化发布状态及其说明，供 UI / 清单展示。"""
    return [
        {"state": state, "description": publish_state.describe(state),
         "terminal": publish_state.is_terminal(state)}
        for state in publish_state.ALL_STATES
    ]
