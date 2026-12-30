"""Local, deterministic writing helpers that work without any AI provider.

These outputs are editorial scaffolds derived only from collected sources and the
creator's own draft. They never invent facts or claim to be AI-written; every
placeholder is explicit so the creator can verify and fill it in.
"""
from __future__ import annotations

import html
import re


def _one_line(value: object, limit: int = 160) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return text if len(text) <= limit else text[: max(1, limit - 1)].rstrip() + "…"


def _trim_url(url: str) -> str:
    return re.sub(r"[),.;，。；）]+$", "", (url or "").strip())


def _extract_urls(text: str, limit: int = 8) -> list[str]:
    seen: list[str] = []
    for match in re.findall(r"https?://[^\s<>()\"']+", text or ""):
        clean = _trim_url(match)
        if clean and clean not in seen:
            seen.append(clean)
        if len(seen) >= limit:
            break
    return seen


def _strip_inline_markdown(text: str) -> str:
    text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", text or "")
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1（\2）", text)
    text = re.sub(r"[`*_~]+", "", text)
    return text.strip()


_LOW_SIGNAL_SECTION_HINTS = (
    "写给谁", "发布前核对", "核对清单", "参考来源", "写作提示",
    "已采集来源", "已采集到的信息", "补充写作要求",
)
_PLACEHOLDER_TAG_RE = re.compile(r"^\[(?:场景|问题|路标|一句话结论|建议一|建议二|边界|待补充|待核实)\]\s*")


def _clean_source_summary(value: object, limit: int = 220) -> str:
    """Strip HTML, tracking/promo tails and truncation noise from an RSS summary."""
    text = html.unescape(str(value or ""))
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", text, flags=re.I | re.S)
    text = re.sub(r"<[^>]*>?", " ", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"&nbsp;|&#160;", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    for marker in ("立刻前往", "前往购买", "点击下载", "扫码关注", "关注我们"):
        index = text.find(marker)
        if index == 0:
            text = ""
            break
        if index > 8:
            text = text[:index].rstrip(" ，。；;")
    text = re.sub(r"(?:…|\.\.\.)+$", "", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip(" ，。；;") + "…"
    return text


def _summary_matches_title(title: str, summary: str) -> bool:
    """Cheap overlap check so an unrelated feed blurb is not presented as article facts."""
    if not title or not summary:
        return False
    tokens = [w for w in re.findall(r"[0-9A-Za-z]{3,}", title.lower())]
    for run in re.findall(r"[一-龥]{2,}", title):
        tokens.extend(run[i:i + 2] for i in range(max(0, len(run) - 1)))
    haystack = summary.lower()
    return any(token in haystack for token in tokens)


def _short_date(value: object) -> str:
    text = str(value or "").strip()
    match = re.match(r"(\d{4}-\d{2}-\d{2})", text)
    return match.group(1) if match else (text or "发布时间未知")


def _cjk_spaced(name: str) -> str:
    return name if re.search(r"[一-龥]$", name) else f"{name} "


def _clip_at_boundary(text: str, limit: int) -> str:
    """Clip at a punctuation/space boundary instead of cutting a word in half."""
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(text) <= limit:
        return text
    head = text[: max(1, limit - 1)].rstrip()
    floor = max(4, int(len(head) * 0.55))
    for sep in ("。", "！", "？", "；", "，", "：", "、", "｜", "|", " "):
        index = head.rfind(sep)
        if index >= floor:
            head = head[:index].rstrip("，、；： ")
            break
    return head.rstrip("，、；： ") + "…"


def _first_sentence(text: object, limit: int = 80) -> str:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return ""
    match = re.match(r"(.+?[。！？!?])", clean)
    first = match.group(1) if match else clean
    return first if len(first) <= limit else _clip_at_boundary(first, limit)


def _clean_draft_line(raw: str) -> str:
    """Turn one Markdown line into plain editable copy, skipping scaffolding noise."""
    line = (raw or "").strip()
    if not line or line.startswith(">") or line.startswith("|"):
        return ""
    if re.fullmatch(r"[-*_=:\s]{3,}", line):
        return ""
    if re.match(r"^[-*+]\s*\[[ xX]\]", line):
        return ""
    line = re.sub(r"^(?:[-*+]|\d+[.)、])\s*", "", line)
    if line.startswith(">"):
        return ""
    if any(token in line for token in ("[待补充]", "[待核实]", "______", "____", "[场景]", "[路标]", "[数字/日期")):
        return ""
    if re.match(r"^待(?:补充|核实)[：:]", line):
        return ""
    line = _PLACEHOLDER_TAG_RE.sub("", line)
    line = _strip_inline_markdown(line)
    line = re.sub(r"\s+", " ", line).strip()
    if len(line) < 6 or re.fullmatch(r"https?://\S+", line):
        return ""
    if re.fullmatch(r"(?:原文|来源|链接|参考)[：:]\s*https?://\S+", line):
        return ""
    return line


def _content_lines_from_sections(sections: list[dict]) -> list[dict]:
    lines: list[dict] = []
    seen: set[str] = set()
    for section in sections:
        heading = section.get("heading") or ""
        if heading and any(hint in heading for hint in _LOW_SIGNAL_SECTION_HINTS):
            continue
        for paragraph in section.get("paragraphs") or []:
            for raw_line in re.split(r"\n+", paragraph):
                clean = _clean_draft_line(raw_line)
                if not clean or clean in seen:
                    continue
                seen.add(clean)
                lines.append({"heading": heading, "text": clean})
    return lines


def _parse_markdown(markdown: str, fallback_title: str) -> dict:
    lines = (markdown or "").splitlines()
    title = _one_line(fallback_title, 120) or "未命名草稿"
    start = 0
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        if line.lstrip().startswith("# ") and not line.lstrip().startswith("## "):
            title = _one_line(_strip_inline_markdown(line.lstrip()[2:]), 120) or title
            start = index + 1
        break
    sections: list[dict] = [{"heading": "", "lines": []}]
    for line in lines[start:]:
        stripped = line.strip()
        if re.match(r"^#{2,4}\s+", stripped):
            sections.append({"heading": _one_line(_strip_inline_markdown(stripped.split(None, 1)[1]), 80), "lines": []})
        else:
            sections[-1]["lines"].append(line.rstrip())
    cleaned: list[dict] = []
    for section in sections:
        paragraphs = [part.strip() for part in "\n".join(section["lines"]).split("\n\n") if part.strip()]
        if section["heading"] or paragraphs:
            cleaned.append({"heading": section["heading"], "paragraphs": paragraphs})
    paragraphs = [p for section in cleaned for p in section["paragraphs"]]
    plain_paragraphs = [_strip_inline_markdown(p) for p in paragraphs if _strip_inline_markdown(p)]
    # Drop markdown table separator noise and pure horizontal rules from plain text.
    plain_paragraphs = [p for p in plain_paragraphs if not re.fullmatch(r"[-| :]+", p)]
    content_lines = _content_lines_from_sections(cleaned)
    summary = _one_line(content_lines[0]["text"], 150) if content_lines else ""
    return {"title": title, "sections": cleaned, "paragraphs": plain_paragraphs,
            "content_lines": content_lines, "summary": summary or title,
            "urls": _extract_urls(markdown)}


def build_local_outline(topic: dict, brief: dict, profile: dict | None = None) -> dict:
    """Create a source-grounded outline draft without calling an AI model.

    The copy sections read like a short editable draft; evidence, checklist and
    writing hints live in separate sections that local platform adapters skip.
    """
    profile = profile or {}
    raw_title = _one_line(topic.get("title") or "未命名选题", 70)
    angle = _one_line(topic.get("suggested_angle") or "从已采集来源出发，补充你的观察与判断。", 180)
    audience = _one_line(profile.get("audience") or "你的目标读者", 60)
    niche = _one_line(profile.get("niche") or "你的赛道", 60)
    tone = _one_line(profile.get("tone") or "清晰、具体、有判断", 60)
    keywords = [str(k).strip() for k in (profile.get("keywords") or []) if str(k).strip()][:5]
    sources = list((brief or {}).get("sources") or [])
    source_count = int((brief or {}).get("source_count") or len(sources) or 0)
    short = _short_title(raw_title, 18)

    opening: list[str] = []
    body_points: list[str] = []
    if sources:
        first = sources[0]
        name = _one_line(first.get("source_name") or "来源", 30)
        spaced = _cjk_spaced(name)
        stitle = _one_line(first.get("title") or raw_title, 90)
        date = _short_date(first.get("published_at"))
        ssum = _clean_source_summary(first.get("summary"))
        relevant = _summary_matches_title(stitle, ssum)
        if relevant:
            opening.append(f"最近，{spaced}发布了《{stitle}》。先别急着下结论，先把原文里的关键事实核清楚。")
            body_points.append(f"据{spaced}发布的信息，《{stitle}》提到：{_one_line(ssum, 170)}")
        elif ssum:
            opening.append(f"最近，{spaced}发布了《{stitle}》。这条 RSS 摘要和标题关联较弱，具体信息还需要打开原文核对。")
            body_points.append(f"{spaced}在 {date} 发布了《{stitle}》。RSS 摘要写的是「{_one_line(ssum, 90)}」，与标题关联较弱，请以原文为准。")
        else:
            opening.append(f"最近，{spaced}发布了《{stitle}》。目前摘要信息较少，具体内容请打开原文查看。")
            body_points.append(f"{spaced}在 {date} 发布了《{stitle}》，目前没有可用摘要，请打开原文核对。")
        if len(sources) > 1:
            second = sources[1]
            name2 = _one_line(second.get("source_name") or "另一来源", 30)
            spaced2 = _cjk_spaced(name2)
            stitle2 = _one_line(second.get("title") or raw_title, 80)
            ssum2 = _clean_source_summary(second.get("summary"))
            if ssum2 and _summary_matches_title(stitle2, ssum2):
                body_points.append(f"{spaced2}也发布了《{stitle2}》，可作为交叉核对来源：{_one_line(ssum2, 100)}")
            else:
                body_points.append(f"{spaced2}也发布了《{stitle2}》，可打开原文确认是否报道同一件事、能否互相印证。")
    else:
        opening.append(f"关于「{raw_title}」，目前还没有采集到结构化来源。先补齐一手资料，再动笔写具体事实。")
        body_points.append("先找一手资料：事件原始公告、当事人回应或权威媒体报道，至少找两个独立来源互相核对。")

    opening.append(f"如果你正在关注「{niche}」，可以把它当作一个观察样本：先看事实，再判断它是否值得跟进。")
    body_points.append(f"和「{niche}」的关系：对{audience}来说，可以先想清楚这件事会不会影响你的日常选择，以及还需要补哪一块信息才能判断。")
    body_points.append("动手之前，先打开原文核对时间、数字和适用条件；如果只有单一来源，把「来源怎么说」和「我的判断」分开写，不急着下结论。")
    closing = f"说到底，「{short}」值不值得关注，取决于它能不能经得起原文核对，也取决于它和你的实际场景有没有关系。你怎么看？"

    lines: list[str] = [
        f"# {raw_title}",
        "",
        "> 本地提纲（免 AI）· 只整理已采集来源，不编造事实。引用前请打开原文核对；「写作提示」一节完成后删除。",
        "",
        "## 01 开头（可直接改写）",
        opening[0],
        "",
        opening[1],
        "",
        "## 02 正文素材（可直接改写）",
        *[f"- {point}" for point in body_points],
        "",
        "## 03 结尾（可直接改写）",
        closing,
        "",
        "## 写作提示（完成后删除）",
        "- [待核实] 每个数字、日期、版本和因果判断都能在一手来源找到依据，确认不是转载。",
        "- [待补充] 补一个你或身边人的真实场景，让开头更有代入感。",
        "- [待补充] 把「来源说」「合理推断」「我的观点」分开写，避免把推测写成事实。",
        f"- 本文的语气建议：{tone}；建议角度：{angle}",
    ]
    if keywords:
        lines.append(f"- 可自然带入的关键词：{'、'.join(keywords)}")
    lines.extend([
        "",
        f"## 已采集来源（核对用，共 {len(sources)} 条观测 / {source_count} 个独立来源）",
    ])
    if sources:
        for index, source in enumerate(sources[:6], 1):
            title = _one_line(source.get("title") or "未命名来源", 90)
            name = _one_line(source.get("source_name") or "未知来源", 40)
            date = _short_date(source.get("published_at"))
            summary = _clean_source_summary(source.get("summary")) or "暂无摘要，请打开原文阅读"
            url = source.get("url") or ""
            lines.append(f"{index}. **{title}** — {name}（{date}）")
            lines.append(f"   - 摘要线索（RSS 摘要可能不完整）：{summary}")
            if url:
                lines.append(f"   - 原文：{url}")
            lines.append("   - 核对提醒：[待核实] 数字、日期、版本与因果判断是否可靠？是否与其他来源互相转载？")
    else:
        lines.append("- 暂无结构化来源证据，请先在「热点雷达」采集内容或补充一手资料链接。")
    urls = _extract_urls("\n".join(str(s.get("url") or "") for s in sources))
    if urls:
        lines.extend(["", "## 参考来源", *[f"- {url}" for url in urls[:6]]])
    lines.extend(["", "---", "本地提纲由 MediaForge 规则生成；不代替事实核验，不代表流量预测。"])
    return {
        "title": raw_title,
        "body_markdown": "\n".join(lines) + "\n",
        "model": "local-outline-v1",
        "source_count": source_count,
        "evidence_count": len(sources),
    }


def _short_title(title: str, limit: int = 20) -> str:
    clean = re.sub(r"\s+", " ", title).strip()
    if len(clean) <= limit:
        return clean
    for mark in ("：", ":", "，", ",", "｜", "|", "——", "-"):
        if mark in clean:
            part = clean.split(mark, 1)[0].strip()
            if 4 <= len(part) <= limit:
                return part
    return _clip_at_boundary(clean, limit)


def _looks_like_local_outline(draft: dict) -> bool:
    body = draft.get("body_markdown") or ""
    return draft.get("model") == "local-outline-v1" and (
        "本地提纲" in body or "本地写作提纲" in body or "## 写作提示" in body
    )


def _bullets_from_sections(sections: list[dict], max_points: int = 5) -> list[dict]:
    return _content_lines_from_sections(sections)[:max_points]


def build_local_platform_variant(draft: dict, platform: str, profile: dict | None = None) -> str:
    """Deterministically adapt a draft to a platform's editorial structure (no AI).

    Only re-organizes and condenses the creator's own draft; source links are kept.
    """
    profile = profile or {}
    parsed = _parse_markdown(draft.get("body_markdown") or "", draft.get("title") or "")
    title = parsed["title"]
    summary = parsed["summary"]
    sections = parsed["sections"]
    points = _bullets_from_sections(sections, 6)
    urls = parsed["urls"]
    keywords = [re.sub(r"\s+", "", str(k)) for k in (profile.get("keywords") or []) if str(k).strip()][:6]
    tags = " ".join(f"#{re.sub(r'[^0-9A-Za-z一-龥_]', '', k)}" for k in keywords if re.sub(r'[^0-9A-Za-z一-龥_]', '', k))
    if not tags:
        fallback = re.sub(r"[^0-9A-Za-z一-龥_]", "", profile.get("niche") or "内容创作")
        tags = f"#{fallback}" if fallback else "#内容创作"

    def source_block() -> str:
        if not urls:
            return ""
        return "\n\n## 参考来源\n" + "\n".join(f"- {url}" for url in urls[:5])

    if platform == "wechat":
        if _looks_like_local_outline(draft):
            lines = [f"# {title}", "", f"> 摘要：{_clip_at_boundary(summary, 100)}", ""]
            for point in points[:8]:
                lines.extend([point["text"], ""])
            if urls:
                lines.extend(["## 参考来源", *[f"- {url}" for url in urls[:5]]])
            return "\n".join(lines).rstrip() + "\n"
        body = draft.get("body_markdown") or ""
        plain_body = body.strip()
        if plain_body.startswith("# "):
            plain_body = "\n".join(plain_body.splitlines()[1:]).lstrip()
        return f"# {title}\n\n> 摘要：{_clip_at_boundary(summary, 100)}\n\n{plain_body}{source_block()}\n"

    if platform == "xiaohongshu":
        short = _short_title(title, 24)
        hook = _first_sentence(summary, 80)
        body_points = points[1:5] if len(points) > 1 else points[:1]
        lines = [f"封面标题：{short}", "", f"开头钩子：{hook}", "", "正文"]
        for index, point in enumerate(body_points):
            if index:
                lines.append("")
            lines.append(_clip_at_boundary(point["text"], 130))
        pages = [f"P1 封面｜{short}", f"P2 引入｜{_clip_at_boundary(hook, 46)}"]
        for point in body_points[:4]:
            pages.append(f"P{len(pages) + 1} 要点｜{_clip_at_boundary(point['text'], 42)}")
        pages.append(f"P{len(pages) + 1} 互动｜你最想先试哪一点？")
        lines.extend(["", "图卡脚本（5–8 页）", *pages, "", "结尾互动",
                      "你在这件事上踩过什么坑，或者有什么不同看法？评论区聊聊。", "", "话题标签", tags])
        if urls:
            lines.extend(["", "参考来源", *[f"- {url}" for url in urls[:3]]])
        return "\n".join(lines) + "\n"

    if platform == "douyin":
        short = _short_title(title, 18)
        lines = [
            f"# {title}", "",
            "**封面字建议：** " + short, "",
            "## 开场 3 秒钩子",
            _one_line(summary, 70), "",
            "## 分镜 / 图卡脚本",
            "| 页 | 画面 | 字幕 / 旁白 |",
            "| --- | --- | --- |",
            f"| 1 | 标题封面 + 大字：{short} | {_one_line(summary, 50)} |",
        ]
        for index, point in enumerate(points[:5], 2):
            heading = point["heading"] or f"要点 {index - 1}"
            lines.append(f"| {index} | 信息卡：{_one_line(heading, 14)} | {_one_line(point['text'], 62)} |")
        lines.extend([
            f"| {min(len(points), 5) + 2} | 结尾提问 | 你怎么看？评论区见 |",
            "",
            "## 发布配文",
            f"{_one_line(title, 60)}\n{_one_line(summary, 90)}",
            "",
            "## 话题标签",
            tags,
        ])
        if urls:
            lines.extend(["", "## 来源备注（发布时按需保留）", *[f"- {url}" for url in urls[:3]]])
        return "\n".join(lines) + "\n"

    if platform == "weibo":
        main = f"{_one_line(title, 70)}\n\n{_one_line(summary, 180)}"
        if points:
            main += "\n\n" + "\n".join(f"· {_one_line(p['text'], 70)}" for p in points[:3])
        main += f"\n\n{tags}"
        if len(main) > 600:
            main = main[:599].rstrip() + "…"
        extra = "补充信息："
        extra += _one_line(points[3]["text"], 160) if len(points) > 3 else _one_line(parsed["paragraphs"][1], 160) if len(parsed["paragraphs"]) > 1 else "详见引用来源。"
        if urls:
            extra += f"\n{urls[0]}"
        return f"# {title} · 微博文案\n\n**主文案（{len(main)} 字）**\n{main}\n\n**补充信息点**\n{extra}\n\n**话题标签**\n{tags}\n"

    if platform == "zhihu":
        lines = [
            f"# {title}", "",
            f"## 问题\n{title}？", "",
            "## 结论先行",
            f"{_one_line(summary, 140)}", "",
            "## 为什么这么说",
        ]
        for index, point in enumerate(points[:4], 1):
            heading = point["heading"] or f"论据 {index}"
            lines.append(f"{index}. **{heading}：** {_one_line(point['text'], 140)}")
        lines.extend([
            "", "## 限制条件与反例",
            "- 目前只整理到已有来源，涉及数字、日期与因果的判断请以原文为准；只有单一来源时，先不要当成定论。", "",
            "## 参考来源",
        ])
        lines.extend([f"- {url}" for url in urls[:5]] or ["- 暂无来源链接，发布前请补齐一手来源。"])
        return "\n".join(lines) + "\n"

    # baijiahao / toutiao (资讯与观点文章)
    labels = {"baijiahao": "百家号", "toutiao": "今日头条"}
    lines = [
        f"# {title}", "",
        f"**平台：** {labels.get(platform, '资讯平台')}", "",
        "## 标题候选",
        f"1. {title}",
        f"2. {_short_title(title, 18)}：这篇文章讲清楚了一个关键变化",
        f"3. 关于「{_short_title(title, 14)}」，普通人需要知道的三件事", "",
        "## 导语",
        f"{_one_line(summary, 150)}", "",
        "## 正文",
    ]
    for index, point in enumerate(points[:5], 1):
        heading = point["heading"] or f"要点 {index}"
        lines.extend([f"### {heading}", _one_line(point["text"], 180), ""])
    conclusion = _one_line(points[-1]["text"], 140) if points else "结合原文核对关键事实后，再决定这件事是否值得跟进。"
    lines.extend(["## 结论", conclusion, "", "## 来源说明"])
    lines.extend([f"- {url}" for url in urls[:5]] or ["- 暂无来源链接，发布前请补齐一手来源。"])
    return "\n".join(lines) + "\n"