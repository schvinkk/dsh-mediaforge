# Architecture

## Design principle

One reusable core, multiple optional surfaces. The web app, Universal Skill, DSH plugin and future website module must not fork business logic.

```
                 ┌────────────────────────────────────┐
                 │       MediaForge Core API          │
                 │ profile · sources · topics · drafts│
                 └──────────────────┬─────────────────┘
                                    │
       ┌────────────────┬───────────┼───────────────┬────────────────┐
       ▼                ▼           ▼               ▼
    Web App       Universal Skill  DSH Adapter   Future Site Module
                    (portable)    (optional)      (after stable API)
       │                │           │               │
       └────────────────┴───────────┴───────────────┘
                                    │
                 ┌──────────────────┴─────────────────┐
                 ▼                  ▼                 ▼
            Source adapters     Model adapters   Platform adapters
            RSS / public web    provider-neutral  official APIs only
```

## Core domains

- **Source**: canonical URL, source type, publisher, license/terms note, fetch time, publication time, trust metadata.
- **ContentItem**: canonical story identity and deduplication fingerprint. A separate many-to-many source-observation relation preserves each feed's title, URL, excerpt, author, publication time and fetch time, even when several feeds point to the same canonical URL.
- **CreatorProfile**: niche, audience, tone, topic preferences and excluded topics. User-editable; imported archive analysis is advisory and never silently overwrites it.
- **CreatorArticle**: locally imported author-owned article text, source URL, platform, content hash and character count. Used for creator-controlled analysis; not automatically sent to model providers.
- **TopicCandidate**: linked content items, lifecycle, transparent relevance/recency/evidence explanation and editorial opportunity notes. Current v1 is deterministic rule scoring, not semantic AI.
- **ResearchBrief**: claims, supporting sources, counter-evidence, unknowns and fact-check status.
- **Draft**: canonical draft, revision history, source references and human approval state.
- **PlatformVariant**: platform-specific copy, layout constraints, assets and export status.
- **PublicationRecord**: only verified submission/publication outcomes and user-provided analytics.

## Universal Skill is not a DSH plugin

The Skill is a portable workflow specification. It contains role, process, output contracts, safety rules, source-attribution rules, templates and examples. It must not assume that a specific tool, API, browser, MCP server or local executable exists.

At runtime it should:
1. Inspect the active AI client's available tools/capabilities.
2. Use connected search/browser/repository tools only when actually available and authorized.
3. Otherwise request source links or supplied material and operate in instruction-only mode.
4. Clearly separate what it researched, what it inferred and what it could not verify.
5. Never claim to publish, fetch private account analytics or create images unless the active environment exposes the required capability.

The DSH adapter is a thin optional wrapper around the same core workflows and API.

## Source pipeline

```
Source Registry
  -> Fetch (per-source policy and rate limit)
  -> Normalize
  -> Canonicalize URL + deduplicate
  -> Persist canonical content identity + per-source observations and permitted excerpts
  -> Cluster related stories
  -> Score freshness / cross-source coverage / profile relevance
  -> Human topic selection
  -> Research brief with evidence
```

A rank on one platform is not a universal measure of demand. Scores must expose their components and missing data. Do not synthesize unavailable engagement numbers.

> **Source boundary**: the current discovery pipeline ingests RSS/Atom and public sources only; it does **not** read Douyin/Xiaohongshu/Weibo real-time hot lists, in-platform search, or engagement metrics. Rule-based topic scores are not traffic predictions.

## Platform capability levels

Each platform is described along four independent levels that must not be conflated:

1. **Content adaptation** — generate copy, structure and assets for the platform.
2. **Manual publishing** — checklist, copy/export, open the platform creation center.
3. **Official account connection** — OAuth or documented credential connection.
4. **Auto-publish / data read** — available only when API, scope, app review and account eligibility all line up.

The machine-readable registry lives in `mediaforge/feature_status.py`, mirrored to `mediaforge/capabilities.json`, `docs/FEATURE_STATUS.md` and `GET /api/capabilities`. A connector that has code but has not been verified with a real account is marked `needs_real_credentials`, not "integrated".

## Model abstraction

Model providers are adapters behind a common interface. Provider credentials are user-supplied, stored outside source control, redacted from logs, and never returned in API responses. Prompts and output schemas remain provider-neutral. Since 0.5.0, local users can store one OpenAI-compatible profile (base URL, model, key, loopback-HTTP opt-in) in `ai_settings.json` beside the database with `0600` permissions; environment variables still take precedence and lock the local file. Local fallbacks (`local_writer.py`: outline generation and rule-based 7-platform adaptation) sit alongside the AI adapter so the core workflow remains usable without any provider.

## Local-first creator workflow (0.5.0)

```
Track preset → 51 public feeds / 9 categories → Rule-scored topics
  ├─ Local outline (local-outline-v1, no AI) → editable draft
  └─ Optional AI draft / evidence analysis (OpenAI-compatible provider)
Draft → Local adapter (local-adapter-v1) or AI adapter → 7 platform variants
  → Publishing assistant (checklist JSON/MD, platform links, manual published mark)
  → Calendar / diagnosis / imported performance notes
```

The local Web workspace (`mediaforge/web/`, mirrored byte-for-byte in `web/`) uses a warm editorial theme, 12 creator-track presets that prefill profile fields, and a topic desk with four primary actions plus a collapsible "更多操作" area. The hosted Edge Function mirrors source templates and APIs while keeping account credentials in Supabase Vault-backed encryption.

## Account authorization and publishing boundary

Account connections are provider-specific integrations, not shared username/password login automation. Use official OAuth or another documented authorization flow only. Request the narrowest scopes needed for the selected capability; keep access/refresh tokens encrypted at rest, redact them from logs and API responses, and support disconnect/revocation. Authorization, account profile read, analytics read, draft creation, media upload and publish are separate capabilities and must be checked independently. A successful account connection does not imply publish permission. Every publish action requires a user-visible preview and explicit confirmation, an idempotency strategy, and a persisted provider response. If an official API does not expose a capability for the user's account type or region, show it as unavailable and provide a compliant manual export/checklist. Never collect platform passwords, bypass MFA/CAPTCHA, automate private web sessions or claim success without a provider-confirmed response.

## Publishing boundary

Each platform adapter declares supported capabilities and authorization requirements. Prefer official documented APIs. When no permitted publishing API is available, generate export files and a manual publishing checklist instead of automating browser interactions or bypassing platform protections.

## Deployment

The initial local MVP uses Python standard library and static assets. SQLite persists sources, feed items, creator profiles, imported creator articles and topic candidates. A Python wheel bundles the Web assets; Docker/Compose deployment is provided for local use. Background jobs and external connectors will be added only with tests and documented configuration. Website multi-tenancy is a later phase.
