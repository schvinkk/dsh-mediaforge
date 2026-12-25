-- Keep the draft row's owning account_id intact when its topic is removed.
alter table public.mf_drafts
 drop constraint if exists mf_drafts_account_id_topic_id_fkey;
alter table public.mf_drafts
 add constraint mf_drafts_account_id_topic_id_fkey
 foreign key(account_id,topic_id)
 references public.mf_topic_candidates(account_id,id)
 on delete set null (topic_id);
