-- MediaForge hosted multi-tenant foundation.
-- All access is server-mediated: Cloudflare Worker -> Edge Function -> ai-auth.
-- Browser roles receive no direct table privileges; account_id always binds to llm_users.id.
create table if not exists public.mf_sources (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 name text not null, url text not null, kind text not null default 'rss', enabled boolean not null default true,
 etag text, last_modified text, last_fetched_at timestamptz, last_error text,
 created_at timestamptz not null default now(), unique(account_id,id), unique(account_id,url)
);
create index if not exists mf_sources_account_enabled_idx on public.mf_sources(account_id,enabled,created_at desc);
create table if not exists public.mf_content_items (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 primary_source_id uuid, title text not null, url text not null, canonical_url text not null,
 summary text not null default '', author text not null default '', published_at timestamptz,
 fetched_at timestamptz not null default now(), content_hash text not null, created_at timestamptz not null default now(),
 unique(account_id,id), unique(account_id,canonical_url),
 foreign key(account_id,primary_source_id) references public.mf_sources(account_id,id) on delete cascade
);
create index if not exists mf_content_items_account_published_idx on public.mf_content_items(account_id,published_at desc nulls last,fetched_at desc);
create table if not exists public.mf_content_item_sources (
 account_id bigint not null references public.llm_users(id) on delete cascade, content_item_id uuid not null, source_id uuid not null,
 title text not null, url text not null, summary text not null default '', author text not null default '',
 published_at timestamptz, fetched_at timestamptz not null default now(), content_hash text not null,
 primary key(account_id,content_item_id,source_id),
 foreign key(account_id,content_item_id) references public.mf_content_items(account_id,id) on delete cascade,
 foreign key(account_id,source_id) references public.mf_sources(account_id,id) on delete cascade
);
create index if not exists mf_content_item_sources_source_idx on public.mf_content_item_sources(account_id,source_id,fetched_at desc);
create table if not exists public.mf_creator_profiles (
 account_id bigint primary key references public.llm_users(id) on delete cascade,
 niche text not null default '', audience text not null default '', tone text not null default '',
 keywords jsonb not null default '[]'::jsonb check(jsonb_typeof(keywords)='array'),
 excluded_keywords jsonb not null default '[]'::jsonb check(jsonb_typeof(excluded_keywords)='array'),
 updated_at timestamptz not null default now()
);
create table if not exists public.mf_creator_articles (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 title text not null, source_url text not null default '', platform text not null default '', content_text text not null,
 content_hash text not null, character_count integer not null check(character_count>=0),
 imported_at timestamptz not null default now(), unique(account_id,id), unique(account_id,content_hash)
);
create index if not exists mf_creator_articles_account_imported_idx on public.mf_creator_articles(account_id,imported_at desc);
create table if not exists public.mf_topic_candidates (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 content_item_id uuid not null, title text not null, suggested_angle text not null,
 score integer not null check(score between 0 and 100), score_breakdown jsonb not null default '{}'::jsonb,
 rationale text not null default '', status text not null default 'suggested', created_at timestamptz not null default now(),
 unique(account_id,id), unique(account_id,content_item_id),
 foreign key(account_id,content_item_id) references public.mf_content_items(account_id,id) on delete cascade
);
create index if not exists mf_topic_candidates_account_score_idx on public.mf_topic_candidates(account_id,score desc,created_at desc);
create table if not exists public.mf_topic_evidence (
 account_id bigint not null references public.llm_users(id) on delete cascade,
 topic_candidate_id uuid not null, content_item_id uuid not null,
 primary key(account_id,topic_candidate_id,content_item_id),
 foreign key(account_id,topic_candidate_id) references public.mf_topic_candidates(account_id,id) on delete cascade,
 foreign key(account_id,content_item_id) references public.mf_content_items(account_id,id) on delete cascade
);
create table if not exists public.mf_drafts (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 topic_id uuid, title text not null, body_markdown text not null, model text not null default '',
 status text not null default 'draft', research_analysis_id uuid, created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(), unique(account_id,id),
 foreign key(account_id,topic_id) references public.mf_topic_candidates(account_id,id) on delete set null
);
create index if not exists mf_drafts_account_created_idx on public.mf_drafts(account_id,created_at desc);
create table if not exists public.mf_draft_variants (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 draft_id uuid not null, platform text not null, body_markdown text not null, model text not null default '',
 created_at timestamptz not null default now(),
 foreign key(account_id,draft_id) references public.mf_drafts(account_id,id) on delete cascade
);
create index if not exists mf_draft_variants_account_draft_idx on public.mf_draft_variants(account_id,draft_id,created_at desc);
create table if not exists public.mf_draft_revisions (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 draft_id uuid not null, title text not null, body_markdown text not null, saved_at timestamptz not null default now(),
 foreign key(account_id,draft_id) references public.mf_drafts(account_id,id) on delete cascade
);
create index if not exists mf_draft_revisions_account_draft_idx on public.mf_draft_revisions(account_id,draft_id,saved_at desc);
create table if not exists public.mf_research_analyses (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 topic_id uuid not null, model text not null default '', source_observation_count integer not null default 0 check(source_observation_count>=0),
 claim_count integer not null default 0 check(claim_count>=0), result jsonb not null, created_at timestamptz not null default now(),
 unique(account_id,id),
 foreign key(account_id,topic_id) references public.mf_topic_candidates(account_id,id) on delete cascade
);
create index if not exists mf_research_analyses_account_topic_idx on public.mf_research_analyses(account_id,topic_id,created_at desc);
create table if not exists public.mf_creator_analytics (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 platform text not null, account_label text not null default '', published_date date not null,
 post_id text not null default '', post_title text not null default '', metric_name text not null,
 metric_value double precision not null check(metric_value>=0 and metric_value<'Infinity'::double precision),
 metric_unit text not null, source text not null, notes text not null default '', record_hash text not null,
 imported_at timestamptz not null default now(), unique(account_id,record_hash)
);
create index if not exists mf_creator_analytics_account_date_idx on public.mf_creator_analytics(account_id,platform,account_label,published_date desc,metric_name,metric_unit);
create table if not exists public.mf_calendar_entries (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 title text not null, scheduled_at timestamptz not null, timezone text not null default 'UTC', platform text not null default '',
 status text not null default 'planned' check(status in ('planned','ready','published','cancelled')),
 notes text not null default '', topic_id uuid, draft_id uuid, created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 foreign key(account_id,topic_id) references public.mf_topic_candidates(account_id,id) on delete set null,
 foreign key(account_id,draft_id) references public.mf_drafts(account_id,id) on delete set null
);
create index if not exists mf_calendar_entries_account_schedule_idx on public.mf_calendar_entries(account_id,scheduled_at,status);
create table if not exists public.mf_connected_accounts (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 provider text not null, platform_account_id text not null, display_name text not null default '',
 scopes jsonb not null default '[]'::jsonb, access_token_ciphertext text not null, refresh_token_ciphertext text,
 token_type text not null default 'Bearer', expires_at timestamptz, connected_at timestamptz not null default now(),
 last_checked_at timestamptz, revoked_at timestamptz, status text not null default 'connected'
 check(status in ('connected','expired','revoked','error')), unique(account_id,id), unique(account_id,provider,platform_account_id)
);
create index if not exists mf_connected_accounts_account_provider_idx on public.mf_connected_accounts(account_id,provider,status);
create table if not exists public.mf_oauth_transactions (
 state_hash text primary key, account_id bigint not null references public.llm_users(id) on delete cascade,
 provider text not null, redirect_uri text not null, code_verifier_ciphertext text not null,
 expires_at timestamptz not null, created_at timestamptz not null default now(), consumed_at timestamptz
);
create index if not exists mf_oauth_transactions_expiry_idx on public.mf_oauth_transactions(expires_at);
create table if not exists public.mf_uploaded_media (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 connected_account_id uuid not null, provider_image_id text not null, filename text not null,
 content_type text not null, sha256 text not null, uploaded_at timestamptz not null default now(),
 foreign key(account_id,connected_account_id) references public.mf_connected_accounts(account_id,id) on delete cascade,
 unique(account_id,connected_account_id,provider_image_id)
);
create table if not exists public.mf_publication_submissions (
 id uuid primary key default gen_random_uuid(), account_id bigint not null references public.llm_users(id) on delete cascade,
 connected_account_id uuid not null, provider text not null, idempotency_key text not null,
 content_hash text not null, status text not null check(status in ('submitting','submitted_for_review','unknown','failed')),
 provider_item_id text, provider_response jsonb not null default '{}'::jsonb, error_code text, error_message text,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 foreign key(account_id,connected_account_id) references public.mf_connected_accounts(account_id,id) on delete cascade,
 unique(account_id,provider,idempotency_key)
);
do $$
declare t text;
begin
 foreach t in array array[
 'mf_sources','mf_content_items','mf_content_item_sources','mf_creator_profiles','mf_creator_articles',
 'mf_topic_candidates','mf_topic_evidence','mf_drafts','mf_draft_variants','mf_draft_revisions',
 'mf_research_analyses','mf_creator_analytics','mf_calendar_entries','mf_connected_accounts',
 'mf_oauth_transactions','mf_uploaded_media','mf_publication_submissions'
 ] loop
  execute format('alter table public.%I enable row level security',t);
  execute format('revoke all on table public.%I from public, anon, authenticated',t);
  execute format('grant all on table public.%I to service_role',t);
 end loop;
end $$;
