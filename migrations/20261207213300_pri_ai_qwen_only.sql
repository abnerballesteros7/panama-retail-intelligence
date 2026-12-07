-- PRI AI provider migration: Qwen becomes the only supported model.
-- This file is a deployable migration; it has NOT been applied to production.
-- Keep the existing singleton row, RLS policies, grants and update trigger intact.

alter table public.pri_ai_settings
    drop constraint if exists pri_ai_settings_model_check;

alter table public.pri_ai_settings
    add constraint pri_ai_settings_model_check
    check (model in ('qwen3.7-plus'));

update public.pri_ai_settings
set model = 'qwen3.7-plus',
    updated_at = now()
where id = 1
  and model <> 'qwen3.7-plus';
