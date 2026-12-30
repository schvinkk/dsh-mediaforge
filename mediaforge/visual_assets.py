"""Byte-size offline copy helpers for the cross-platform ContentKit.

This module deliberately uses only the Python standard library.  The visual
language is flat, editorial and warm-paper inspired: solid ink, accent rules,
paper labels and simple geometric marks that stay legible on phones and keep
MediaForge visually distinct from generic "AI purple gradient" dashboards.
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from .local_writer import (
    _clip_at_boundary,
    _content_lines_from_sections,
    _parse_markdown,
    _short_title,
    _strip_inline_markdown,
    build_local_platform_variant,
)
from .platforms import get_platform_profile
from .publishing import build_manual_checklist, checklist_to_markdown


THEMES = [
    {
        "id": "forest",
        "name": "森林纸感",
        "hint": "米白纸底、墨绿文字、番茄红与向日葵黄点缀，适合教育与知识内容。",
        "bg": "#F6F0E4",
        "paper": "#FFFDF8",
        "ink": "#1F332A",
        "accent": "#D65A3A",
        "accent2": "#F0B84B",
        "soft": "#C8DCC4",
        "muted": "#66756A",
        "line": "#D8CEBA",
    },
    {
        "id": "ocean",
        "name": "海盐清爽",
        "hint": "雾白纸底、深青文字、珊瑚与柠檬黄点缀，适合职场、科技与生活方式。",
        "bg": "#EEF4F3",
        "paper": "#FFFFFF",
        "ink": "#163A44",
        "accent": "#E2725B",
        "accent2": "#F4C95D",
        "soft": "#BBDDE3",
        "muted": "#5B7780",
        "line": "#C9D8DA",
    },
    {
        "id": "sunset",
        "name": "落日暖橘",
        "hint": "奶油橘底、莓果红文字、杏仁与奶油黄点缀，适合故事、成长与女性向内容。",
        "bg": "#FBF0E6",
        "paper": "#FFFBF6",
        "ink": "#40262B",
        "accent": "#D1495B",
        "accent2": "#F2A65A",
        "soft": "#F6D2B8",
        "muted": "#86636A",
        "line": "#E8D2C4",
    },
    {
        "id": "ink",
        "name": "墨纸极简",
        "hint": "灰白纸底、炭黑文字、松石绿与陶土橙点缀，适合观点、评论与深度文章。",
        "bg": "#F3F1EC",
        "paper": "#FFFFFF",
        "ink": "#242424",
        "accent": "#2F6B5E",
        "accent2": "#C9743A",
        "soft": "#D8D4C8",
        "muted": "#706C64",
        "line": "#DCD7CB",
    },
]


def list_themes() -> list[dict]:
    return [{"id": theme["id"], "name": theme["name"], "hint": theme["hint"]} for theme in THEMES]


def _theme(theme_id: str | None) -> dict:
    wanted = str(theme_id or "").strip().lower()
    for theme in THEMES:
        if theme["id"] == wanted:
            return theme
    return THEMES[0]


def _is_cjk(char: str) -> bool:
    return ord(char) > 0x2E7F


def _wrap_text(text: str, max_units: float, max_lines: int = 5) -> list[str]:
    """Wrap mixed CJK/Latin text into visual units (CJK = 1, Latin = 0.55)."""
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return []
    lines: list[str] = []
    current = ""
    units = 0.0
    for char in clean:
        width = 1.0 if _is_cjk(char) else 0.56
        if units + width > max_units and current:
            cut = len(current)
            for mark in ("，", "。", "；", "：", "！", "？", ",", ".", ";", ":", " "):
                pos = current.rfind(mark)
                if pos >= max(2, len(current) // 2):
                    cut = pos + 1
                    break
            lines.append(current[:cut].rstrip())
            remainder = current[cut:].strip()
            current = remainder + char
            units = sum(1.0 if _is_cjk(c) else 0.56 for c in current)
            if len(lines) >= max_lines:
                break
        else:
            current += char
            units += width
    if current and len(lines) < max_lines:
        lines.append(current.rstrip())
    if len(lines) == max_lines and len("".join(lines)) < len(clean):
        last = lines[-1]
        lines[-1] = last[:-1].rstrip() + "…" if len(last) > 1 else last + "…"
    return lines


def _escape(text: str) -> str:
    clean = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(text or ""))
    # Escape quotes as well: titles flow into SVG attribute values (aria-label),
    # so user-provided quotes must never be able to break out of an attribute.
    return escape(clean, {'"': "&quot;", "'": "&apos;"})


def _svg_text_lines(lines: list[str], x: int, y: int, size: int, leading: float,
                    fill: str, weight: str = "700", anchor: str = "start") -> str:
    spans = []
    for index, line in enumerate(lines):
        spans.append(
            f'<text x="{x}" y="{int(y + index * size * leading)}" font-size="{size}" '
            f'font-weight="{weight}" fill="{fill}" text-anchor="{anchor}" '
            f'font-family="Noto Sans SC, Source Han Sans SC, PingFang SC, Microsoft YaHei, sans-serif">'
            f'{_escape(line)}</text>'
        )
    return "\n    ".join(spans)


def _visual_size(platform: str) -> tuple[int, int]:
    if platform in {"xiaohongshu", "douyin"}:
        return 1080, 1440
    if platform == "wechat":
        return 1080, 460
    return 1080, 1080


def _cover_svg(title: str, subtitle: str, kicker: str, platform_label: str,
               theme: dict, width: int, height: int) -> str:
    is_wide = width > height * 1.4
    pad = 64 if width <= 1080 else 72
    title_size = 76 if is_wide else 86
    max_units = 16 if is_wide else (10.2 if height > width else 12.2)
    title_lines = _wrap_text(title, max_units, max_lines=2 if is_wide else 4)
    if not title_lines:
        title_lines = ["未命名草稿"]
    title_top = 190 if is_wide else 310
    line_step = int(title_size * 1.18)
    title_block = _svg_text_lines(title_lines, pad, title_top, title_size, 1.16, theme["ink"], "800")
    subtitle_lines = _wrap_text(subtitle, 28 if not is_wide else 32, max_lines=2)
    subtitle_y = title_top + len(title_lines) * line_step + (34 if not is_wide else 22)
    subtitle = _svg_text_lines(subtitle_lines, pad, subtitle_y, 32 if is_wide else 34, 1.4,
                               theme["muted"], "500")
    brand_y = height - 64
    deco = ""
    if is_wide:
        deco = (
            f'<circle cx="{width - 150}" cy="116" r="74" fill="{theme["accent2"]}"/>'
            f'<rect x="{width - 270}" y="{height - 112}" width="206" height="18" rx="9" fill="{theme["accent"]}"/>'
            f'<rect x="{width - 270}" y="{height - 82}" width="128" height="18" rx="9" fill="{theme["soft"]}"/>'
            f'<path d="M0 0 H18 V{height} H0 Z" fill="{theme["accent"]}"/>'
        )
    else:
        deco = (
            f'<circle cx="{width - 120}" cy="128" r="92" fill="{theme["accent2"]}"/>'
            f'<circle cx="{width - 120}" cy="128" r="54" fill="{theme["soft"]}"/>'
            f'<rect x="{pad}" y="{height - 156}" width="120" height="16" rx="8" fill="{theme["accent"]}"/>'
            f'<rect x="{pad + 136}" y="{height - 156}" width="64" height="16" rx="8" fill="{theme["soft"]}"/>'
            f'<path d="M0 0 H18 V{height} H0 Z" fill="{theme["accent"]}"/>'
        )
    meta = (
        f'<text x="{pad}" y="{86 if not is_wide else 72}" font-size="26" font-weight="700" '
        f'fill="{theme["accent"]}" letter-spacing="2" font-family="Noto Sans SC, PingFang SC, sans-serif">'
        f'{_escape(kicker)}</text>'
        f'<text x="{width - pad}" y="{86 if not is_wide else 72}" font-size="24" font-weight="600" '
        f'fill="{theme["muted"]}" text-anchor="end" font-family="Noto Sans SC, PingFang SC, sans-serif">'
        f'{_escape(platform_label)}</text>'
    )
    footer = (
        f'<text x="{pad}" y="{brand_y}" font-size="24" font-weight="600" fill="{theme["muted"]}" '
        f'font-family="Noto Sans SC, PingFang SC, sans-serif">DSH MediaForge · 创作者素材</text>'
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="封面：{_escape(title)}">\n'
        f'  <rect width="{width}" height="{height}" fill="{theme["bg"]}"/>\n'
        f'  <rect x="{28 if not is_wide else 26}" y="{28 if not is_wide else 26}" '
        f'width="{width - (56 if not is_wide else 52)}" height="{height - (56 if not is_wide else 52)}" '
        f'rx="44" fill="{theme["paper"]}" stroke="{theme["line"]}" stroke-width="2"/>\n'
        f'  {deco}\n'
        f'  {meta}\n'
        f'  {title_block}\n'
        f'  {subtitle}\n'
        f'  {footer}\n'
        f'</svg>'
    )


def _card_svg(index: int, total: int, heading: str, body: str, footer: str,
              platform_label: str, theme: dict, width: int, height: int) -> str:
    pad = 76
    body_size = 58 if height > width else 52
    body_lines = _wrap_text(body, 12.8 if height > width else 15.5, max_lines=7)
    body_top = 430 if height > width else 385
    body_block = _svg_text_lines(body_lines, pad, body_top, body_size, 1.5,
                                 theme["ink"], "700")
    page = f"{index:02d} / {total:02d}"
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="图卡 {index}：{_escape(heading)}">\n'
        f'  <rect width="{width}" height="{height}" fill="{theme["bg"]}"/>\n'
        f'  <rect x="28" y="28" width="{width - 56}" height="{height - 56}" rx="44" '
        f'fill="{theme["paper"]}" stroke="{theme["line"]}" stroke-width="2"/>\n'
        f'  <rect x="{pad}" y="92" width="118" height="60" rx="30" fill="{theme["accent"]}"/>\n'
        f'  <text x="{pad + 59}" y="132" font-size="28" font-weight="800" fill="#FFFFFF" '
        f'text-anchor="middle" font-family="Noto Sans SC, PingFang SC, sans-serif">{index:02d}</text>\n'
        f'  <text x="{width - pad}" y="128" font-size="26" font-weight="700" fill="{theme["muted"]}" '
        f'text-anchor="end" font-family="Noto Sans SC, PingFang SC, sans-serif">{_escape(page)}</text>\n'
        f'  <text x="{pad}" y="258" font-size="32" font-weight="700" fill="{theme["accent"]}" '
        f'letter-spacing="2" font-family="Noto Sans SC, PingFang SC, sans-serif">{_escape(heading)}</text>\n'
        f'  <rect x="{pad}" y="290" width="132" height="14" rx="7" fill="{theme["accent2"]}"/>\n'
        f'  <rect x="{pad + 148}" y="290" width="52" height="14" rx="7" fill="{theme["soft"]}"/>\n'
        f'  {body_block}\n'
        f'  <circle cx="{width - pad - 34}" cy="{height - pad - 34}" r="34" fill="{theme["soft"]}"/>\n'
        f'  <circle cx="{width - pad - 34}" cy="{height - pad - 34}" r="14" fill="{theme["accent"]}"/>\n'
        f'  <text x="{pad}" y="{height - 68}" font-size="24" font-weight="600" fill="{theme["muted"]}" '
        f'font-family="Noto Sans SC, PingFang SC, sans-serif">{_escape(footer)} · {_escape(platform_label)}</text>\n'
        f'</svg>'
    )


def _fallback_points(title: str) -> list[str]:
    short = _short_title(title, 16)
    return [
        f"先把「{short}」这件事说清楚：它和谁有关、在什么场景下最常出现。",
        "把能马上执行的动作写下来，一次只改一个变量，做完立刻记录结果。",
        "最后检查边界：哪些结论有依据，哪些还需要补来源或限定条件。",
    ]


def build_visual_assets(draft: dict, platform: str, theme_id: str | None = None,
                        profile: dict | None = None, limit: int = 6) -> dict:
    """Return SVG cover + card set for a saved draft. Never calls AI."""
    platform_profile = get_platform_profile(platform)
    platform_id = platform_profile["id"]
    platform_label = platform_profile["label"]
    theme = _theme(theme_id)
    title = _strip_inline_markdown(str(draft.get("title") or "未命名草稿")).strip() or "未命名草稿"
    body = str(draft.get("body_markdown") or "")
    parsed = _parse_markdown(body, title)
    content_lines = parsed.get("content_lines") or []
    points: list[str] = []
    for line in content_lines:
        clean = _clip_at_boundary(_strip_inline_markdown(line.get("text") or ""), 76)
        clean = re.sub(r"^[-*•·\d.、)\s]+", "", clean).strip().rstrip("。！？；，,.!?;：:")
        if len(clean) >= 8 and clean not in points:
            points.append(clean)
        if len(points) >= max(3, int(limit)):
            break
    if len(points) < 3:
        for extra in _fallback_points(title):
            if extra not in points:
                points.append(extra)
        points = points[:max(3, int(limit))]
    total = len(points) + 1
    cover_w, cover_h = _visual_size(platform_id)
    subtitle = _clip_at_boundary(points[0], 54) if points else "把想法整理成能发布的内容"
    cover_svg = _cover_svg(
        title=title,
        subtitle=subtitle,
        kicker="CONTENT KIT · 封面",
        platform_label=platform_label,
        theme=theme,
        width=cover_w,
        height=cover_h,
    )
    card_w, card_h = (1080, 1440) if platform_id in {"xiaohongshu", "douyin"} else (1080, 1080)
    cards = []
    for position, point in enumerate(points, start=1):
        heading = f"要点 {position:02d}"
        cards.append({
            "index": position,
            "total": len(points),
            "heading": heading,
            "text": point,
            "width": card_w,
            "height": card_h,
            "svg": _card_svg(position, len(points), heading, point,
                             "DSH MediaForge · 内容图卡", platform_label, theme,
                             card_w, card_h),
        })
    return {
        "platform": platform_id,
        "platform_label": platform_label,
        "theme": theme["id"],
        "theme_name": theme["name"],
        "themes": list_themes(),
        "title": title,
        "cover": {
            "label": "封面",
            "width": cover_w,
            "height": cover_h,
            "svg": cover_svg,
        },
        "cards": cards,
        "svg_count": 1 + len(cards),
        "notice": "封面和图卡均为本地生成的 SVG 矢量图，不调用 AI、不上传素材；可在浏览器直接预览或放入设计工具调整。",
    }


def export_asset_pack(draft: dict, platform: str, theme_id: str | None = None,
                      profile: dict | None = None, variant_body: str | None = None,
                      variant_model: str | None = None) -> tuple[str, bytes]:
    """Build a self-contained ZIP publishing pack (copy, visuals, checklist)."""
    visuals = build_visual_assets(draft, platform, theme_id, profile)
    platform_profile = get_platform_profile(platform)
    platform_id = platform_profile["id"]
    platform_label = platform_profile["label"]
    title = visuals["title"]
    body = str(variant_body or "").strip()
    if not body:
        body = build_local_platform_variant(draft, platform_id, profile)
    text_copy = re.sub(r"[#>*_`]|!\[[^\]]*\]\([^)]*\)", "", body)
    text_copy = re.sub(r"\n{3,}", "\n\n", text_copy).strip()
    checklist = build_manual_checklist(platform_id)
    sources: list[str] = []
    for value in (draft.get("sources") or []):
        url = value.get("url") if isinstance(value, dict) else str(value)
        if url and url.startswith(("http://", "https://")) and url not in sources:
            sources.append(url)
    metadata = {
        "title": title,
        "platform": platform_id,
        "platform_label": platform_label,
        "theme": visuals["theme"],
        "draft_id": draft.get("id"),
        "variant_model": variant_model or "local-adapter-v1",
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "sources": sources,
        "notice": "本素材包由 DSH MediaForge 在本地生成；请核对事实、来源授权与平台规则后再发布。",
    }
    readme = "\n".join([
        "DSH MediaForge 发布素材包",
        "=" * 28,
        f"标题：{title}",
        f"平台：{platform_label}",
        f"视觉主题：{visuals['theme_name']}",
        "",
        "包内文件：",
        "  01-文案-{}-.md          可继续修改的平台文案（Markdown）".format(platform_id),
        "  01-文案-{}-.txt         纯文本版，可直接粘贴到平台发布框".format(platform_id),
        "  02-发布检查清单.md      发布前逐项核对（含平台专项检查）",
        "  03-视觉图卡/            封面与图卡 SVG 源文件（可用浏览器或设计工具打开）",
        "  metadata.json           本次素材包信息（平台、主题、来源）",
        "",
        "使用建议：",
        "  1. 先打开 01-文案 修改标题与正文，核对事实、数字、日期和来源。",
        "  2. 把 03-视觉图卡 里的 SVG 打开检查；需要 PNG 时可在浏览器截图或导入设计工具导出。",
        "  3. 发布前逐项勾选 02-发布检查清单.md。",
        "  4. 本工具只做本地整理与发布辅助，不会自动登录或代发到平台。",
        "",
    ])
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("README.txt", readme)
        archive.writestr(f"01-文案-{platform_id}.md", body + "\n")
        archive.writestr(f"01-文案-{platform_id}.txt", text_copy + "\n")
        archive.writestr("02-发布检查清单.md", checklist_to_markdown(checklist))
        archive.writestr("03-视觉图卡/封面.svg", visuals["cover"]["svg"])
        for card in visuals["cards"]:
            archive.writestr(f"03-视觉图卡/图卡-{card['index']:02d}.svg", card["svg"])
        archive.writestr(
            "03-视觉图卡/说明.txt",
            "这些 SVG 是矢量源文件，可用浏览器、Figma、Inkscape 或 Illustrator 打开。\n"
            "小红书/抖音封面为 3:4，微信封面为 2.35:1，其余平台图卡为 1:1。\n",
        )
        archive.writestr("metadata.json", json.dumps(metadata, ensure_ascii=False, indent=2))
    filename = f"mediaforge-{platform_id}-{draft.get('id') or 'draft'}.zip"
    return filename, buffer.getvalue()
