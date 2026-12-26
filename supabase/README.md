# Supabase hosted backend

This directory tracks the Supabase backend used by the hosted MediaForge module.

- Supabase project ref: `kcbnsjcrhnekkltdxuhi`
- Edge Function: `mediaforge-api`
- Deployed function version: `8` (2026-12-26)
- JWT gateway verification: disabled intentionally; the function validates the main-site account credential through the existing `ai-auth` service before reading or writing account-scoped data. The Douyin OAuth callback is the only unauthenticated account-connector route; it is protected by a short-lived, one-time state transaction.
- The service-role credential is supplied to the Edge Function by Supabase as `SUPABASE_SERVICE_ROLE_KEY`; it must never be copied into browser code, GitHub, or Cloudflare Worker variables. `SUPABASE_URL` defaults to this project URL. `MEDIAFORGE_AUTH_URL` is optional and defaults to `SUPABASE_URL/functions/v1/ai-auth/ai`.

## Hosted capabilities

The hosted API supports account-scoped creator profiles, sources, content ingestion, topic candidates/evidence, research analysis, drafts, variants, revision history, calendar, diagnostics, connected-account management, and publication history.

### WeChat Official Account

- Direct official API connection using AppID/AppSecret. This is **not OAuth**; the user enters the official-account credentials, never their WeChat login password.
- AppSecret and access tokens are encrypted at rest using AES-256-GCM. The 256-bit encryption key is generated in Postgres and stored in Supabase Vault; the Edge Function retrieves it through `public.get_mediaforge_token_encryption_key()`, which is executable only by `service_role`.
- Supports stable access-token acquisition/refresh, JPEG cover upload, JPEG/PNG inline image upload, sanitized draft creation, explicit-confirmation publish submission, publish-status lookup, and official Data Cube analytics endpoints.
- Actual API access depends on the account's authentication status, WeChat interface permissions, and any required server IP allow-list. A successful token exchange does not guarantee publishing or analytics eligibility.

### Douyin

- Official OAuth authorization and callback, basic profile lookup, access/refresh token storage, image upload, and image-text submission.
- Required Supabase Edge Function secrets:
  - `MEDIAFORGE_DOUYIN_CLIENT_KEY`
  - `MEDIAFORGE_DOUYIN_CLIENT_SECRET`
  - `MEDIAFORGE_DOUYIN_REDIRECT_URI=https://xiaokai-useful-box.us.ci/mediaforge/oauth/douyin/callback`
  - `MEDIAFORGE_DOUYIN_SCOPES=user_info,video.create` (the `video.create` scope requires the application permission and the user's consent).
- The Worker proxies `/mediaforge/oauth/douyin/callback` to the Edge Function. Register that exact HTTPS redirect URI in the Douyin Open Platform application.
- Image-text submission requires explicit confirmation and an idempotency key. The official endpoint enters platform review; during review the post is only visible to the creator. The current image-text API does not expose a controllable visibility parameter. Video publishing and Douyin analytics are not implemented.

The browser never receives platform access tokens or AppSecrets. OAuth state is short-lived, single-use, and stored as a hash. The public health route verifies a real AES-256-GCM encrypt/decrypt round-trip against the Vault key and reports only non-sensitive configuration booleans; account and publication data routes still require the main-site account credential. The Base64URL encoder was corrected in deployed version 11; a live smoke check returned HTTP 200 for health and HTTP 401 for unauthenticated account listing. Connected-account IDs are UUIDs and must be treated as opaque strings by clients.

## Supabase database migrations

The connector persistence migration is `20261226130000_complete_connector_vault_and_tables.sql`. It creates the Vault-backed token-encryption function, service-role-only credential and WeChat draft tables, and the missing publication identifier column.

The following earlier MediaForge migrations are already present in the connected Supabase project:

- `20261225202058_mediaforge_multi_tenant_foundation`
- `20261225202119_mediaforge_fix_account_scoped_foreign_keys`
- `20261225202200_mediaforge_fix_draft_topic_delete`

The original SQL for those three historical migrations still needs to be reconstructed and checked into this repository before it can be treated as a complete, reproducible database bootstrap. Do not reapply those historical migrations to the existing project.

## Verification boundary

The Edge Function source is tracked at `supabase/functions/mediaforge-api/index.ts`. Supabase accepted and deployed version 6. The database Vault function and connector table permissions were verified. The public health probe also performs an AES-256-GCM encrypt/decrypt round-trip without writing a token or exposing the key. No social accounts are currently connected, so real WeChat/Douyin OAuth, upload, analytics, and publication calls still require the user's platform app configuration and an authorized test account before they can be end-to-end verified.

Other platforms (Xiaohongshu, Weibo, Zhihu, Toutiao, Baijiahao) remain research/export workflows; do not advertise automated account connection or publishing for them.
