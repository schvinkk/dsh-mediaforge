# Changelog

All notable changes to DSH MediaForge are documented here. This project is in early development; entries describe repository functionality, not a stable production release.

## 0.3.0 — Release candidate (not yet published)

- Bumped package metadata and runtime version to 0.3.0.
- Added tag-driven release automation for Python wheel, source distribution, Universal Skill ZIP, PyPI Trusted Publishing and GitHub Release assets.
- Added full test, package metadata and web-asset validation to the release workflow.
- Added publishing and first-time PyPI Trusted Publisher setup documentation.

## Unreleased

### Research, writing and creator intelligence

- Added AI-assisted research evidence analysis for a selected topic. It extracts atomic claims, supporting and contradicting excerpts, unresolved questions and follow-up checks from stored source titles and RSS summaries.
- Added local exact-quote validation: evidence keys must belong to the selected brief and quoted text must occur verbatim in the stored title or excerpt. The result is explicitly an evidence organizer, not independent fact verification.
- Added versioned local research-analysis history with model, timestamp, source-observation count and claim count; added JSON retrieval and Markdown report export.
- Added evidence-assisted draft generation using the latest saved research analysis for the same topic. Draft records preserve the originating `research_analysis_id`; platform variants inherit the same evidence context.
- Added creator-aware drafting: the editable creator profile and aggregate writing-style signature are included in draft and platform-variant prompts without sending full imported article bodies through this context.
- Expanded local writing-style analysis with article, paragraph and sentence length distributions, paragraph/list structure, first-/second-person and question/CTA signals, and imported platform distribution.
- AI creator-profile suggestions now receive measured style signals, restrict evidence examples to exact imported article titles and calibrate confidence for small samples. Suggestions remain opt-in and are never auto-applied.
- Added per-topic controls for AI evidence analysis, saved-analysis history and evidence-assisted draft generation.

### Planning, publishing and analytics

- Added a local editorial calendar with timezone-aware timestamps, platform/status/date filters, topic and draft associations, manual status tracking and RFC 5545 iCalendar export.
- Added topic-to-calendar and draft-to-calendar handoff actions.
- Added platform-aware manual publishing checklists for WeChat, Xiaohongshu, Douyin, Weibo, Baijiahao, Zhihu and Toutiao, with Markdown export.
- Added normalized creator analytics import and like-for-like performance summaries. Comparisons keep platform, account, metric and unit separate and do not sum snapshots across dates.
- Added WeChat published-content analytics for eligible accounts and documented account-specific permission limitations.
- Added Douyin official OAuth, basic account profile access, image upload and explicitly confirmed image-text submission with local idempotency and uncertain-outcome safeguards.
- Added WeChat Official Account AppID/AppSecret connection, encrypted credential storage, media upload, sanitized draft creation, explicitly confirmed publishing submission, status lookup and account-eligible analytics.
- Added AES-256-GCM token storage, OAuth state/PKCE primitives, account inventory and local credential clearing. Provider-side revocation remains separate where not implemented.

### Runtime, security and packaging

- Added RSS DNS-rebinding defenses, strict HTTP(S) feed validation, redirect revalidation, response limits, timeouts and per-host request spacing.
- Added local Host/Origin validation and Bearer Token enforcement for non-loopback API binding.
- Added Python wheel packaging with bundled Web assets, Dockerfile, Docker Compose and GitHub Actions checks for Python 3.10–3.13, package contents, Docker safety and MCP integration.
- Kept source and packaged Web assets synchronized and covered by CI.

## Known limitations

- AI research analysis checks quotations against locally stored titles and RSS excerpts only; it does not fetch original pages, prove source independence or establish factual truth. Human verification is required.
- Creator-style metrics are descriptive heuristics; deeper semantic account modeling and calibrated audience understanding remain unfinished.
- Native image generation, editable card composition and downloadable PNG/JPEG asset packs are not implemented.
- Cross-platform live analytics synchronization is not implemented. The normalized analytics archive currently depends on creator-provided imports, except for the maintained WeChat analytics endpoints when the connected account is eligible.
- Only Douyin and WeChat Official Account have implemented publishing workflows, each with app/account permission restrictions. Other platform authorization and publishing remain unavailable or manual.
- Douyin video publishing and provider-side moderation polling remain separate work. WeChat remote draft-box listing/editing and remote credential revocation are not complete.
- The app remains a single-user, local-first service. It does not provide user accounts, multi-tenant isolation or a complete remote-browser authentication/session flow.
- Public deployment requires operator-managed HTTPS, reverse-proxy access control, network isolation, secret management and backups; the local Bearer Token is not a multi-user security model.
- No PyPI release or formal tagged GitHub release has been published yet.
