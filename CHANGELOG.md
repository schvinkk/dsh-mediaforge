# Changelog

All notable changes to DSH MediaForge are documented here. This project is in early development; entries describe repository functionality, not a stable production release.

## Unreleased

- Added RSS 2.0 / Atom ingestion, canonical URL deduplication, ETag support, SQLite persistence and per-host request spacing.
- Added source management, enable/disable controls, OPML import/export and source provenance.
- Added local creator article import (TXT, Markdown, HTML), deduplication and heuristic text statistics.
- Added editable creator profile, title-similarity topic clustering, source evidence associations and topic lifecycle statuses.
- Added source-grounded research brief generation and Markdown export.
- Added OpenAI-compatible AI writing with environment-only credentials, editable drafts, revision history and export.
- Added AI-generated platform variants for WeChat, Xiaohongshu, Douyin, Weibo, Baijiahao, Zhihu and Toutiao.
- Added conservative WeChat HTML export and Markdown downloads for other platform variants.
- Added Python wheel packaging, Dockerfile, Docker Compose and tagged GitHub Release workflows.
- Expanded automated tests across Python 3.10–3.13, JavaScript syntax checks, package asset validation and container builds.
- Added open-source research, contribution and security documentation.

## Known limitations

- No official social-platform publishing integrations.
- No semantic creator profile analysis or AI fact-check automation.
- No native Xiaohongshu image/card asset generation.
- No authentication or multi-tenant isolation for public deployment.
- No published PyPI package or tagged GitHub release yet.
