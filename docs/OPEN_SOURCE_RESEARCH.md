# Open-source ecosystem research and integration decisions

This document records why MediaForge studies existing projects, what it intends to reuse, and what must remain independently implemented. A repository being listed here does **not** mean its code has been copied or its service is already integrated.

## Research principles

1. Prefer mature, maintained projects over rebuilding commodity infrastructure.
2. Separate architecture inspiration, optional external-service integration, and direct code reuse.
3. Do not copy source code, assets, datasets, prompts, or brand elements until the exact upstream license and redistribution conditions have been reviewed.
4. Keep the MediaForge core behind stable interfaces so an external tool can be replaced without rewriting creator workflows.
5. Record upstream project, author/maintainer, license, version or commit, exact reused material, modifications, and attribution before every direct reuse.

## Projects studied

| Project | What it contributes to the ecosystem | MediaForge decision |
|---|---|---|
| [TrendRadar](https://github.com/sansan0/TrendRadar) | Multi-platform trend aggregation, ranking dashboards, RSS and AI/MCP-oriented workflows. | Study its source-adapter model, trend normalization and operator workflow. License is GPL-3.0; no code copied. Consider an optional integration boundary only after API and license review. |
| [RSSHub](https://github.com/DIYgod/RSSHub) | Large community-maintained network of RSS routes for websites and services. | Use as an optional feed source when a user operates or is authorized to use an RSSHub instance. Do not bundle its route code. Upstream license is AGPL-3.0. |
| [Doocs/md](https://github.com/doocs/md) | WeChat-oriented Markdown editing, rendering and article formatting workflow. | Study preview, theme and WeChat output UX. No code/assets copied. Verify the exact current license and asset terms before any embedding or redistribution. |
| [md2](https://github.com/brycewang-stanford/md2) | Markdown conversion and multi-platform publishing workflows, including agent-facing integration patterns. | Study platform-specific conversion contracts and tool boundaries. No code copied. Verify exact upstream license, dependencies and API behavior before integration. |
| [MediaCrawler](https://github.com/NanmiCoder/MediaCrawler) | Historical example of multi-platform public-content collection. | Excluded from implementation. The upstream project was archived and its code removed; its historical non-commercial learning license is not suitable for reuse in this product. Do not use mirrors or historical copies as a shortcut. |

See [CREDITS.md](../CREDITS.md) for the project-level attribution and license register. Upstream status and licenses can change; re-check before each release.

## How the research affects the architecture

### 1. Trend discovery

MediaForge will define a provider-neutral SourceAdapter contract. RSS/Atom is the first native implementation. Later adapters may connect to:
- public trend endpoints with documented access;
- a user-operated TrendRadar instance, if its exposed interface and license conditions permit the deployment model;
- RSSHub feeds supplied by the user;
- official publisher, newsroom and project feeds.

The core stores normalized records and provenance, not provider-specific response shapes.

### 2. Content formatting

MediaForge will own a canonical content document model and a platform capability registry. Each renderer converts the canonical document into a target format (for example, WeChat HTML, Xiaohongshu card copy, Douyin image-text copy, Weibo text, Zhihu long-form Markdown).

Doocs/md and md2 are UX and conversion references, not assumed dependencies. Direct reuse requires a license review and a recorded decision.

### 3. AI and agent interoperability

The core API and Universal Skill remain vendor-neutral. External tools are optional adapters:
- A client with search tools can research source material.
- A client without tools can still use the Skill with user-provided materials.
- A DSH plugin may expose the same API as a convenience layer.
- No client is described as natively compatible until its actual installation and tool contract are tested.

### 4. Original MediaForge capabilities

The intended original value is not another generic hot-list dashboard. It is the connection between:
- a creator's imported archive and editable account profile;
- source-backed trend evidence and transparent uncertainty;
- topic fit and editorial differentiation;
- a research brief with claim-to-source traceability;
- platform-specific variants and post-publication feedback.

These are product hypotheses, not completed features. They must be validated with real creator workflows and test fixtures.

## Current implementation boundary

Implemented in the repository today:
- native RSS/Atom parsing and normalization;
- first OpenAI-compatible AI writing adapter with environment-only credentials and local draft persistence;
- SQLite source and content persistence;
- public-feed URL validation, redirect checks, response-size and timeout limits, and per-host request spacing;
- local creator article import and heuristic text statistics;
- editable manual creator profile;
- transparent keyword/recency topic candidate scoring.

Not yet implemented:
- TrendRadar/RSSHub service adapters;
- broad social-platform trend APIs;
- cross-source semantic clustering and corroboration;
- semantic creator profile modeling;
- provider-specific adapters for non-OpenAI-compatible APIs and AI-assisted research briefs;
- multi-platform renderers and publishing integrations.

No third-party project code has been copied into these implemented components.
