# Changelog

All notable changes to DSH MediaForge are documented here. This project is in early development; entries describe repository functionality, not a stable production release.

## 0.4.0 — 深度优化重做 · 创作者工作台 2.0

### 全新 Web 工作台（SPA）

- 由单页长滚动重做为 10 个独立视图：总览 / 热点雷达 / 账号画像 / 选题研究 / AI 创作 / 多平台排版 / 内容日历 / 内容诊断 / 发布与复盘 / 设置。侧栏导航 + 顶栏快手，支持 URL hash 深链（如 `#calendar`），移动端自动切换为横向胶囊导航。
- 保留并向新布局迁移全部旧 DOM 元素 id 与嵌入宿主钩子（`html.mf-embed`、`#embed-nav`、`seam-ready` / `mf-size` / `mf-auth` 等 postMessage 协议）。
- 全新视觉系统：浅色/深色自适应 CSS 变量、卡片化面板、响应式三档断点（960px / 640px）、嵌入模式青绿主题。
- 总览仪表盘：5 项 KPI（选题候选 / 平台版本 / 证据分析 / 即将到期 / 启用来源）、近 14 天采集趋势面积图、内容流水线 5 步跳转、近期排期、热线选题、最新采集、活跃来源条形图。
- 热点雷达：22 个精选源订阅模板分 4 大类一键订阅；条目按来源筛选、分页加载、总数显示；每条内容一键「转为选题」。
- 选题研究：按评分/最新排序、证据数标签、选题详情抽屉（推荐角度、评分拆解、证据来源列表、生成 AI 草稿、下载研究简报、复制标题、查看原始来源）。
- AI 创作：右侧草稿库 + AI 写作助手（生成 5 条标题建议并一键应用；写开头钩子 / 列大纲 / 润色 / 精简 / 扩写，可插入或替换正文并自动保存修订）；调用前自动保存编辑器内容。
- 多平台排版工坊：草稿 × 7 平台一键生成版本，展示字数统计、导出 Markdown / 微信 HTML、复制全文、查看已生成版本与发布前检查清单；附平台规则速览。
- 内容日历：新增月度网格视图（周一首日、42 格），平台色点与标题预览，点击日期回填排期表单，支持上/下月与回到本月。
- 设置页：服务与模型状态、能力清单、完整 JSON / OPML / ICS 备份导出入口、推荐工作流。
- 修复：空占位框、嵌入模式按钮样式、AI 未配置时的英文报错改为中文友好提示等体验问题。

### 后端 / MCP

- 新增 `mediaforge/catalog.py`：22 个公开 RSS/Atom 源订阅模板（科技与商业 / 产品与创作 / 开发与技术 / 国际视野）。
- 新增接口：`GET /api/overview`、`GET /api/sources/templates`、`GET /api/calendar/upcoming?days=N`、`GET /api/topics/{id}`（选题详情 + 证据）、`POST /api/items/{id}/topic`（条目转选题）、`POST /api/drafts/{id}/compose`（titles / hook / outline / polish / shorten / expand，未配置 AI 返回 503）、`GET /api/backup`（全库 JSON 备份）。
- `GET /api/items` 支持 `source_id` 来源筛选并返回 `count` / `limit` / `offset`。
- `Storage` 新增 `list_items(source_id)`、`get_item`、`count_items`、`items_trend`、`overview`、`export_backup`；`TopicEngine.candidate_from_item` 支持单条内容转化并应用排除词。
- `ai.py` 新增 `suggest_draft_titles` 与 `compose_draft_text`。
- MCP 新增工具：`get_overview`、`create_topic_from_item`、`compose_draft`。
- 新增 `tests/test_v040.py`，全量测试 165 项通过。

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
