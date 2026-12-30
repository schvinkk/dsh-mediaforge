"""Local, deterministic writing helpers that work without any AI provider.

These outputs are editorial scaffolds derived only from collected sources and the
creator's own draft. They never invent facts or claim to be AI-written; every
placeholder is explicit so the creator can verify and fill it in.
"""
from __future__ import annotations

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
    summary = ""
    for para in plain_paragraphs:
        candidate = _one_line(para, 150)
        if candidate and not candidate.startswith("#"):
            summary = candidate
            break
    return {"title": title, "sections": cleaned, "paragraphs": plain_paragraphs,
            "summary": summary or title, "urls": _extract_urls(markdown)}


def build_local_outline(topic: dict, brief: dict, profile: dict | None = None) -> dict:
    """Create a source-grounded outline draft without calling an AI model."""
    profile = profile or {}
    raw_title = _one_line(topic.get("title") or "未命名选题", 70)
    angle = _one_line(topic.get("suggested_angle") or "从已采集来源出发，补充你的观察与判断。", 200)
    audience = _one_line(profile.get("audience") or "你的目标读者", 60)
    niche = _one_line(profile.get("niche") or "你的赛道", 60)
    tone = _one_line(profile.get("tone") or "清晰、具体、有判断", 60)
    keywords = [str(k).strip() for k in (profile.get("keywords") or []) if str(k).strip()][:5]
    sources = list((brief or {}).get("sources") or [])
    source_count = int((brief or {}).get("source_count") or len(sources) or 0)

    lines: list[str] = [
        f"# {raw_title}",
        "",
        "> 本地写作提纲 · 未调用 AI，不消耗模型额度。下面的事实只来自已采集来源，请先逐条打开原文核实，再把所有「[待补充]」换成你自己的观察与结论。",
        "",
        "## 写给谁 · 本文角度",
        f"- **目标读者：** {audience}",
        f"- **账号赛道：** {niche}",
        f"- **表达风格：** {tone}",
        f"- **建议角度：** {angle}",
    ]
    if keywords:
        lines.append(f"- **关键词：** {'、'.join(keywords)}")
    lines.extend([
        f"- **证据状态：** 共 {len(sources)} 条来源观测 / {source_count} 个独立来源，仍需逐条核对原文。",
        "",
        "## 01 开头：用具体场景或问题把读者带进来",
        "- [场景] 描述一个读者熟悉的真实场景或正在纠结的问题：______",
        f"- [问题] 本文要回答的核心问题：{raw_title}？",
        "- [路标] 用一句话告诉读者读完能得到什么：[待补充]",
        "- [一句话结论] 写完正文后回填，保持开头与结尾一致：[待补充]",
        "",
        "## 02 已采集到的信息（请核实后再引用）",
    ])
    if sources:
        for index, source in enumerate(sources[:6], 1):
            title = _one_line(source.get("title") or "未命名来源", 90)
            name = _one_line(source.get("source_name") or "未知来源", 40)
            published = _one_line(source.get("published_at") or "发布时间未知", 30)
            summary = _one_line(source.get("summary") or "暂无摘要，请打开原文阅读", 150)
            url = source.get("url") or ""
            lines.append(f"{index}. **{title}** — {name}（{published}）")
            lines.append(f"   - 摘要线索（RSS 摘要可能不完整）：{summary}")
            if url:
                lines.append(f"   - 原文：{url}")
            lines.append("   - 待核实：[数字/日期/版本/因果是否可靠？是否与其他来源互相转载？]")
    else:
        lines.append("- 暂无结构化来源证据，请先在「热点雷达」采集内容或补充一手资料链接。")
    lines.extend([
        "",
        "## 03 为什么值得关注：拆成 3 个解释",
        "1. **直接原因：** [待核实] 根据来源……",
        "2. **更深一层：** [待补充] 这对目标读者意味着什么？",
        "3. **反面或限制：** [待补充] 什么情况下这个判断不成立？",
        "",
        "## 04 对读者的实际影响 / 可执行建议",
        "- [建议一] 明天就能做的一件小事：______",
        "- [建议二] 需要留意的误区或前提：______",
        "- [边界] 不适合谁 / 什么情况下不要照做：______",
        "",
        "## 05 结尾：回扣开头，给一个可讨论的问题",
        "- 回扣开头的一句话：[待补充]",
        "- 互动问题：______",
        "",
        "## 发布前核对清单",
        "- [ ] 每个数字、价格、日期和版本都能在官方或一手来源找到",
        "- [ ] 来源标题/链接与正文引用一一对应",
        "- [ ] 区分了「来源说」「合理推断」「我的观点」",
        "- [ ] 没有把转载当成独立交叉验证",
        "- [ ] 标题与正文一致，没有夸大的保证性表述",
    ])
    if profile.get("excluded_keywords"):
        lines.append(f"- [ ] 未涉及排除关键词：{'、'.join(str(x) for x in profile['excluded_keywords'][:8])}")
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
    return clean[: limit - 1].rstrip() + "…"


def _bullets_from_sections(sections: list[dict], max_points: int = 5) -> list[dict]:
    points: list[dict] = []
    for section in sections:
        for para in section["paragraphs"]:
            plain = _strip_inline_markdown(para)
            if not plain or re.fullmatch(r"[-| :]+", plain):
                continue
            for raw_line in re.split(r"\n+", para):
                clean = _strip_inline_markdown(raw_line.strip(" -*\t0123456789.、"))
                if len(clean) < 6:
                    continue
                if clean not in [p["text"] for p in points]:
                    points.append({"heading": section["heading"], "text": clean})
            if not section["heading"]:
                continue
        if len(points) >= max_points:
            break
    return points[:max_points]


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
        body = draft.get("body_markdown") or ""
        plain_body = body.strip()
        if plain_body.startswith("# "):
            plain_body = "\n".join(plain_body.splitlines()[1:]).lstrip()
        return f"# {title}\n\n> 摘要：{_one_line(summary, 100)}\n\n{plain_body}{source_block()}\n"

    if platform == "xiaohongshu":
        short = _short_title(title, 20)
        lines = [f"# {title}", "", f"**封面标题：** {short}", "", f"**开头钩子：** {_one_line(summary, 60)}", "", "## 正文"]
        for index, point in enumerate(points[:4], 1):
            prefix = f"{point['heading']}：" if point["heading"] else ""
            lines.append(f"{index}. {prefix}{_one_line(point['text'], 90)}")
        lines.extend(["", "## 图卡脚本（5–8 页）", f"- P1 封面：{short}", f"- P2 痛点/场景：{_one_line(summary, 48)}"])
        for index, point in enumerate(points[:4], 3):
            lines.append(f"- P{index} 要点：{_one_line(point['text'], 46)}")
        lines.extend([
            f"- P{min(8, max(3, len(points) + 3))} 互动：你最想先试哪一点？评论区聊聊。",
            "",
            "## 结尾互动",
            "你在这件事上踩过什么坑，或者有什么不同看法？评论区说说。",
            "",
            "## 话题标签",
            tags,
        ])
        if urls:
            lines.extend(["", "## 参考来源", *[f"- {url}" for url in urls[:3]]])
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
            f"{_one_line(summary, 140)} [补充一句你的直接判断]", "",
            "## 为什么这么说",
        ]
        for index, point in enumerate(points[:4], 1):
            heading = point["heading"] or f"论据 {index}"
            lines.append(f"{index}. **{heading}：** {_one_line(point['text'], 140)}")
        lines.extend([
            "", "## 限制条件与反例",
            "- [待补充] 上述结论在什么前提下成立？有没有相反案例？", "",
            "## 参考来源",
        ])
        lines.extend([f"- {url}" for url in urls[:5]] or ["- [待补充一手来源]"])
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
    lines.extend(["## 结论", "[结合目标读者写一句结论与行动建议]", "", "## 来源说明"])
    lines.extend([f"- {url}" for url in urls[:5]] or ["- [待补充来源]"])
    return "\n".join(lines) + "\n"