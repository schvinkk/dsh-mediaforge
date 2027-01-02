# Roadmap

This roadmap distinguishes product intent from shipped functionality. A checkbox is marked complete only after implementation and verification.

## Phase 0 — Project foundation

- [x] Public repository with the original code released under the custom Non-Commercial License 1.0 (SPDX `LicenseRef-Schvinkk-ZFluentK-NonCommercial-1.0`, see LICENSE); third-party dependencies keep their own licenses.
- [x] Product overview, architecture direction, attribution policy.
- [x] Runnable standard-library local server and responsive workspace shell.
- [x] Automated tests and CI (Python 3.10–3.13; keep expanding coverage).
- [x] Persistent local SQLite database and initial schema.

## Phase 1 — Useful local MVP

- [x] Source registry with provenance timestamps, request limits, fetch error status, enable/disable controls and OPML import/export.
- [x] RSS/Atom ingestion with canonical URL normalization, deduplication and timestamps.
- [x] Import local articles (Markdown, HTML, TXT) with deduplication and local text statistics.
- [x] Export creator archive as JSON or Markdown; JSON archive import supports round-trip backups, with the workspace batching up to 100 articles within server request limits.
- [x] Local creator profile with editable niche, audience, tone and topic boundaries (manual setup; imported archive currently provides heuristic statistics only).
- [x] Basic rule-based topic suggestions with keyword/recency scoring and explanations.
- [x] Source-grounded Markdown research brief export with evidence links and verification checklist.
- [x] Topic inbox with status filters and lifecycle actions (save, in progress, done, dismiss).
- [x] Opt-in AI account profile suggestions from imported article samples; suggestions do not auto-save.
- [x] Initial creator writing-style signature from imported archives (article/paragraph/sentence length distributions, paragraph/list structure, first-/second-person and question/CTA signals, platform mix; passed as measured evidence into opt-in AI profile analysis).
- [ ] Deeper semantic account profile and writing-style model with evidence calibration.
- [x] Local editorial calendar with timezone-aware scheduling, platform/status filtering, topic linkage, manual status tracking and RFC 5545 iCalendar export.
- [ ] Search and tagging.
- [x] End-to-end API and ingestion tests using local fixtures; no dependency on live platform scraping.

**Current verified slice:** a user can run locally, add RSS sources, ingest and deduplicate items, import an article archive, create an editable profile, generate multi-source topic candidates, manage topic status, export a source-grounded brief, and use an AI provider to create/edit/save a draft and platform variants. **Remaining acceptance:** deeper semantic profile analysis.

## Phase 2 — Research and AI writing

- [x] Initial OpenAI-compatible model interface with environment-only credentials and secret-safe status/errors.
- [x] Topic-based AI draft generation from source-grounded research briefs.
- [x] Draft and platform-variant prompts use the creator's editable profile and aggregate writing-style signature without sending full article bodies through this context.
- [x] Optional evidence-assisted AI drafts that consume the latest saved analysis for the same topic and retain its research_analysis_id for provenance.
- [ ] Additional provider-specific adapters for non-compatible APIs.
- [x] Rule-generated research briefs with source links, evidence status and verification checklist.
- [x] Initial opt-in AI claim/evidence organizer with locally validated exact quotes, supporting/contradicting excerpts, unresolved questions and manual-verification flags; versioned local history records model/time/source/claim counts and supports Markdown export; not independent fact verification.
- [ ] Deeper AI-assisted research briefs with original-page retrieval, claim-level corroboration and counter-evidence.
- [x] First AI-generated article draft and platform-specific Markdown variants.
- [ ] Structured outlines, title alternatives, summaries and editorial template library.
- [x] Source verification checklist and explicit single-source/multi-source caveats in research briefs.
- [ ] Claim-level fact-check automation and richer human approval checkpoints.
- [ ] Prompt templates and reusable editorial workflows.

**Acceptance:** generated drafts link back to source records; unsupported claims are flagged; model provider can be changed without changing the workflow.

## Phase 3 — Multi-platform formatting

- [x] Initial platform capability/output-contract registry for seven target platforms (exact platform limits and native markup remain to be verified).
- [x] Basic safe WeChat HTML export for drafts/variants.
- [ ] WeChat article themes, visual preview and official-editor validation.
- [x] AI Markdown variants for Xiaohongshu card scripts and Douyin image-text/storyboard copy.
- [x] AI Markdown variants and output profiles for Weibo, Baijiahao, Zhihu and Toutiao.
- [ ] Image generation, actual card layout and exportable asset packages.
- [x] AI-assisted platform-specific Markdown variants stored against source drafts.
- [ ] Cross-platform version comparison, reusable templates and final HTML/card export packages.

**Acceptance:** one approved source draft can produce independently editable platform variants and export packages.

## Phase 4 — Publishing and analytics

- [x] Initial official API capability review and platform-by-platform authorization/publishing boundary catalog; provider-specific eligibility still requires revalidation at integration time.
- [x] Encrypted account-token vault, account metadata repository, OAuth state/PKCE primitives, safe account inventory and local token revocation.
- [x] Douyin website-app OAuth, profile read, explicit token refresh and confirmed image-text submission with local idempotency/review-state tracking; video publishing and moderation polling remain separate.
- [x] WeChat Official Account AppID/AppSecret connection with encrypted credentials, stable access-token refresh, cover/body media upload, sanitized draft creation, explicit publish submission and remote publish-status polling; eligibility is account-specific.
- [x] Draft submission where official, authorized interfaces permit it (WeChat connector); other platforms remain unavailable until their APIs are verified.
- [x] Platform-aware manual publishing checklist with Markdown export fallback; clipboard integration remains pending.
- [x] Initial user-facing content preflight with explainable editorial warnings, source-review prompts and recommendations; not official moderation or factual verification.
- [x] Import creator-provided analytics and map metrics to a normalized schema (JSON import, deduplication, platform/account/date/post/metric/source fields, filterable archive).
- [x] Initial creator-performance feedback report over imported observations (strict same-platform/account/metric/unit grouping, explicit post ID/title attribution, observation counts and latest/average/min/max values); causal topic/format recommendations and automatic platform-data sync remain pending.

**Acceptance:** no login bypass or unauthorized automation; each platform integration has documented scopes, limitations and user consent.

## Phase 5 — Universal Skill and DSH adapter

- [x] Initial platform-agnostic Universal Skill instructions and examples (client conformance still pending).
- [x] Initial local MCP host configuration notes for Claude Desktop, Cursor and VS Code; cloud-hosted clients still require an explicit trusted bridge.
- [x] Skill capability negotiation distinguishes instruction-only, HTTP API and optional MCP tool-enabled modes.
- [x] Optional standards-based MCP stdio adapter wrapping the same core API.
- [x] Optional DSH-native plugin wrapping the same core API (six `mediaforge_*` tools + Web panel + local-service auto-start; see docs/DSH_PLUGIN.md).
- [x] Automated in-memory MCP client test for tool discovery and calls.
- [ ] Manual compatibility test matrix across supported AI hosts.

**Acceptance:** the Skill remains useful as a portable instruction package even when no DSH plugin is installed. External actions are never claimed unless the active client actually provides the required tools.

## Phase 6 — Website module

- [x] Add a dedicated DSH MediaForge discovery/product page and homepage card to the `schvinkk/xiaokai-useful-box` site; use a separate hash route and the site's existing hub registry.
- [x] Add a configurable HTTPS-only handoff to a separately hosted MediaForge workspace; the entry remains disabled until an operator supplies its URL.
- [x] Add site CI checks for inline JavaScript syntax and MediaForge card/route/view wiring.
- [ ] Stable hosted API, user authentication, per-user tenant/data isolation and authorization.
- [ ] Production backend deployment, encrypted secret management, backups, observability and security review.
- [ ] Enable the online workspace URL after the hosted backend passes the security and operational acceptance checks.
- [ ] Website account integration, usage limits and optional billing only after product quality and licensing review.

**Acceptance:** the current website integration is a product/discovery section, not an exposed administration endpoint. The standalone core remains decoupled; public workspace access stays disabled until authentication, tenant isolation, persistence, backups and security controls are production-ready.

## Phase 7 — Package and release operations

- [x] Declare the 0.3.0 package version consistently in package metadata and runtime.
- [x] Build wheel and source distributions and validate metadata, installed Web assets and console entry points in CI.
- [x] Add tag-driven GitHub Release automation, release assets and the Universal Skill ZIP.
- [x] Add PyPI Trusted Publishing workflow using GitHub OIDC and a dedicated `pypi` environment.
- [ ] Configure the first PyPI Trusted Publisher for owner `schvinkk`, repository `dsh-mediaforge`, workflow `release.yml`, environment `pypi`.
- [x] Deep-optimize the workspace into a 10-view SPA and add the 0.4.0 overview/templates/compose/backup APIs.
- [x] Push the release tag `v0.4.0`, `v0.4.1` and `v0.4.3`; verify GitHub Release assets.
- [ ] Configure PyPI Trusted Publisher once and verify PyPI publication (GitHub Release is independent and already published).
- [x] Align the hosted Supabase Edge Function with local 0.4.x APIs (overview, templates, item→topic, compose, calendar upcoming, checklist, backup, Markdown/WeChat HTML export) and add hosted contract harness tests.
- [x] Release `v0.5.0` 创作者编辑部（Editorial Studio）: warm editorial redesign, 12 track presets in creator profile, 51 public templates across 9 categories, local no-AI outline and platform adapter, in-app AI settings with 8 presets/custom relay and connection test, publishing assistant with JSON checklist, updated README/banner/screenshots and docs.
- [x] Expand `v0.5.0` test coverage: Python 181 passed / 1 skipped / 37 subtests, hosted Edge harness 49 checks, byte-identical `web/` and `mediaforge/web/` mirrors, real browser walkthrough of key flows.
- [x] Release `v0.6.0` ContentKit + visual asset pack: `POST /api/quick-create` local/AI complete content kit (titles, cover title, hooks, outline, draft, summary, card points, hashtags, first comment, publishing tips, manual topic), local 4-theme SVG cover/card previews (`GET /api/drafts/{id}/visuals`), ZIP publishing pack (`GET /api/drafts/{id}/asset-pack`), bulk 7-platform local variants (`POST /api/drafts/{id}/variants/bulk`), multi-step Quick Create view wired into editor/calendar/format/publish, docs & 12 new regression tests.
- [x] Polish `v0.5.1`: rewrite local no-AI outline into copy-ready opening/body/closing sections with cleaned RSS summaries and relevance checks; clean local platform variants (no blockquote scaffolding, placeholders or Markdown markers in Xiaohongshu output, boundary-aware clipping, continuous card numbering); labeled swipe navigation on phones/tablets ≤820px; align AI settings docs with real API contract; 183 tests passed.

**Acceptance:** a release is complete only when the expected version appears on PyPI and the matching GitHub Release contains the wheel, source archive and Skill package. GitHub Releases through v0.6.0 are published and verified; PyPI remains pending Trusted Publisher setup.

## Non-goals and safeguards

- No guarantee of virality, ranking, traffic-pool entry or revenue.
- No fabricated trend metrics or engagement numbers.
- No scraping behind login, CAPTCHA, paywall or access controls.
- No platform publishing until API terms, permissions and user authorization are verified.
- Respect copyright, source attribution, privacy, platform terms and rate limits.
