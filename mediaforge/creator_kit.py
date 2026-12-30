"""ContentKit: turn one rough idea into a complete, editable publishing kit.

Works completely offline (deterministic local writer) and can be paired with any
OpenAI-compatible model when the user has configured one.  The kit bundles title
candidates, cover title, hooks, outline, draft, summary, card points, hashtags,
first comment and platform publishing tips.
"""
from __future__ import annotations

import re

from .local_writer import (
    _clip_at_boundary,
    _first_sentence,
    _parse_markdown,
    _short_title,
    _strip_inline_markdown,
    _summary_matches_title,
    build_local_platform_variant,
)
from .platforms import PLATFORM_PROFILES, get_platform_profile


GOAL_OPTIONS = [
    {"id": "tutorial", "label": "干货教程", "hint": "教读者一步一步做成某件事"},
    {"id": "opinion", "label": "观点评论", "hint": "说清你的判断、理由和边界"},
    {"id": "story", "label": "经验复盘", "hint": "讲清起因、过程和得到的教训"},
    {"id": "checklist", "label": "清单盘点", "hint": "把要点列成能收藏、能照做的清单"},
]

GOAL_ALIASES = {
    "tutorial": "tutorial", "教程": "tutorial", "干货": "tutorial", "guide": "tutorial", "howto": "tutorial",
    "opinion": "opinion", "观点": "opinion", "评论": "opinion", "commentary": "opinion",
    "story": "story", "复盘": "story", "故事": "story", "经验": "story", "experience": "story",
    "checklist": "checklist", "清单": "checklist", "盘点": "checklist", "list": "checklist",
}

GOAL_STRUCTURES = {
    "tutorial": ("为什么值得做", "具体步骤", "容易踩的坑"),
    "opinion": ("先说结论", "理由和依据", "边界与反例"),
    "story": ("事情是怎么开始的", "过程里的关键转折", "结果和反思"),
    "checklist": ("先说结论", "可以直接照着做的清单", "最后提醒"),
}

GOAL_TITLES = {
    "tutorial": [
        "{short}：{n} 个能马上用的小方法",
        "关于「{short}」，先搞懂这 {n} 件事",
        "「{short}」的完整做法：从入门到上手",
        "「{short}」怎么办？一篇讲清思路和步骤",
        "「{short}」｜一篇讲清楚",
    ],
    "opinion": [
        "「{short}」：我的看法和 {n} 个理由",
        "关于「{short}」，别急着下结论，先看清这 {n} 点",
        "「{short}」背后，真正值得讨论的是什么",
        "换个角度看「{short}」：我的判断和依据",
        "「{short}」｜边界、反例与判断",
    ],
    "story": [
        "「{short}」：一次复盘和 {n} 条教训",
        "从踩坑到解决：我的「{short}」记录",
        "关于「{short}」，我总结出这 {n} 条经验",
        "如果重来一次，我会这样面对「{short}」",
        "「{short}」｜过程、结果和反思",
    ],
    "checklist": [
        "「{short}」清单｜{n} 条照着做就行",
        "收藏版：「{short}」的 {n} 个关键检查项",
        "关于「{short}」，先存下这份清单",
        "「{short}」：从入门到检查一次看懂",
        "「{short}」的避坑清单",
    ],
}

GOAL_FALLBACK_PARAGRAPHS = {
    "tutorial": [
        ("先确认你卡在哪一步", "写下最近一次遇到这个问题的具体场景：当时在做什么、卡了多久、试过什么方法、结果如何。把模糊的困扰变成一个具体问题。"),
        ("拆成一个马上能做的小步骤", "挑一件 10 分钟内能完成的事，今天先做一次，并记录结果。行动越小，越容易知道方法到底有没有用。"),
        ("复盘时只改一个变量", "问自己三件事：哪一步有效？哪一步卡住了？下一次只调整哪一个变量？不要一次推翻全部做法。"),
    ],
    "opinion": [
        ("先把事实和观点分开", "列出你确定知道的事实、你推测的部分，以及你还没查证的信息。观点可以有立场，但依据要能被别人核对。"),
        ("把理由讲具体", "每一条理由都配一个例子、数据或可验证的观察。少用“大家都知道”“肯定”这类无法检验的表达。"),
        ("主动说出边界", "补充一个反例或你不确定的情况。承认适用范围不会削弱说服力，反而让判断更可信。"),
    ],
    "story": [
        ("交代清楚起点", "故事开始时，你的处境、目标或困惑是什么？让读者知道“为什么这件事重要”。"),
        ("讲出关键转折", "中间发生了什么变化？你当时怎么判断、怎么做的？少写流水账，多写决定性的两三个瞬间。"),
        ("说清教训而不是口号", "结果如何？如果重来一次，你会在哪一步做得不同？只留下能给别人参考的经验。"),
    ],
    "checklist": [
        ("先给出使用场景", "说明这份清单适合谁、在什么阶段使用，以及哪些情况不适用。读者越容易判断自己要不要收藏。"),
        ("每条都写成能勾选的动作", "把“注意细节”改成“先收走桌面上的分心物，再设定 25 分钟计时”。每条只包含一个可以确认的动作。"),
        ("提醒最容易被忽略的一项", "最后挑出最容易出错的一条，解释原因，并给出出问题时的补救办法。"),
    ],
}

GOAL_CLOSINGS = {
    "tutorial": "先把最小的那一步做完，再回来看要不要加码。你在哪一步卡住了？欢迎在评论区说说具体情况。",
    "opinion": "以上是我的判断和理由，也欢迎你补充反例：你同意哪一点，又不同意哪一点？",
    "story": "这就是我这次的全部复盘。如果你也经历过类似的事，你会怎么选？评论区聊聊。",
    "checklist": "建议先收藏，真正用的时候逐条勾选。你觉得还应该补上哪一条？",
}

PLATFORM_TIPS = {
    "xiaohongshu": [
        "封面标题尽量控制在 16 字以内，首屏就让人知道这篇讲什么。",
        "正文用短段落，每段只讲一个点；图卡页数建议 5 至 8 页。",
        "发布前核对话题标签、图片清晰度和是否误写“亲测”“第一”。",
    ],
    "wechat": [
        "标题和摘要要能独立成立，摘要在分享卡片里会单独显示。",
        "正文保留清晰小标题和分段，首屏不要堆太长。",
        "封面按 2.35:1 检查裁切，正文图片记得在公众号后台重新上传。",
    ],
    "douyin": [
        "开头三秒直接给结论或冲突，不要铺垫太久。",
        "图文逐张检查顺序，封面和配文说的是同一件事。",
        "发布后区分“审核中”和“公开可见”，以创作者中心状态为准。",
    ],
    "weibo": [
        "把最值得转发的信息放在第一句，正文不要超过阅读耐心。",
        "话题标签只留最相关的 1 至 2 个。",
        "引用他人内容时保留来源链接和发布时间。",
    ],
    "baijiahao": [
        "标题、导语和正文保持同一主题，避免关键词堆砌。",
        "事实与评论分开写，引用素材注明出处。",
        "按平台要求填写原创或转载声明。",
    ],
    "zhihu": [
        "开头直接回答问题，再展开论证。",
        "案例、数据和观点分开，限制条件和反例要写清楚。",
        "参考资料逐条核对，避免无关引流。",
    ],
    "toutiao": [
        "标题准确对应正文，不做夸张标题党。",
        "导语用两三句话交代背景和结论。",
        "图片和引用素材核对来源与发布权限。",
    ],
}

STOP_TAGS = {
    "为什么", "怎么", "如何", "关于", "一个", "这个", "那个", "我们", "你们", "他们",
    "可以", "什么", "到底", "总是", "真的", "不是", "就是", "有没有", "怎么才能", "一篇",
}


def normalize_goal(value: object) -> str:
    key = str(value or "").strip().lower()
    if key in GOAL_ALIASES:
        return GOAL_ALIASES[key]
    for option in GOAL_OPTIONS:
        if str(value or "").strip() == option["label"]:
            return option["id"]
    return "tutorial"


def parse_notes(value: object, limit: int = 8) -> list[str]:
    """Split a notes blob into clean, short lines for the structured writer."""
    text = str(value or "").replace("\r\n", "\n").replace("\r", "\n")
    pieces: list[str] = []
    for raw in text.split("\n"):
        line = re.sub(r"^\s*(?:[-*•·—]+|\d+[.、)）]|[（(]\d+[）)])\s*", "", raw).strip()
        if not line:
            continue
        line = _strip_inline_markdown(line)
        line = re.sub(r"\s+", " ", line)
        if len(line) <= 120:
            pieces.append(line)
            continue
        # A single long paragraph: split at sentence punctuation, keeping chunks readable.
        chunk = ""
        for char in line:
            chunk += char
            if len(chunk) >= 96 and char in "。！？；!?;":
                pieces.append(chunk.strip())
                chunk = ""
        if chunk.strip():
            pieces.append(chunk.strip())
    result: list[str] = []
    for piece in pieces:
        clipped = _clip_at_boundary(piece, 140)
        if clipped and clipped not in result:
            result.append(clipped)
        if len(result) >= limit:
            break
    return result


def _distribute(items: list[str]) -> list[list[str]]:
    count = len(items)
    if count == 0:
        return [[], [], []]
    if count == 1:
        return [[], [items[0]], []]
    if count == 2:
        return [[items[0]], [items[1]], []]
    if count == 3:
        return [[items[0]], [items[1]], [items[2]]]
    middle = max(1, (count + 1) // 2)
    return [items[:1], items[1:middle], items[middle:]]


def _title_subject(idea: str) -> str:
    """Strip interrogative wrappers so titles do not read '为什么…：6 个方法'."""
    clean = str(idea or "").strip().rstrip("？?！!。")
    clean = re.sub(r"^(为什么|为何|怎么|如何|怎样|关于)+", "", clean).strip()
    clean = clean.strip("「」《》\"")
    return _short_title(clean or idea, 14)


def _structured_sections(material: list[str], goal: str) -> list[tuple[str, list[str]]]:
    """Build final section groups. material[0] is used as the opening lead."""
    headings = GOAL_STRUCTURES[goal]
    fallback = GOAL_FALLBACK_PARAGRAPHS[goal]
    remaining = list(material[1:]) if material else []
    if len(remaining) >= 2:
        groups = _distribute(remaining)
        sections: list[tuple[str, list[str]]] = []
        for index, (heading, group) in enumerate(zip(headings, groups), start=1):
            if group:
                sections.append((f"{_section_number(index)} {heading}", list(group)))
        return sections
    sections = [
        (f"{_section_number(index)} {heading}", [paragraph])
        for index, (heading, paragraph) in enumerate(fallback, start=1)
    ]
    if remaining:
        heading, points = sections[1]
        sections[1] = (heading, points + [remaining[0]])
    return sections


def _section_number(index: int) -> str:
    return f"{index:02d}"


def _titles(idea: str, goal: str, material: list[str]) -> list[str]:
    short = _title_subject(idea)
    # Keep the promised number of methods honest: it should match the number
    # of concrete material points the reader will actually find in the draft.
    count = max(3, min(6, len(material))) if material else 3
    templates = GOAL_TITLES[goal]
    raw = [idea] + [template.format(short=short, n=count) for template in templates]
    result: list[str] = []
    for item in raw:
        clean = _strip_inline_markdown(item).strip().strip("《》")
        clean = clean.rstrip("。！!，,；;")
        if clean and clean not in result:
            result.append(_clip_at_boundary(clean, 34))
        if len(result) >= 5:
            break
    return result


def _hooks(idea: str, material: list[str]) -> list[str]:
    short = _title_subject(idea)
    raw = []
    if material:
        raw.append(material[0])
    lead_idea = str(idea or "").strip().rstrip("？?！!。，,；;：: ")
    raw.extend([
        f"关于「{short}」，这篇把能落地的做法一次讲清楚。",
        f"你是不是也遇到过：{lead_idea}？",
        f"不绕弯子，直接说{short}最关键的几步。",
    ])
    result: list[str] = []
    for item in raw:
        clean = _clip_at_boundary(_strip_inline_markdown(item).strip(), 62)
        if clean and clean not in result:
            result.append(clean)
        if len(result) >= 3:
            break
    return result


def _hashtags(idea: str, profile: dict | None, goal: str, platform_id: str) -> list[str]:
    words: list[str] = []
    profile_keywords = (profile or {}).get("keywords") or []
    if isinstance(profile_keywords, str):
        profile_keywords = re.split(r"[,，、\n]+", profile_keywords)
    for raw in profile_keywords:
        word = re.sub(r"[#\s]+", "", str(raw or ""))
        if 2 <= len(word) <= 12 and word not in words:
            words.append(word)
    cleaned = _strip_inline_markdown(idea)
    cleaned = re.sub(r"[？?！!。，,；;：:｜|、“”\"'（）()《》\s]+", " ", cleaned)
    cleaned = re.sub(r"^(为什么|怎么|如何|关于|一篇|聊聊|说说|看懂)+", "", cleaned).strip()
    for part in re.split(r"\s+", cleaned):
        if 2 <= len(part) <= 12 and part not in STOP_TAGS and part not in words:
            words.append(part)
        elif len(part) > 12:
            for piece in re.findall(r"[A-Za-z0-9]{2,12}|[\u4e00-\u9fff]{2,8}", part):
                if piece not in STOP_TAGS and piece not in words:
                    words.append(piece)
        if len(words) >= 5:
            break
    if len(words) < 3:
        goal_label = next((o["label"] for o in GOAL_OPTIONS if o["id"] == goal), "内容创作")
        for fallback in (goal_label, "内容创作", f"{get_platform_profile(platform_id)['label']}笔记"):
            if fallback not in words:
                words.append(fallback)
            if len(words) >= 4:
                break
    return [f"#{word}" for word in words[:6]]


def _outline(material: list[str], goal: str) -> list[dict]:
    return [
        {"heading": heading, "points": list(points)}
        for heading, points in _structured_sections(material, goal)
    ]


def _build_body(idea: str, material: list[str], goal: str) -> str:
    short = _short_title(idea, 16)
    lines = [f"# {idea}", ""]
    if material:
        lead = material[0]
        if len(material) == 1:
            lead = f"关于「{short}」，先把最核心的一点说清楚：{material[0]}"
        lines.extend([_clip_at_boundary(lead, 130), ""])
    else:
        lines.extend([
            f"关于「{idea}」，先把结论摆在前面：{_first_sentence(GOAL_CLOSINGS[goal], 60)}",
            "",
        ])
    for heading, points in _structured_sections(material, goal):
        lines.extend([f"## {heading}", ""])
        for point in points:
            lines.extend([point, ""])
    if material:
        lines.extend([GOAL_CLOSINGS[goal], ""])
    else:
        lines.extend([
            "上面给出的是一个可以继续填写的写作骨架：把每一节换成你自己的经历、数据或例子，文章就会从“框架”变成“你的内容”。",
            "",
        ])
    return "\n".join(lines)


def _card_points(material: list[str], outline: list[dict], goal: str) -> list[str]:
    raw: list[str] = []
    for item in material:
        raw.append(item)
    if not raw:
        for section in outline:
            raw.extend(section.get("points") or [])
    if not raw:
        raw = [paragraph for _, paragraph in GOAL_FALLBACK_PARAGRAPHS[goal]]
    result: list[str] = []
    for item in raw:
        clean = _clip_at_boundary(_strip_inline_markdown(item).strip(), 48)
        clean = clean.rstrip("。！？；，,.!?;：:").strip()
        if clean and clean not in result:
            result.append(clean)
        if len(result) >= 6:
            break
    return result


def build_local_content_kit(idea: object, notes: object = "", platform: object = "wechat",
                            goal: object = "tutorial", tone: object = "",
                            profile: dict | None = None) -> dict:
    """Deterministically turn an idea + notes into a structured publishing kit."""
    idea_clean = _strip_inline_markdown(str(idea or "")).strip()
    idea_clean = re.sub(r"\s+", " ", idea_clean).strip("《》")
    if len(idea_clean) < 4:
        raise ValueError("请先写一句完整的内容想法（至少 4 个字）。")
    idea_clean = _clip_at_boundary(idea_clean, 60)
    platform_profile = get_platform_profile(str(platform or "wechat"))
    platform_id = platform_profile["id"]
    goal_id = normalize_goal(goal)
    goal_label = next(option["label"] for option in GOAL_OPTIONS if option["id"] == goal_id)
    material = parse_notes(notes, limit=8)
    tone_clean = str(tone or "").strip() or str((profile or {}).get("tone") or "").strip() or "真诚、清楚、不端着"
    titles = _titles(idea_clean, goal_id, material)
    hooks = _hooks(idea_clean, material)
    outline = _outline(material, goal_id)
    body = _build_body(idea_clean, material, goal_id)
    short = _short_title(idea_clean, 16)
    lead = material[0] if material else f"围绕「{short}」的{goal_label}：{hooks[-1]}"
    summary = _clip_at_boundary(_first_sentence(lead, 100), 100)
    card_points = _card_points(material, outline, goal_id)
    tags = _hashtags(idea_clean, profile, goal_id, platform_id)
    closing = GOAL_CLOSINGS[goal_id]
    first_comment = (
        f"补充一句：这篇是基于我的整理和思考，涉及具体数据、政策或价格时，请以官方或一手来源为准。"
        f"你还有哪些关于「{short}」的问题？"
    )
    return {
        "idea": idea_clean,
        "platform": platform_id,
        "platform_label": platform_profile["label"],
        "goal": goal_id,
        "goal_label": goal_label,
        "tone": tone_clean,
        "mode": "local",
        "material": material,
        "titles": titles,
        "cover_title": _short_title(idea_clean, 18),
        "hooks": hooks,
        "outline": outline,
        "draft_title": idea_clean,
        "draft_markdown": body,
        "summary": summary,
        "card_points": card_points,
        "hashtags": tags,
        "closing": closing,
        "first_comment": first_comment,
        "publish_tips": PLATFORM_TIPS.get(platform_id, PLATFORM_TIPS["wechat"]),
        "used_ai": False,
    }


def enrich_kit_with_ai_draft(kit: dict, title: str, draft_markdown: str) -> dict:
    """Merge an AI-written draft into the deterministic kit without losing structure."""
    clean_title = _strip_inline_markdown(str(title or "")).strip() or kit["draft_title"]
    clean_title = _clip_at_boundary(clean_title, 44)
    body = str(draft_markdown or "").strip()
    if not body:
        return kit
    parsed = _parse_markdown(body, clean_title)
    if parsed.get("title") and not body.lstrip().startswith("# "):
        body = f"# {clean_title}\n\n{body}"
        parsed = _parse_markdown(body, clean_title)
    content_lines = [entry.get("text") or "" for entry in (parsed.get("content_lines") or [])]
    titles = [clean_title]
    for candidate in kit.get("titles", []):
        if candidate not in titles:
            titles.append(candidate)
    hooks = list(kit.get("hooks", []))
    if content_lines:
        first_line = _clip_at_boundary(_strip_inline_markdown(content_lines[0]).strip(), 62)
        if first_line and first_line not in hooks:
            hooks.insert(0, first_line)
    hooks = hooks[:3]
    points: list[str] = []
    for line in content_lines:
        clean = _clip_at_boundary(_strip_inline_markdown(line).strip(), 48)
        clean = clean.rstrip("。！？；，,.!?;：:").strip()
        if len(clean) >= 8 and clean not in points:
            points.append(clean)
        if len(points) >= 6:
            break
    if len(points) < 3:
        for candidate in kit.get("card_points", []):
            if candidate not in points:
                points.append(candidate)
    kit.update({
        "mode": "ai",
        "used_ai": True,
        "draft_title": clean_title,
        "draft_markdown": body,
        "titles": titles[:5],
        "cover_title": _short_title(clean_title, 20),
        "hooks": hooks,
        "summary": _clip_at_boundary(_first_sentence(content_lines[0], 100), 100)
        if content_lines else kit.get("summary", ""),
        "card_points": points[:6],
    })
    return kit


__all__ = [
    "GOAL_OPTIONS",
    "GOAL_ALIASES",
    "PLATFORM_PROFILES",
    "normalize_goal",
    "parse_notes",
    "build_local_content_kit",
    "enrich_kit_with_ai_draft",
]
