"""RSS/Atom parsing and deterministic content normalization."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from xml.etree import ElementTree as ET


TRACKING_KEYS = {"fbclid", "gclid", "dclid", "mc_cid", "mc_eid"}
TRACKING_PREFIXES = ("utm_",)
MAX_FEED_BYTES = 2 * 1024 * 1024


def canonicalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    if parts.scheme.lower() not in {"http", "https"} or not parts.hostname:
        raise ValueError("Feed item URL must be an absolute HTTP(S) URL")
    host = parts.hostname.lower()
    port = parts.port
    netloc = host
    if ":" in host and not host.startswith("["):
        netloc = f"[{host}]"
    if port and not ((parts.scheme.lower() == "http" and port == 80) or
                     (parts.scheme.lower() == "https" and port == 443)):
        netloc += f":{port}"
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if k.lower() not in TRACKING_KEYS
             and not any(k.lower().startswith(p) for p in TRACKING_PREFIXES)]
    return urlunsplit((parts.scheme.lower(), netloc, parts.path or "/", urlencode(query), ""))


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _child_text(element: ET.Element, *names: str) -> str:
    wanted = set(names)
    for child in element.iter():
        if child is element:
            continue
        if _local_name(child.tag) in wanted and child.text:
            return child.text.strip()
    return ""


def _entry_link(entry: ET.Element) -> str:
    for child in entry:
        if _local_name(child.tag) == "link":
            href = child.attrib.get("href")
            if href and child.attrib.get("rel", "alternate") in {"alternate", ""}:
                return href.strip()
            if child.text:
                return child.text.strip()
    return ""


def _parse_date(value: str) -> str | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_feed(payload: bytes, feed_url: str, fetched_at: str | None = None) -> list[dict]:
    """Parse RSS 2.0/RDF or Atom; retain excerpts, not full article bodies."""
    if len(payload) > MAX_FEED_BYTES:
        raise ValueError("Feed exceeds the 2 MiB safety limit")
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid RSS/Atom XML: {exc}") from exc

    now = fetched_at or datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    entries = [node for node in root.iter()
               if _local_name(node.tag) in {"item", "entry"}]
    results: list[dict] = []
    seen: set[str] = set()
    for entry in entries:
        title = _child_text(entry, "title")
        link = _entry_link(entry) or _child_text(entry, "guid", "id")
        if not title or not link:
            continue
        # Relative feed links are resolved against the feed URL.
        from urllib.parse import urljoin
        link = urljoin(feed_url, link)
        try:
            canonical = canonicalize_url(link)
        except ValueError:
            continue
        if canonical in seen:
            continue
        seen.add(canonical)
        summary = _child_text(entry, "description", "summary", "content")
        summary = re.sub(r"\s+", " ", summary).strip()[:1200]
        author = _child_text(entry, "creator", "author", "name")
        published = _child_text(entry, "pubdate", "published", "updated", "date")
        published_at = _parse_date(published)
        digest = hashlib.sha256(
            (title.strip() + "\n" + canonical + "\n" + (published_at or "")).encode("utf-8")
        ).hexdigest()
        results.append({
            "title": title.strip()[:500],
            "url": link,
            "canonical_url": canonical,
            "summary": summary,
            "author": author[:200],
            "published_at": published_at,
            "fetched_at": now,
            "content_hash": digest,
        })
    return results


def parse_opml(payload: str | bytes) -> list[dict]:
    """Read standard OPML outline entries with xmlUrl attributes."""
    raw = payload.encode("utf-8") if isinstance(payload, str) else payload
    if len(raw) > 512 * 1024:
        raise ValueError("OPML file exceeds the 512 KiB limit")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError(f"Invalid OPML XML: {exc}") from exc
    results = []
    seen = set()
    for node in root.iter():
        if _local_name(node.tag) != "outline":
            continue
        url = (node.attrib.get("xmlUrl") or node.attrib.get("xmlurl") or "").strip()
        if not url:
            continue
        try:
            canonical = canonicalize_url(url)
        except ValueError:
            continue
        if canonical in seen:
            continue
        seen.add(canonical)
        name = (node.attrib.get("title") or node.attrib.get("text") or canonical).strip()
        results.append({"name": name[:160], "url": url})
    return results


def render_opml(sources: list[dict]) -> str:
    root = ET.Element("opml", {"version": "2.0"})
    head = ET.SubElement(root, "head")
    ET.SubElement(head, "title").text = "DSH MediaForge Sources"
    body = ET.SubElement(root, "body")
    for source in sources:
        ET.SubElement(body, "outline", {
            "type": "rss", "text": str(source.get("name", source["url"])),
            "title": str(source.get("name", source["url"])),
            "xmlUrl": str(source["url"]),
        })
    return '<?xml version="1.0" encoding="UTF-8"?>\\n' + ET.tostring(root, encoding="unicode")
