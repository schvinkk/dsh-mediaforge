# Roadmap

This roadmap distinguishes product intent from shipped functionality. A checkbox is marked complete only after implementation and verification.

## Phase 0 — Project foundation

- [x] Public repository and MIT license for original code.
- [x] Product overview, architecture direction, attribution policy.
- [x] Runnable standard-library local server and responsive workspace shell.
- [ ] Automated tests and CI.
- [ ] Persistent local database and migrations.

## Phase 1 — Useful local MVP

- [ ] Source registry with enable/disable, health status, rate limits and provenance.
- [ ] RSS/Atom ingestion with canonical URL normalization, deduplication and timestamps.
- [ ] Import/export articles (Markdown, HTML, TXT, JSON).
- [ ] Local creator profile with editable niche, audience, tone and topic boundaries.
- [ ] Topic inbox with filters, saved items and source evidence.
- [ ] Basic keyword and recency scoring with transparent explanations.
- [ ] Search, tagging and content calendar.
- [ ] End-to-end tests using fixtures; no dependency on live platform scraping.

**Acceptance:** a user can install locally, add RSS sources, ingest and deduplicate items, create an editable profile, save a topic, and export a research brief without configuring an AI provider.

## Phase 2 — Research and AI writing

- [ ] Provider-neutral model interface (OpenAI-compatible endpoint plus adapters where required).
- [ ] User-supplied API keys stored locally and never returned by APIs or logs.
- [ ] Research briefs with source links and claim/evidence separation.
- [ ] Outline, title variants, article draft, summary and platform-specific rewrites.
- [ ] Fact-check checklist, uncertainty labels and human approval checkpoints.
- [ ] Prompt templates and reusable editorial workflows.

**Acceptance:** generated drafts link back to source records; unsupported claims are flagged; model provider can be changed without changing the workflow.

## Phase 3 — Multi-platform formatting

- [ ] Platform capability registry (length, title, markup, image and hashtag constraints).
- [ ] WeChat article HTML themes and preview/export.
- [ ] Xiaohongshu carousel copy and image-card planning.
- [ ] Douyin image-text copy and cover text.
- [ ] Weibo, Baijiahao, Zhihu and Toutiao format profiles.
- [ ] Cross-platform version comparison and reusable templates.

**Acceptance:** one approved source draft can produce independently editable platform variants and export packages.

## Phase 4 — Publishing and analytics

- [ ] Official API capability and authorization review per platform.
- [ ] Draft submission only where official, authorized interfaces permit it.
- [ ] Manual publishing checklist and clipboard/export fallback.
- [ ] Import creator-provided analytics and map metrics to a normalized schema.
- [ ] Feedback loop for topic and format performance.

**Acceptance:** no login bypass or unauthorized automation; each platform integration has documented scopes, limitations and user consent.

## Phase 5 — Universal Skill and DSH adapter

- [ ] Complete platform-agnostic Skill instructions and examples.
- [ ] Client compatibility notes for ChatGPT, Claude, Gemini, DeepSeek, Qwen, Doubao, Kimi, GLM and other compatible assistants.
- [ ] Tool capability negotiation: distinguish instruction-only use from connected search/API tools.
- [ ] Optional DSH plugin wrapping the same core API.
- [ ] Conformance examples and manual compatibility test matrix.

**Acceptance:** the Skill remains useful as a portable instruction package even when no DSH plugin is installed. External actions are never claimed unless the active client actually provides the required tools.

## Phase 6 — Website module

- [ ] Stable API, authentication and tenant isolation.
- [ ] Deployment, backups, observability and security review.
- [ ] Embeddable website section and account integration.
- [ ] Usage limits and optional billing only after product quality and licensing review.

**Acceptance:** website integration is a consumer of the stable standalone product, not a shortcut that couples the core to the website.

## Non-goals and safeguards

- No guarantee of virality, ranking, traffic-pool entry or revenue.
- No fabricated trend metrics or engagement numbers.
- No scraping behind login, CAPTCHA, paywall or access controls.
- No platform publishing until API terms, permissions and user authorization are verified.
- Respect copyright, source attribution, privacy, platform terms and rate limits.
