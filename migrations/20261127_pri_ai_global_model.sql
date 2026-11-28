-- PRI AI: single global model setting controlled by the platform Super Admin.
-- Apply this migration in the Supabase SQL Editor before deploying the application change.

create table if not exists public.pri_ai_settings (
    id smallint primary key check (id = 1),
    model text not null check (
        model in ('gemini-3.8-flash', 'gemini-3.5-flash-lite')
    ),
    updated_by uuid references auth.users(id) on delete set null,
    updated_at timestamptz not null default now()
);

insert into public.pri_ai_settings (id, model)
values (1, 'gemini-3.8-flash')
on conflict (id) do nothing;

alter table public.pri_ai_settings enable row level security;

revoke all on table public.pri_ai_settings from anon;
revoke all on table public.pri_ai_settings from authenticated;
grant select, update on table public.pri_ai_settings to authenticated;

drop policy if exists "Authenticated users can read PRI AI settings"
    on public.pri_ai_settings;
drop policy if exists "Active PRI profiles can read PRI AI settings"
    on public.pri_ai_settings;
create policy "Active PRI profiles can read PRI AI settings"
    on public.pri_ai_settings
    for select
    to authenticated
    using (
        exists (
            select 1
            from public.profiles p
            where p.id = (select auth.uid())
              and p.is_active is true
        )
    );

drop policy if exists "Only Super Admin can update PRI AI settings"
    on public.pri_ai_settings;
create policy "Only Super Admin can update PRI AI settings"
    on public.pri_ai_settings
    for update
    to authenticated
    using (public.is_super_admin())
    with check (
        public.is_super_admin()
        and updated_by = auth.uid()
    );

create or replace function public.set_pri_ai_settings_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists trg_pri_ai_settings_updated_at on public.pri_ai_settings;
create trigger trg_pri_ai_settings_updated_at
before update on public.pri_ai_settings
for each row
execute function public.set_pri_ai_settings_updated_at();
