"""Small safe Markdown-to-HTML renderer for copy/export workflows.

This is a conservative subset renderer, not a full CommonMark implementation.
"""
from __future__ import annotations

import html
import re
from urllib.parse import urlsplit


def _safe_link(url: str) -> bool:
    try:
        parts = urlsplit(url)
        return parts.scheme in {"http", "https"} and bool(parts.hostname)
    except ValueError:
        return False


def _inline(value: str) -> str:
    escaped = html.escape(value, quote=True)
    placeholders: list[str] = []

    def hold(fragment: str) -> str:
        token = f"@@MEDIAFORGE{len(placeholders)}@@"
        placeholders.append(fragment)
        return token

    escaped = re.sub(r"\x60([^\x60]+)\x60",
                     lambda m: hold(f'<code style="background:#f2f4f7;padding:2px 4px;border-radius:3px">{m.group(1)}</code>'),
                     escaped)

    def link(match):
        label, url = match.group(1), html.unescape(match.group(2))
        if not _safe_link(url):
            return label
        return hold(f'<a href="{html.escape(url, quote=True)}" style="color:#1677ff;text-decoration:none">{label}</a>')

    escaped = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", link, escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r'<strong>\1</strong>', escaped)
    escaped = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r'<em>\1</em>', escaped)
    for index, fragment in enumerate(placeholders):
        escaped = escaped.replace(f"@@MEDIAFORGE{index}@@", fragment)
    return escaped


def render_wechat_html(markdown: str, title: str = "") -> str:
    """Render a safe, inline-styled HTML article; unsupported Markdown stays readable."""
    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if title:
        for index, line in enumerate(lines):
            candidate = line.strip()
            if candidate:
                if candidate.startswith("#") and candidate.lstrip("#").strip() == title.strip():
                    lines = lines[:index] + lines[index + 1:]
                break
    output: list[str] = []
    paragraph: list[str] = []
    list_open = False
    quote_open = False
    code_open = False
    code_lines: list[str] = []

    def flush_paragraph():
        nonlocal paragraph
        if paragraph:
            text = " ".join(part.strip() for part in paragraph)
            output.append(f'<p style="margin:0 0 1.2em;line-height:1.85;color:#303133">{_inline(text)}</p>')
            paragraph = []

    def close_list():
        nonlocal list_open
        if list_open:
            output.append("</ul>")
            list_open = False

    def close_quote():
        nonlocal quote_open
        if quote_open:
            output.append("</blockquote>")
            quote_open = False

    for raw in lines:
        line = raw.strip()
        if line.startswith(chr(96) * 3):
            flush_paragraph()
            close_list()
            close_quote()
            if code_open:
                output.append('<pre style="white-space:pre-wrap;background:#f6f8fa;padding:12px;border-radius:6px;line-height:1.6"><code>' +
                              html.escape("\n".join(code_lines)) + "</code></pre>")
                code_lines = []
                code_open = False
            else:
                code_open = True
            continue
        if code_open:
            code_lines.append(raw)
            continue
        if not line:
            flush_paragraph()
            close_list()
            close_quote()
            continue
        heading = re.match(r"^(#{1,3})\s+(.+)$", line)
        if heading:
            flush_paragraph()
            close_list()
            close_quote()
            level = len(heading.group(1))
            tag = "h1" if level == 1 else "h2" if level == 2 else "h3"
            size = "24px" if level == 1 else "20px" if level == 2 else "17px"
            output.append(f'<{tag} style="font-size:{size};line-height:1.45;margin:1.4em 0 .7em;color:#202124;font-weight:700">{_inline(heading.group(2))}</{tag}>')
            continue
        if re.match(r"^[-*_]{3,}$", line):
            flush_paragraph()
            close_list()
            close_quote()
            output.append('<hr style="border:0;border-top:1px solid #e5e7eb;margin:24px 0">')
            continue
        if line.startswith(">"):
            flush_paragraph()
            close_list()
            if not quote_open:
                output.append('<blockquote style="margin:16px 0;padding:10px 14px;border-left:3px solid #cbd5e1;background:#f8fafc;color:#475569">')
                quote_open = True
            output.append(f'<p style="margin:0;line-height:1.8">{_inline(line[1:].strip())}</p>')
            continue
        bullet = re.match(r"^(?:[-*+] |\d+\. )(.+)$", line)
        if bullet:
            flush_paragraph()
            close_quote()
            if not list_open:
                output.append('<ul style="padding-left:1.5em;margin:0 0 1.2em;line-height:1.8">')
                list_open = True
            output.append(f'<li style="margin:.3em 0">{_inline(bullet.group(1))}</li>')
            continue
        close_list()
        close_quote()
        paragraph.append(line)

    flush_paragraph()
    close_list()
    close_quote()
    if code_open:
        output.append('<pre style="white-space:pre-wrap;background:#f6f8fa;padding:12px;border-radius:6px"><code>' +
                      html.escape("\n".join(code_lines)) + "</code></pre>")
    article_title = html.escape(title, quote=True)
    heading = f'<h1 style="font-size:26px;line-height:1.4;margin:0 0 24px;color:#202124">{article_title}</h1>' if title else ""
    body = "\n".join(output)
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{article_title or 'MediaForge Article'}</title></head>"
        '<body style="margin:0;padding:24px 16px;background:#fff">'
        '<article style="max-width:760px;margin:0 auto;font-family:-apple-system,BlinkMacSystemFont,Segoe UI, sans-serif">'
        f"{heading}{body}</article></body></html>"
    )
