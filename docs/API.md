# HTTP API reference

The API is served by the local MediaForge process, defaulting to http://127.0.0.1:8765. Loopback mode validates Host and Origin headers to mitigate browser-based DNS rebinding. Binding to a non-loopback address is refused unless `MEDIAFORGE_AUTH_TOKEN` is configured; when configured, every `/api/` request must include `Authorization: Bearer <token>`. The token is compared in constant time and is never returned by the API. This is a single-user local-first service, not a multi-tenant deployment.

Unless noted, request and response bodies use UTF-8 JSON. The API is local-first; it does not publish to social platforms.

## Health and source registry

| Method | Path | Purpose |
|---|---|---|
| GET | /api/health | Version and implemented capability list |
| GET | /api/dashboard/summary | Local counts for sources, items, imported articles, topics and drafts |
| GET | /api/overview | Workbench overview: counts, 14-day item trend, upcoming calendar, hot topics, latest items, active sources |
| GET | /api/sources | List configured sources |
| POST | /api/sources | Add one source: name and url |
| PUT | /api/sources/{id} | Enable/disable a source with enabled boolean |
| POST | /api/sources/{id}/sync | Sync one enabled source |
| POST | /api/sources/sync | Sync all enabled sources |
| POST | /api/sources/import-opml | Import OPML from JSON field opml |
| GET | /api/sources/export-opml | Export current source list as OPML |
| GET | /api/sources/templates | Curated public RSS/Atom subscription templates grouped by category (51 templates, 9 groups) |
| GET | /api/items?limit=50&offset=0&q=keyword&source_id=1 | Read or search normalized feed items; `source_id` filters by source and the response includes `count` |
| POST | /api/items/{id}/topic | Turn one collected item into a scored topic candidate (honors profile excluded_keywords) |

Example add source:

    POST /api/sources
    {"name":"Example","url":"https://example.org/feed.xml"}

OPML import accepts a JSON object containing the OPML XML text. Duplicate URLs are skipped. Invalid or unsupported feed URLs are not added.

## Creator archive and profile

| Method | Path | Purpose |
|---|---|---|
| GET | /api/profile | Read editable creator profile |
| PUT | /api/profile | Update niche, audience, tone, keywords and excluded_keywords |
| POST | /api/articles/import | Import local article text |
| GET | /api/articles | List imported article metadata |
| GET | /api/articles/export?format=json or markdown | Export creator archive content |
| GET | /api/profile/analysis | Return heuristic archive statistics |
| POST | /api/profile/analyze | Opt-in AI profile suggestions; does not overwrite profile |

Article import body:

    {
      "articles": [
        {
          "title": "My article",
          "content": "# Heading\nArticle text...",
          "source_url": "https://example.org/article",
          "platform": "wechat"
        }
      ]
    }

Supported input content: plain text, Markdown and HTML. The importer accepts either `content` or `content_text`, so a JSON response from `/api/articles/export?format=json` can be posted back to `/api/articles/import` without manually reshaping records. Each API request accepts up to 20 articles; the Web workspace can select a JSON archive containing up to 100 articles and submits it in validated batches. Import is local; the full article body is not included in the article-list response. The heuristic analysis reports article/paragraph/sentence length distributions, paragraph structure, first-/second-person mention rates, question/CTA patterns, platform distribution and frequent terms. These are descriptive local text signals, not semantic account understanding, quality scores or audience demographics. The opt-in AI profile suggestion receives up to ten article excerpts plus the style signature calculated over the same sample window; its evidence examples are restricted to exact imported article titles, and confidence is capped for small samples. It never saves suggestions automatically.

## Editorial calendar

| Method | Path | Purpose |
|---|---|---|
| GET | /api/calendar?start_date=YYYY-MM-DD&end_date=YYYY-MM-DD&platform=douyin&status=planned | List and filter local content plans |
| GET | /api/calendar/export.ics | Export up to 1,000 local plans as an RFC 5545 iCalendar file |
| GET | /api/calendar/upcoming?days=7 | List scheduled plans within the next N days (default 7) |
| POST | /api/calendar | Create a scheduled content plan |
| PUT | /api/calendar/{id} | Update title, scheduled time, platform, status, notes or linked topic/draft |
| DELETE | /api/calendar/{id} | Delete a plan without deleting its topic or draft |

A calendar entry requires a title and an ISO 8601 scheduled_at value with an explicit timezone offset. Stored times are normalized to UTC. Platform is optional and must be one of the seven supported output profiles. Status values are planned, ready, published and cancelled. The published value is a creator-maintained record only; it does not trigger or verify platform publication. Optional topic_id and draft_id links are checked against local records and are cleared if the linked record is later deleted.

## Topics and research briefs

| Method | Path | Purpose |
|---|---|---|
| POST | /api/topics/generate | Generate candidates from recent collected items |
| GET | /api/topics | List candidates; optional status filter |
| GET | /api/topics/{id} | Topic detail with score breakdown fields and source evidence list |
| PUT | /api/topics/{id} | Set status |
| GET | /api/topics/{id}/brief | Get source-grounded brief as JSON |
| GET | /api/topics/{id}/brief?format=markdown | Downloadable Markdown brief |
| POST | /api/topics/{id}/brief/analyze | Opt-in AI claim/evidence organization over stored titles and RSS excerpts; every quote is checked locally against its source excerpt |
| GET | /api/topics/{id}/brief/analyses | List saved analysis metadata for a topic |
| GET | /api/research-analyses/{id} | Read a saved full research analysis record |
| GET | /api/research-analyses/{id}/export.md | Download a saved research analysis as Markdown |

Allowed topic statuses: suggested, saved, in_progress, done, dismissed.

Generation body:

    {"limit": 100}

The topic score is deterministic rule ranking based on keyword relevance, recency, evidence count and excerpt completeness. Similar headlines are clustered heuristically. Neither the score nor the cluster proves independent factual corroboration or predicts traffic. The opt-in AI research analysis labels claims as excerpt-supported, conflicting, contradicted or lacking excerpt evidence. It accepts only evidence keys belonging to the selected brief and exact contiguous quotes found in the stored source title or RSS excerpt. The analyzer sends at most 20 source observations with excerpts capped at 1,800 characters each. Each successful run is saved locally with model name, timestamp, source count and claim count; the complete analysis can be read back by its record ID. This is quote matching, not external fact verification: excerpts may be incomplete, sources may share an upstream origin, and every claim remains subject to opening the original source and human review.

## Manual publishing checklist

| Method | Path | Purpose |
|---|---|---|
| GET | /api/publishing/checklist?platform=douyin | Download a platform-aware manual publishing checklist as Markdown |

Supported platform identifiers: wechat, xiaohongshu, douyin, weibo, baijiahao, zhihu and toutiao. The checklist combines shared editorial, source, rights, privacy and preview checks with platform-specific reminders. It is an operational aid, not an official platform policy or moderation result. It does not publish content or verify account permissions. Platform variants in the workspace provide a direct checklist download beside the Markdown export.

## Content diagnostics

| Method | Path | Purpose |
|---|---|---|
| POST | /api/content/diagnose | Run explainable editorial checks on a supplied title/body and optional target platform |

Request example:

    {"title":"Example title","body":"Article text...","platform":"wechat","source_urls":["https://example.org/source"]}

The endpoint returns issue codes, severity, evidence snippets, recommendations and limitations. Checks include title clarity heuristics, sensational/absolute phrasing, numeric or time-bound claims that need source review, paragraph structure and visible source markers. It does not fetch or verify the supplied URLs, determine legal compliance, predict reach, or reproduce a platform's official moderation decision. It is an editorial preflight, not a substitute for human review.

## AI writing and platform variants

| Method | Path | Purpose |
|---|---|---|
| GET | /api/ai/status | Check whether a provider is configured; never returns the API key |
| GET | /api/platforms | List platform output contracts |
| GET | /api/integrations | Return researched platform authorization/read/publish capability boundaries; does not imply live connectors |
| GET | /api/accounts | List connected-account metadata without returning credentials |
| DELETE | /api/accounts/{id} | Revoke local account record and erase locally stored token ciphertext |
| POST | /api/accounts/douyin/oauth/start | Create a short-lived Douyin OAuth authorization URL and server-side state |
| POST | /api/accounts/wechat/connect | Validate WeChat Official Account AppID/AppSecret and store AppSecret encrypted |
| POST | /api/accounts/{id}/wechat/covers | Upload a JPEG permanent thumbnail cover (64 KiB maximum) |
| POST | /api/accounts/{id}/wechat/images | Upload a JPEG/PNG inline article image (less than 1 MiB) |
| POST | /api/accounts/{id}/wechat/drafts | Create a sanitized WeChat draft |
| GET | /api/accounts/{id}/wechat/drafts | List locally tracked drafts (not a remote WeChat draft-box listing) |
| GET | /api/accounts/{id}/wechat/analytics?report_type=account_summary&begin_date=YYYY-MM-DD&end_date=YYYY-MM-DD | Read current WeChat published-content analytics for the connected account |
| POST | /api/accounts/{id}/wechat/publish | Explicitly submit a tracked draft with local idempotency protection |
| POST | /api/accounts/{id}/wechat/publish-status | Query the provider-side publish task status |
| POST | /api/accounts/{id}/refresh | Explicitly refresh a connected Douyin access token; never returns token material |
| POST | /api/accounts/{id}/douyin/images | Upload one JPEG/PNG/WebP image to Douyin; raw binary request body |
| POST | /api/accounts/{id}/douyin/publish-image-text | Submit an image-text post after explicit confirmation and local idempotency reservation |
| GET | /api/accounts/{id}/publications | List local submission records and provider review identifiers |
| POST | /api/accounts/{id}/publications/{submission_id}/resolve | Unlock an uncertain submission only after explicit user confirmation that it is absent in Douyin |
| GET | /oauth/douyin/callback | Validate OAuth state, exchange the code server-side and read the authorized profile |
| POST | /api/drafts/generate | Generate a draft from a topic research brief |
| POST | /api/drafts/{id}/compose | AI writing assistant: `action` = titles / hook / outline / polish / shorten / expand; never overwrites the draft; returns 503 when AI is not configured |
| GET | /api/drafts | List draft metadata |
| GET | /api/drafts/{id} | Read a saved draft |
| PUT | /api/drafts/{id} | Save edits; previous body is retained in revision history |
| GET | /api/drafts/{id}/revisions | List saved revisions |
| GET | /api/drafts/{id}/export | Export Markdown; format=html gives basic WeChat HTML |
| POST | /api/drafts/{id}/variants | Generate a platform-specific Markdown variant |
| GET | /api/drafts/{id}/variants | List variants |
| GET | /api/draft-variants/{id}/export | Export a variant as Markdown; format=html is available for WeChat variants |
| POST | /api/quick-create | ContentKit: turn an idea (or existing topic) + notes into a structured local/AI content kit, topic, draft and platform variant |
| GET | /api/drafts/{id}/visuals?platform=&theme=&limit= | Build local SVG cover and card previews (4 warm editorial themes); no AI call |
| GET | /api/drafts/{id}/asset-pack?platform=&theme= | Download a ZIP publishing pack with copy (MD/TXT), checklist, SVG cover/cards and metadata |
| POST | /api/drafts/{id}/variants/bulk | Generate local variants for all 7 platforms at once (`mode` only `local`; no AI call) |

Draft generation body:

    {"topic_id": 12, "instruction": "Use a practical, concise tone.", "use_latest_research_analysis": true}

When `use_latest_research_analysis` is true, the latest saved AI evidence analysis for the same topic is included as a fallible writing aid. The API rejects this option when no saved analysis exists. The writing prompt must preserve conflicts and uncertainty and must not treat excerpt matching or AI assessment labels as fact verification. The resulting draft stores the consumed `research_analysis_id` in its record for provenance; drafts created without this option keep that field null. Draft and platform-variant prompts also receive the user-authored creator profile plus aggregate style-signature statistics (the last ten imported articles); they receive no full imported article bodies through this context. These fields guide tone and structure only and are not facts or demographic inferences.

Variant generation body:

    {"platform": "xiaohongshu"}

Supported platform identifiers: wechat, xiaohongshu, douyin, weibo, baijiahao, zhihu, toutiao.

AI configuration is read from environment variables. See [AI_PROVIDERS.md](AI_PROVIDERS.md). The current adapter expects an OpenAI-compatible Chat Completions endpoint. Drafts and variants are saved locally and are never automatically published.

## Account integration catalog

`GET /api/integrations` returns a per-platform capability snapshot for account identity, content reading, analytics, draft creation, media upload and publishing. Douyin reports `connector_status=account_and_image_text_publish_implemented` for Douyin OAuth, profile reads and confirmed image-text submission; `wechat` reports `direct_api_publish_and_analytics_implemented` for encrypted AppSecret credentials, drafts, publishing submission, status polling and the four maintained published-content analytics interfaces. Other providers remain `not_implemented`. This endpoint is a capability/status catalog only and does not itself authorize accounts or perform provider operations. See [PLATFORM_INTEGRATION_RESEARCH.md](PLATFORM_INTEGRATION_RESEARCH.md) for official documentation links, known restrictions and implementation order.

| GET | /api/backup | Download a complete local JSON backup (sources, items, profile, topics, drafts, calendar, analytics) |

## Local API security



Default local use requires no token. Do not expose the process directly to the internet. For a controlled remote deployment, set both `MEDIAFORGE_HOST` (for example `0.0.0.0`) and a long random `MEDIAFORGE_AUTH_TOKEN`; send the token in the Authorization header on every API request. Use HTTPS at a trusted reverse proxy, firewall the service, and do not share the token. Static UI assets are not bearer-protected, but API routes are.

The bundled browser UI does not yet have a token-entry/session flow, so a remote browser session cannot use the API directly with this token mechanism; use an authenticated API client or keep the interactive UI on loopback until a proper browser authentication flow is implemented.

Docker Compose is a special local-only container setup: it binds the published host port to `127.0.0.1` and explicitly enables `MEDIAFORGE_ALLOW_LOCAL_CONTAINER_BIND`. The Dockerfile does not enable this exception by default. If you run the image directly with a non-loopback bind, configure `MEDIAFORGE_AUTH_TOKEN`; only set the local-container exception yourself when you have independently ensured the published host port is loopback-only. Never use that exception with a network-accessible published port.

## Request limits

- Standard JSON API request: 64 KiB.
- Article import request: 4 MiB; at most 20 articles and 1,000,000 total text characters.
- OPML import request: 600 KiB; OPML document maximum 512 KiB.
- Draft update request: 1 MiB; draft body maximum 500,000 characters.
- Creator archive export: 100 articles maximum and 10 MiB response limit.
- Remote feed response: 2 MiB; request timeout 8 seconds; per-host spacing is applied.

Limits may change as the API evolves. Clients should handle 4xx validation errors, 404 missing resources, 502 upstream failures and 503 missing AI configuration.


## Secure account foundation

The first account-security foundation is now present in the core library:

- AES-256-GCM authenticated encryption for access tokens, refresh tokens and OAuth PKCE verifiers.
- `MEDIAFORGE_TOKEN_ENCRYPTION_KEY` must be URL-safe base64 encoding of exactly 32 random bytes. Generate a key with `TokenVault.generate_key()` in a trusted local Python environment. Keep it in a secret manager or protected environment file; never commit it, put it in the database, or expose it to the browser.
- No plaintext fallback is permitted. If the key is missing or invalid, token writes fail closed.
- OAuth transaction helpers create cryptographically random state, S256 PKCE material, exact redirect-URI allowlist checks, and short-lived single-use state records.
- `GET /api/accounts` returns metadata only. `DELETE /api/accounts/{id}` clears the local encrypted token values; remote provider-side revocation is not claimed until a provider connector implements it.
- Account metadata and encrypted tokens are stored separately from public API responses. Connector code may obtain decrypted tokens through the internal repository method; never log or serialize that result.

This is the shared security/storage foundation used by the first real provider connector: Douyin website-app OAuth, server-side token exchange, basic public profile read and explicit access-token refresh are implemented. The remaining platforms still need reviewed provider-specific authorization flows and scopes. Publishing and analytics are not implemented by this account-identity slice. Back up the encryption key separately from the SQLite database: losing the key makes existing token ciphertext unrecoverable. Key rotation and re-encryption tooling remain a deployment prerequisite before production use.


## Douyin account authorization

The first live provider adapter supports Douyin website-app OAuth, basic public profile identity, image upload and image-text submission. Video publishing and analytics are not implemented.

Configure these environment variables on the MediaForge server only:

- MEDIAFORGE_TOKEN_ENCRYPTION_KEY: URL-safe base64 encoding of a random 32-byte key.
- MEDIAFORGE_DOUYIN_CLIENT_KEY and MEDIAFORGE_DOUYIN_CLIENT_SECRET: credentials from the Douyin Open Platform console.
- MEDIAFORGE_DOUYIN_REDIRECT_URI: exact registered HTTPS callback URL ending in /oauth/douyin/callback, with no query or fragment.
- MEDIAFORGE_DOUYIN_SCOPES: comma-separated minimum scopes. Defaults to user_info. video.create.bind is accepted only as a requested scope after the app has the relevant approval; the publishing adapter is not yet implemented.

The browser calls POST /api/accounts/douyin/oauth/start and navigates to the returned authorization_url. Douyin redirects to the configured callback. MediaForge validates the single-use state, exchanges the authorization code server-side, fetches the public profile and verifies the returned open_id before storing encrypted tokens. The callback query is redacted from application request logs. The browser and account inventory APIs never receive access_token or refresh_token values.

The provider documentation reviewed for the website-app flow describes OAuth state and the authorization-code exchange; it does not document PKCE parameters, so MediaForge does not send PKCE parameters to Douyin. Access-token refresh is available as an explicit user-triggered operation through POST /api/accounts/{id}/refresh. Automatic background refresh and refresh-token renewal are not implemented. Remote provider-side revoke, content listing, analytics, video publishing and provider-side review-status polling are also not yet implemented. DELETE /api/accounts/{id} clears local token ciphertext only; it does not revoke the authorization in Douyin.


### Douyin image-text submission

Publishing requires the Douyin application to be approved for the official “代替用户发布内容到抖音” capability and the user to grant the video.create.bind scope. Set MEDIAFORGE_DOUYIN_SCOPES=user_info,video.create.bind on the server and re-authorize the account after the app permission is approved. Do not request this scope before approval.

The workspace uploads images individually to POST /api/accounts/{id}/douyin/images using the raw image bytes as the request body, Content-Type image/jpeg, image/png or image/webp, and an X-File-Name header. The adapter enforces a 20 MiB per-image limit, validates the file signature, and keeps uploaded image IDs associated with the authorizing account. The provider documents up to 30 images per image-text post; the workspace additionally limits a single upload batch to 100 MiB.

The user reviews the caption, image list and visibility choice, then explicitly confirms in the workspace. The API independently requires confirm_publish=true. Caption length is limited to 1–1000 characters; visibility maps to Douyin private_status (0 public, 1 private, 2 friends), with private as the workspace default. The API also requires a unique idempotency_key and stores a local submission record before contacting the provider. Reusing the same key with the same content does not submit a second time. If the network outcome is unknown or the process stops mid-submission, the record remains unknown/submitting and the workspace blocks another submission until the creator checks the Douyin creator center. After manually confirming that the post is absent, the user may explicitly resolve the record to unlock a new attempt. This is local duplicate protection, not a provider-side idempotency guarantee.

A successful provider response is returned as HTTP 202 with status submitted_for_review. The official API states that a review period follows submission and the post is only visible to the author during review. MediaForge therefore does not report the post as publicly published. Provider-side moderation status polling and video publishing are not yet implemented.


### WeChat Official Account workflow

The WeChat connector uses direct Official Account AppID/AppSecret credentials, not OAuth and not a WeChat user password. AppSecret is encrypted with the same AES-GCM token vault; access_token is also encrypted and refreshed server-side through the stable-token endpoint before expiry. The account display name is a user-supplied label, not a verified profile field. The account owner must configure the server's IP allowlist in the WeChat public-platform console.

The workspace supports permanent JPEG thumbnail cover upload (64 KiB maximum), article-body JPG/PNG upload through WeChat's uploadimg endpoint (less than 1 MiB per image), sanitized HTML draft creation, explicit publish submission and remote publish-status polling. External image URLs are rejected in article HTML; body images must first be uploaded through the WeChat endpoint. Draft content is limited to fewer than 20,000 characters and less than 1 MiB; only an allowlist of formatting tags/attributes is retained. The draft must use a cover media_id uploaded for the same connected account.

Saving a draft does not publish it. The user must review the selected draft and explicitly confirm the publish request; the API independently requires confirm_publish=true and an idempotency_key. A successful freepublish/submit response is only a publish task acceptance, not proof that the article is public. Query freepublish/get and treat publish_status=0 as success; other states remain processing or failure/review outcomes. If the submission result is unknown, the workspace blocks another attempt until the user checks the WeChat backend and explicitly confirms that no article was published.

**Eligibility limitation:** WeChat's reviewed publishing-capability guidance states that from July 2025 personal-subject accounts, uncertified enterprise-subject accounts and accounts that cannot be certified lose access to the relevant publish APIs. MediaForge does not infer eligibility from the AppID or display name; the actual API response and account-console permissions decide. Draft creation and publish submission are separate capabilities.


## WeChat account analytics

The read-only endpoint is:

    GET /api/accounts/{id}/wechat/analytics?report_type=account_summary&begin_date=2026-12-01&end_date=2026-12-07

Supported report_type values and upstream interfaces:

| report_type | WeChat endpoint | Date window |
|---|---|---|
| daily_read | POST /datacube/getarticleread | Exactly one day |
| daily_share | POST /datacube/getarticleshare | Exactly one day |
| account_summary | POST /datacube/getbizsummary | Up to 30 calendar days, inclusive |
| article_detail | POST /datacube/getarticletotaldetail | Exactly one publication date |

The current published-content analytics data starts on 2025-11-01. end_date cannot be later than yesterday in China Standard Time (UTC+08:00). The connector validates dates and per-endpoint ranges before calling WeChat. The returned list and is_delay value are preserved instead of being converted into synthetic totals. An empty list can indicate no metric change, delayed/not-yet-available data, or no records; it does not prove zero readership or missing permission. Error codes 48001 and 61007 are surfaced as HTTP 403 with a permission-specific explanation. Under the currently reviewed API documentation, these statistics require an eligible certified enterprise-subject account; a valid AppID/access_token alone does not grant analytics access. No reader-level personal data is fetched by this feature.


## Normalized creator analytics

- `POST /api/analytics/import` accepts `{"records":[...]}` with at most 500 observations per request.
- `GET /api/analytics?platform=wechat&start_date=2026-12-01&end_date=2026-12-31` filters the normalized archive.
- `GET /api/analytics/performance?platform=wechat&start_date=2026-12-01&end_date=2026-12-31` returns explainable summaries for the selected imported observations.

Each record requires a supported platform, ISO date, canonical metric (or supported Chinese alias), and a finite non-negative numeric value. Optional fields include account_label, post_id, post_title, unit, source and notes. Supported metrics: impressions, views, reads, readers, likes, comments, shares, sharers, saves, followers, profile_visits and clicks. Reader/sharer counts are people; read/share counts are events. The importer keeps these as separate metrics and defaults their units accordingly. Duplicate observations are skipped using a stable content hash.

This is an import path for creator-provided exports and manually prepared JSON. It is not a live synchronization claim. Imported observations preserve their source label and metric unit; different platform definitions must not be compared as if they were identical. Raw source exports should be retained by the operator for audit and correction.


The performance report groups observations only when platform, account, metric name and unit match exactly. It reports observation count, average, minimum, maximum and latest value/date; it deliberately does not sum snapshots across dates. Post-level grouping uses an explicit post_id when present, otherwise the exact supplied post_title. Account-level rows without either identifier are not attributed to posts. The report is descriptive, not causal: it cannot establish that a title or format caused a performance change, and cross-platform metric definitions may still differ.

## v0.5.0 — Editorial Studio additions

### Creator profile fields

`PUT /api/profile` now accepts and `GET /api/profile` returns:

| Field | Type | Notes |
|---|---|---|
| `track_key` | string | One of the 12 preset tracks (`ai_tools`, `tech_business`, `product_ops`, `coding`, `finance_career`, `education`, `health`, `lifestyle`, `parenting`, `film_sports`, `design_digital`, `auto`); empty allowed |
| `primary_platform` | string | One of `wechat`, `xiaohongshu`, `douyin`, `weibo`, `baijiahao`, `zhihu`, `toutiao`; empty allowed |
| `platforms` | string[] | Platforms the creator publishes on |
| `goals` | string[] | Creator goals such as `grow`, `authority`, `monetize`, `brand`, `community`, `lead`, `habit` |

Unknown values are rejected with HTTP 400. Existing databases are migrated automatically on startup by adding missing columns with empty defaults.

### Source templates

`GET /api/sources/templates` returns **51** unique public RSS/Atom templates across **9** categories (previously 22 across 4), mirrored in the hosted Edge `SOURCE_TEMPLATES` constant.

### AI settings (local-first)

All endpoints are local-service only; the hosted Edge Function exposes status but not local key storage.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/ai/status` | `configured`, `source` (`environment`/`local_settings`/`none`), `env_locked`, `presets` (8), `credential_storage` (`environment_only`/`local_file_0600`/`none`) plus provider status fields when configured (`model`, `provider_host`, `api_key_configured`, …) |
| GET | `/api/ai/settings` | Returns `{"settings": {configured, source, env_locked, base_url, model, timeout, allow_local_http, api_key_configured, credential_present, credential_storage, presets, updated_at?}}` — never returns the key |
| PUT | `/api/ai/settings` | Save `{base_url, model, api_key?, allow_local_http?, timeout?}`. Omitting `api_key` keeps the existing saved key; `clear_api_key: true` removes only the key. Returns `{"settings": ..., "notice": ...}`; 409 when environment variables lock the configuration. Presets are a UI shortcut and are not stored. |
| DELETE | `/api/ai/settings` | Delete `ai_settings.json` (clears local key and settings); returns `{"settings": ..., "notice": ...}`; 409 when env-locked |
| POST | `/api/ai/settings/test` | Test connection. Empty body tests the saved/environment config; otherwise accepts an unsaved `{base_url, model, api_key?, allow_local_http?}`. Returns `{ok, model, provider_host, latency_ms, reply}`; 400 for empty config or non-loopback HTTP; 401/403 hint mentions API Key. |

Request example:

```json
PUT /api/ai/settings
{
  "base_url": "https://api.deepseek.com/v1",
  "model": "deepseek-chat",
  "api_key": "sk-...",
  "allow_local_http": false
}
```

Storage: `ai_settings.json` lives next to the SQLite database (same data directory), written atomically with mode `0600`. Excluded from `/api/backup`.

### Local outline (no AI required)

```text
POST /api/topics/{id}/outline
{"instruction": "optional extra angle"}
```

Creates a saved draft directly from the topic's evidence and the creator profile. Returns HTTP 201:

```json
{
  "draft": {"id": 12, "title": "...", "body": "...", "model": "local-outline-v1"},
  "outline": {"model": "local-outline-v1", "source_count": 3, "evidence_count": 3},
  "notice": "已生成本地提纲草稿，可直接编辑..."
}
```

The draft includes source URLs, `[待补充]` / `[待核实]` placeholders and profile fields (audience, tone, platform). The topic status becomes `in_progress`. Zero AI requests.

### ContentKit quick create (v0.6.0)

```text
POST /api/quick-create
{
  "idea": "为什么孩子背单词总记不住？",
  "notes": "每天背20个，第二天只剩3个\n问题不在记忆力，而是没有复习节奏",
  "platform": "xiaohongshu",
  "goal": "tutorial",
  "tone": "温和但直接",
  "mode": "local",
  "topic_id": null
}
```

- `idea` is required unless `topic_id` refers to an existing topic; if `notes` is omitted with `topic_id`, the first evidence summaries are used as material.
- `platform` accepts the 7 platform ids; `goal` accepts `tutorial` / `opinion` / `story` / `checklist` (Chinese labels are also accepted); `mode` is `local` (default, aliases `offline` / `rule`) or `ai` (aliases `llm`).
- `mode: "local"` makes zero AI requests and stores the draft as `model: "local-content-kit-v1"` plus the target-platform variant as `model: "local-adapter-v1"`.
- `mode: "ai"` requires configured AI (HTTP 503 `AI provider is not configured` otherwise) and stores the model name as the draft/variant model.
- A new idea creates a manual topic in the internal disabled source `manual://ideas` (`kind=manual`); manual sources are excluded from `GET /api/sources`, OPML and feed sync. Its score breakdown carries `manual: true`, `source_evidence: 60`, `score: 60`.
- Response `201`: `{kit, draft, variant, topic, notice}` where `kit` contains `idea, platform, platform_label, goal, goal_label, tone, mode, material, titles (5), cover_title, hooks (3), outline [{heading, points}], draft_title, draft_markdown, summary, card_points, hashtags, closing, first_comment, publish_tips, used_ai`.

Visual assets and publishing pack:

- `GET /api/drafts/{id}/visuals?platform=xiaohongshu&theme=forest&limit=6` returns `{draft_id, visuals}`; `visuals` includes `theme`, `theme_name`, `themes` (4 options), `cover` (`width`, `height`, `svg`), `cards` (`index`, `total`, `heading`, `text`, `width`, `height`, `svg`), `svg_count` and a `notice`.
- Cover sizes: Xiaohongshu/Douyin `1080×1440`, WeChat `1080×460`, other platforms `1080×1080`. Card sizes: Xiaohongshu/Douyin `1080×1440`, others `1080×1080`.
- Themes: `forest` (default), `ocean`, `sunset`, `ink`; an unknown value safely falls back to `forest`.
- `GET /api/drafts/{id}/asset-pack?platform=&theme=` returns `application/zip` (`mediaforge-{platform}-{draft_id}-pack.zip`) containing `README.txt`, `01-文案-{platform}.md`, `01-文案-{platform}.txt`, `02-发布检查清单.md`, `03-视觉图卡/封面.svg`, `03-视觉图卡/图卡-NN.svg`, `03-视觉图卡/说明.txt` and `metadata.json`. If a saved variant for the platform exists, its Markdown is used; otherwise a local variant is generated.
- `POST /api/drafts/{id}/variants/bulk` with optional `{"mode": "local"}` returns `201 {variants, notice}` with 7 saved local variants; AI mode is rejected for bulk generation.

### Platform variant modes

```text
POST /api/drafts/{id}/variants
{"platform": "xiaohongshu", "mode": "local"}
```

- `mode: "ai"` (default): requires configured AI; otherwise HTTP 503 `AI provider is not configured`.
- `mode: "local"` (aliases `offline`, `rule`): deterministic rule-based platform adaptation, saved as a normal variant with `model: "local-adapter-v1"`, returns 201 `{variant, notice}`. Zero AI requests.
- Any other `mode` returns HTTP 400.

### Publishing checklist

```text
GET /api/publishing/checklist?platform=xiaohongshu&format=json
```

`format=json` returns:

```json
{
  "platform": "xiaohongshu",
  "platform_label": "小红书",
  "title": "发布前检查清单 · 小红书",
  "steps": ["...", "..."],
  "notice": "清单是发布前的核对提示，不代表平台审核结果。"
}
```

Omit `format` or use `format=markdown` for the original Markdown response.

### Renamed/new UI entry points

- `POST /api/topics/{id}/outline` powers 「先写本地提纲（免 AI）」.
- `POST /api/drafts/{id}/variants` with `mode: "local"` powers 「本地规则适配」.
- `GET /api/publishing/checklist?format=json` powers the 发布助手 panel.
- `POST /api/quick-create`, `GET /api/drafts/{id}/visuals`, `GET /api/drafts/{id}/asset-pack` and `POST /api/drafts/{id}/variants/bulk` power the v0.6.0 「快速创作」/「多平台排版」 workflow. Quick Create and the visual asset pack are implemented in the local Python service; the hosted Supabase Edge Function keeps the v0.5.x API surface and does not expose these local-only v0.6.0 routes yet.
- Health version reports `0.7.0` on both local service and hosted Edge Function (v0.6.0 introduced ContentKit; v0.7.0 is a content-quality patch).
