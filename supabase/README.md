# Supabase hosted backend

This directory tracks the Supabase backend used by the hosted MediaForge module.

- Supabase project ref: `kcbnsjcrhnekkltdxuhi`
- Edge Function: `mediaforge-api`
- Deployed function version audited on 2026-12-26: `1`
- JWT gateway verification: disabled intentionally; the function validates the main-site account credential through the existing `ai-auth` service before reading or writing account-scoped data.
- The service-role credential is supplied to the Edge Function by Supabase as `SUPABASE_SERVICE_ROLE_KEY`; it must never be copied into browser code, GitHub, or Cloudflare Worker variables. `SUPABASE_URL` defaults to this project URL. `MEDIAFORGE_AUTH_URL` is optional and defaults to `SUPABASE_URL/functions/v1/ai-auth/ai`.

## Hosted feature boundary

The hosted API currently supports the account-scoped creator profile, sources, content ingestion, topic candidates/evidence, research analysis, drafts, variants, revision history, calendar, and content diagnostics workflows.

The hosted function currently returns HTTP 501 for platform-account OAuth, connected-account management, and publishing routes. The local Python connector implementations are not automatically available in the hosted Edge Function. Do not advertise WeChat/Douyin OAuth or publishing as enabled in the hosted website until those routes are ported, deployed, and tested.

## Live database migration history

The following migrations are already present in the connected Supabase project:

- `20261225202058_mediaforge_multi_tenant_foundation`
- `20261225202119_mediaforge_fix_account_scoped_foreign_keys`
- `20261225202200_mediaforge_fix_draft_topic_delete`

The live database schema has been verified. The original SQL migration files still need to be reconstructed and checked into this repository before this repository can be treated as a complete, reproducible database bootstrap. Do not reapply these migrations to the existing production project.
