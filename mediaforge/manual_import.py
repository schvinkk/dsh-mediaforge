"""人工导入连接器：把"平台不让抓"变成"用户自己给"。

校验规则（离线、确定性）：

- 单次最多 ``MAX_IMPORT_ITEMS``（200）条；超出部分整体拒绝并说明，不静默截断；
- 每条必须有非空标题；URL 必须是 http/https，禁止 ``javascript:``、``file:`` 等；
- 按规范化 URL 去重（复用 ``feeds.canonicalize_url``）；
- 拒绝项必须带原因，不允许静默丢弃；落库条目标记 ``provenance=manual_import``。
"""
from __future__ import annotations

import hashlib
from typing import Any

from .feeds import canonicalize_url
from .storage import Database

MAX_IMPORT_ITEMS = 200


class ManualImportError(ValueError):
    pass


def _validate_item(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise ManualImportError("条目必须是对象")
    title = str(raw.get("title", "") or "").strip()
    if not title:
        raise ManualImportError("标题不能为空")
    url = str(raw.get("url", "") or "").strip()
    if not url:
        raise ManualImportError("URL 不能为空")
    scheme = urlsplit_scheme(url)
    if scheme not in {"http", "https"}:
        raise ManualImportError("仅允许 http/https 链接，禁止 javascript:、file: 等协议")
    try:
        canonical = canonicalize_url(url)
    except ValueError as exc:
        raise ManualImportError(f"URL 不合法：{exc}") from exc
    summary = str(raw.get("summary", "") or "").strip()[:1200]
    author = str(raw.get("source_name", "") or raw.get("author", "") or "").strip()[:200]
    published_at = str(raw.get("published_at", "") or "").strip() or None
    content_hash = hashlib.sha256(
        (title[:500] + "\n" + canonical).encode("utf-8")
    ).hexdigest()
    return {
        "title": title[:500],
        "url": url,
        "canonical_url": canonical,
        "summary": summary,
        "author": author,
        "published_at": published_at,
        "content_hash": content_hash,
    }


def urlsplit_scheme(url: str) -> str:
    from urllib.parse import urlsplit
    return urlsplit(url).scheme.lower()


def import_items(db: Database, payload: Any) -> dict[str, Any]:
    """校验并写入手动导入条目，返回 imported / duplicated / rejected 明细。"""
    if not isinstance(payload, dict):
        raise ManualImportError("请求必须是 JSON 对象")
    items_raw = payload.get("items")
    if not isinstance(items_raw, list):
        raise ManualImportError("items 必须是数组")
    if len(items_raw) > MAX_IMPORT_ITEMS:
        raise ManualImportError(
            f"单次最多导入 {MAX_IMPORT_ITEMS} 条，当前 {len(items_raw)} 条；请分批提交"
        )

    accepted: list[dict] = []
    rejected: list[dict] = []
    seen_in_batch: set[str] = set()

    for index, raw in enumerate(items_raw):
        try:
            item = _validate_item(raw)
        except ManualImportError as exc:
            bad_url = raw.get("url") if isinstance(raw, dict) else None
            rejected.append({"url": str(bad_url or ""), "reason": str(exc), "index": index})
            continue
        if item["canonical_url"] in seen_in_batch:
            rejected.append({"url": item["canonical_url"], "reason": "同批次内 URL 重复", "index": index})
            continue
        seen_in_batch.add(item["canonical_url"])
        accepted.append(item)

    result = db.import_manual_items(accepted)
    return {
        "imported": result["imported"],
        "duplicated": result["duplicated"],
        "rejected": rejected,
        "counts": {
            "received": len(items_raw),
            "imported": len(result["imported"]),
            "duplicated": len(result["duplicated"]),
            "rejected": len(rejected),
        },
    }
