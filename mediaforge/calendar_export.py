"""RFC 5545 calendar export for local editorial plans."""
from __future__ import annotations

from datetime import datetime, timezone


PLATFORM_LABELS = {
    "wechat": "微信公众号",
    "xiaohongshu": "小红书",
    "douyin": "抖音",
    "weibo": "微博",
    "baijiahao": "百家号",
    "zhihu": "知乎",
    "toutiao": "今日头条",
}


def _escape_text(value: object) -> str:
    text = str(value or "")
    text = text.replace("\\", "\\\\")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\n", "\\n")
    text = text.replace(",", "\\,").replace(";", "\\;")
    return text


def _fold_line(line: str, limit: int = 75) -> list[str]:
    """Fold one content line without splitting a UTF-8 code point."""
    output = []
    current = ""
    current_bytes = 0
    for char in line:
        encoded_length = len(char.encode("utf-8"))
        if current and current_bytes + encoded_length > limit:
            output.append(current)
            current = " " + char
            current_bytes = 1 + encoded_length
        else:
            current += char
            current_bytes += encoded_length
    output.append(current)
    return output


def render_calendar_ics(entries: list[dict]) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//DSH MediaForge//Editorial Calendar//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    for entry in entries:
        scheduled = datetime.fromisoformat(
            str(entry["scheduled_at"]).replace("Z", "+00:00")
        ).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        platform = entry.get("platform", "")
        status = entry.get("status", "planned")
        details = []
        if platform:
            details.append("平台：" + PLATFORM_LABELS.get(platform, platform))
        if entry.get("notes"):
            details.append(str(entry["notes"]))
        lines.extend([
            "BEGIN:VEVENT",
            "UID:mediaforge-calendar-" + str(entry["id"]) + "@local",
            "DTSTAMP:" + stamp,
            "DTSTART:" + scheduled,
            "SUMMARY:" + _escape_text(entry["title"]),
            "DESCRIPTION:" + _escape_text("\n".join(details)),
            "STATUS:" + {
                "planned": "TENTATIVE",
                "ready": "CONFIRMED",
                "published": "CONFIRMED",
                "cancelled": "CANCELLED",
            }.get(status, "TENTATIVE"),
            "X-DSH-STATUS:" + _escape_text(status),
            "END:VEVENT",
        ])
    lines.append("END:VCALENDAR")
    folded = [part for line in lines for part in _fold_line(line)]
    return "\r\n".join(folded) + "\r\n"
