-- Preserve calendar rows when a linked topic/draft is deleted without
-- nulling the owning account_id; keep all cross-account composite FKs intact.
alter table public.mf_calendar_entries
 drop constraint if exists mf_calendar_entries_account_id_draft_id_fkey,
 drop constraint if exists mf_calendar_entries_account_id_topic_id_fkey;
alter table public.mf_calendar_entries
 add constraint mf_calendar_entries_account_id_draft_id_fkey
 foreign key(account_id,draft_id) references public.mf_drafts(account_id,id)
 on delete set null (draft_id),
 add constraint mf_calendar_entries_account_id_topic_id_fkey
 foreign key(account_id,topic_id) references public.mf_topic_candidates(account_id,id)
 on delete set null (topic_id);
alter table public.mf_drafts
 add constraint mf_drafts_account_research_analysis_fkey
 foreign key(account_id,research_analysis_id)
 references public.mf_research_analyses(account_id,id)
 on delete set null (research_analysis_id);
