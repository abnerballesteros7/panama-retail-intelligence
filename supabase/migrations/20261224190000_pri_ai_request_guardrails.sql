create table if not exists public.pri_ai_request_audit (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  organization_id bigint not null references public.organizations(id) on delete cascade,
  branch_id bigint null references public."Supermarkets"(id) on delete set null,
  model text not null,
  status text not null check (status in ('started','succeeded','failed','rate_limited')),
  http_status integer null,
  message_count integer not null default 0 check (message_count between 0 and 12),
  latency_ms integer null check (latency_ms is null or latency_ms >= 0),
  created_at timestamptz not null default now(),
  finished_at timestamptz null
);

create index if not exists pri_ai_request_audit_user_org_created_idx
  on public.pri_ai_request_audit(user_id, organization_id, created_at desc);
create index if not exists pri_ai_request_audit_org_created_idx
  on public.pri_ai_request_audit(organization_id, created_at desc);

alter table public.pri_ai_request_audit enable row level security;
revoke all on public.pri_ai_request_audit from anon, authenticated;
grant select, insert, update, delete on public.pri_ai_request_audit to service_role;

create or replace function public.pri_ai_begin_request(
  p_organization_id bigint,
  p_branch_id bigint,
  p_model text,
  p_message_count integer
) returns table(allowed boolean, request_id uuid, reason text, retry_after_seconds integer)
language plpgsql
security definer
set search_path = public, auth
as $$
declare
  v_user_id uuid := auth.uid();
  v_is_super_admin boolean := false;
  v_is_owner boolean := false;
  v_branch_count integer := 0;
  v_minute_count integer := 0;
  v_day_count integer := 0;
  v_request_id uuid := gen_random_uuid();
begin
  if v_user_id is null then
    return query select false, null::uuid, 'unauthenticated', 0;
    return;
  end if;
  if p_organization_id is null or p_message_count < 1 or p_message_count > 12
     or p_model <> '@cf/qwen/qwen3.8-27b' then
    return query select false, null::uuid, 'invalid_request', 0;
    return;
  end if;

  select coalesce(bool_or(p.role = 'super_admin' and p.is_active), false)
    into v_is_super_admin
  from public.profiles p where p.id = v_user_id;

  if not exists (
    select 1 from public.organizations o
    where o.id = p_organization_id and o.is_active = true
  ) then
    return query select false, null::uuid, 'organization_unavailable', 0;
    return;
  end if;

  if not exists (
    select 1 from public.organization_modules om
    where om.organization_id = p_organization_id
      and om.module_key = 'pri_intelligence' and om.is_enabled = true
  ) then
    return query select false, null::uuid, 'module_disabled', 0;
    return;
  end if;

  if not v_is_super_admin then
    select coalesce(bool_or(r.slug = 'owner'), false)
      into v_is_owner
    from public.organization_members m
    join public.roles r on r.id = m.role_id
      and r.organization_id = m.organization_id
    where m.user_id = v_user_id
      and m.organization_id = p_organization_id
      and m.is_active = true;

    if not exists (
      select 1 from public.organization_members m
      where m.user_id = v_user_id
        and m.organization_id = p_organization_id
        and m.is_active = true
    ) then
      return query select false, null::uuid, 'membership_required', 0;
      return;
    end if;

    if v_is_owner then
      select count(*) into v_branch_count
      from public."Supermarkets" s
      where s.organization_id = p_organization_id and s.is_active = true
        and (p_branch_id is null or s.id = p_branch_id);
    else
      select count(*) into v_branch_count
      from public."Supermarkets" s
      join public.user_supermarket_access usa
        on usa.supermarket_id = s.id and usa.user_id = v_user_id and usa.is_active = true
      where s.organization_id = p_organization_id and s.is_active = true
        and (p_branch_id is null or s.id = p_branch_id);
    end if;
    if v_branch_count = 0 then
      return query select false, null::uuid, 'branch_access_required', 0;
      return;
    end if;
  elsif p_branch_id is not null and not exists (
    select 1 from public."Supermarkets" s
    where s.id = p_branch_id and s.organization_id = p_organization_id and s.is_active = true
  ) then
    return query select false, null::uuid, 'branch_unavailable', 0;
    return;
  end if;

  perform pg_advisory_xact_lock(hashtextextended(v_user_id::text || ':' || p_organization_id::text, 0));

  select count(*) into v_minute_count
  from public.pri_ai_request_audit a
  where a.user_id = v_user_id and a.organization_id = p_organization_id
    and a.created_at >= now() - interval '1 minute'
    and a.status in ('started','succeeded','failed');

  select count(*) into v_day_count
  from public.pri_ai_request_audit a
  where a.user_id = v_user_id and a.organization_id = p_organization_id
    and a.created_at >= date_trunc('day', now())
    and a.status in ('started','succeeded','failed');

  if v_minute_count >= 30 then
    insert into public.pri_ai_request_audit(user_id, organization_id, branch_id, model, status, message_count)
    values (v_user_id, p_organization_id, p_branch_id, p_model, 'rate_limited', p_message_count);
    return query select false, null::uuid, 'minute_limit', 60;
    return;
  end if;
  if v_day_count >= 300 then
    insert into public.pri_ai_request_audit(user_id, organization_id, branch_id, model, status, message_count)
    values (v_user_id, p_organization_id, p_branch_id, p_model, 'rate_limited', p_message_count);
    return query select false, null::uuid, 'daily_limit', 86400;
    return;
  end if;

  insert into public.pri_ai_request_audit(id, user_id, organization_id, branch_id, model, status, message_count)
  values (v_request_id, v_user_id, p_organization_id, p_branch_id, p_model, 'started', p_message_count);

  return query select true, v_request_id, 'allowed', 0;
end;
$$;

create or replace function public.pri_ai_finish_request(
  p_request_id uuid,
  p_status text,
  p_http_status integer,
  p_latency_ms integer
) returns boolean
language plpgsql
security definer
set search_path = public, auth
as $$
declare
  v_user_id uuid := auth.uid();
  v_updated integer := 0;
begin
  if v_user_id is null or p_status not in ('succeeded','failed')
     or p_http_status < 100 or p_http_status > 599
     or p_latency_ms < 0 then
    return false;
  end if;
  update public.pri_ai_request_audit
  set status = p_status, http_status = p_http_status,
      latency_ms = p_latency_ms, finished_at = now()
  where id = p_request_id and user_id = v_user_id and status = 'started';
  get diagnostics v_updated = row_count;
  return v_updated = 1;
end;
$$;

revoke all on function public.pri_ai_begin_request(bigint,bigint,text,integer) from public, anon;
revoke all on function public.pri_ai_finish_request(uuid,text,integer,integer) from public, anon;
grant execute on function public.pri_ai_begin_request(bigint,bigint,text,integer) to authenticated;
grant execute on function public.pri_ai_finish_request(uuid,text,integer,integer) to authenticated;
