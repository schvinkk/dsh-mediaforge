-- Complete the hosted MediaForge connector persistence layer.
-- Token encryption key is generated inside Postgres and held by Supabase Vault.
CREATE TABLE IF NOT EXISTS public.mf_provider_credentials (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  account_id bigint NOT NULL,
  connected_account_id uuid NOT NULL,
  credential_name text NOT NULL CHECK (credential_name ~ '^[a-z0-9_]{1,64}$'),
  encrypted_value text NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT mf_provider_credentials_account_connector_credential_key
    UNIQUE (account_id, connected_account_id, credential_name),
  CONSTRAINT mf_provider_credentials_account_connector_fkey
    FOREIGN KEY (account_id, connected_account_id)
    REFERENCES public.mf_connected_accounts(account_id, id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS public.mf_wechat_drafts (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  account_id bigint NOT NULL,
  connected_account_id uuid NOT NULL,
  media_id text NOT NULL,
  title text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT mf_wechat_drafts_account_connector_media_key
    UNIQUE (account_id, connected_account_id, media_id),
  CONSTRAINT mf_wechat_drafts_account_connector_fkey
    FOREIGN KEY (account_id, connected_account_id)
    REFERENCES public.mf_connected_accounts(account_id, id) ON DELETE CASCADE
);

ALTER TABLE public.mf_publication_submissions
  ADD COLUMN IF NOT EXISTS provider_video_id text;

CREATE INDEX IF NOT EXISTS idx_mf_oauth_transactions_provider_expiry
  ON public.mf_oauth_transactions(provider, expires_at);
CREATE INDEX IF NOT EXISTS idx_mf_provider_credentials_account_connector
  ON public.mf_provider_credentials(account_id, connected_account_id);
CREATE INDEX IF NOT EXISTS idx_mf_wechat_drafts_account_connector_created
  ON public.mf_wechat_drafts(account_id, connected_account_id, created_at DESC);

ALTER TABLE public.mf_provider_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.mf_wechat_drafts ENABLE ROW LEVEL SECURITY;
REVOKE ALL PRIVILEGES ON TABLE public.mf_provider_credentials, public.mf_wechat_drafts
  FROM PUBLIC, anon, authenticated;
GRANT ALL PRIVILEGES ON TABLE public.mf_provider_credentials, public.mf_wechat_drafts
  TO service_role;

-- Create a dedicated 256-bit key once; it never enters GitHub or Edge Function source.
DO $vault$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM vault.decrypted_secrets
    WHERE name = 'mediaforge_token_encryption_key'
  ) THEN
    PERFORM vault.create_secret(
      encode(gen_random_bytes(32), 'base64'),
      'mediaforge_token_encryption_key',
      'AES-256-GCM key for DSH MediaForge connected-account credentials and tokens'
    );
  END IF;
END
$vault$;

CREATE OR REPLACE FUNCTION public.get_mediaforge_token_encryption_key()
RETURNS text
LANGUAGE sql
SECURITY DEFINER
SET search_path = pg_catalog, vault, public, pg_temp
AS $function$
  SELECT decrypted_secret
  FROM vault.decrypted_secrets
  WHERE name = 'mediaforge_token_encryption_key'
  LIMIT 1;
$function$;

REVOKE ALL ON FUNCTION public.get_mediaforge_token_encryption_key() FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.get_mediaforge_token_encryption_key() TO service_role;
