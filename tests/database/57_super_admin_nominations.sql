BEGIN;
SELECT plan(17);

SELECT has_table(
  'public', 'super_admin_nominations',
  'Existe la tabla de propuestas de Super Admin'
);
SELECT has_column(
  'public', 'super_admin_nominations', 'requested_by',
  'Cada propuesta identifica al Owner solicitante'
);
SELECT has_column(
  'public', 'super_admin_nominations', 'reviewed_by',
  'Cada decisión identifica al Super Admin revisor'
);
SELECT ok(
  (SELECT c.relrowsecurity FROM pg_class c
   WHERE c.oid='public.super_admin_nominations'::regclass),
  'RLS está habilitado en propuestas'
);
SELECT has_index(
  'public', 'super_admin_nominations',
  'super_admin_nominations_active_email_uidx',
  'Existe unicidad de correo para propuestas activas'
);
SELECT has_trigger(
  'public', 'super_admin_nominations',
  'trg_validate_super_admin_nomination',
  'El trigger valida Owner y organización al insertar'
);
SELECT has_trigger(
  'public', 'super_admin_nominations',
  'trg_audit_super_admin_nomination',
  'El trigger registra eventos de nombramiento'
);
SELECT has_function(
  'public', 'claim_super_admin_nomination',
  ARRAY['bigint'],
  'Existe el claim atómico para el flujo privilegiado'
);
SELECT ok(
  NOT has_function_privilege(
    'anon', 'public.claim_super_admin_nomination(bigint)', 'EXECUTE'
  )
  AND NOT has_function_privilege(
    'authenticated', 'public.claim_super_admin_nomination(bigint)', 'EXECUTE'
  )
  AND has_function_privilege(
    'service_role', 'public.claim_super_admin_nomination(bigint)', 'EXECUTE'
  ),
  'Solo service_role puede reclamar una propuesta'
);
SELECT ok(
  NOT has_function_privilege(
    'anon', 'public.reopen_super_admin_nomination_if_no_auth_user(bigint)', 'EXECUTE'
  )
  AND NOT has_function_privilege(
    'authenticated', 'public.reopen_super_admin_nomination_if_no_auth_user(bigint)', 'EXECUTE'
  )
  AND has_function_privilege(
    'service_role', 'public.reopen_super_admin_nomination_if_no_auth_user(bigint)', 'EXECUTE'
  ),
  'Solo service_role puede recuperar una propuesta tras verificar Auth'
);
SELECT ok(
  NOT has_function_privilege(
    'anon',
    'public.finalize_super_admin_nomination(bigint,uuid,uuid,boolean,text)',
    'EXECUTE'
  )
  AND NOT has_function_privilege(
    'authenticated',
    'public.finalize_super_admin_nomination(bigint,uuid,uuid,boolean,text)',
    'EXECUTE'
  )
  AND has_function_privilege(
    'service_role',
    'public.finalize_super_admin_nomination(bigint,uuid,uuid,boolean,text)',
    'EXECUTE'
  ),
  'Solo service_role puede finalizar un nombramiento global'
);
SELECT ok(
  has_table_privilege('authenticated', 'public.super_admin_nominations', 'SELECT')
  AND has_table_privilege('authenticated', 'public.super_admin_nominations', 'INSERT')
  AND NOT has_table_privilege('authenticated', 'public.super_admin_nominations', 'UPDATE')
  AND NOT has_table_privilege('authenticated', 'public.super_admin_nominations', 'DELETE'),
  'Authenticated solo tiene SELECT e INSERT directos'
);

-- Runtime tenant and role checks for Owner nomination.
INSERT INTO auth.users(id, email) VALUES
 ('97000000-0000-0000-0000-000000000001','nom-owner-a@example.test'),
 ('97000000-0000-0000-0000-000000000002','nom-employee-a@example.test'),
 ('97000000-0000-0000-0000-000000000003','nom-owner-b@example.test');
INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan) VALUES
 (970001,'Nomination Tenant A','nomination-tenant-a',true,'free'),
 (970002,'Nomination Tenant B','nomination-tenant-b',true,'free');
INSERT INTO public.profiles(id,full_name,role,is_active) VALUES
 ('97000000-0000-0000-0000-000000000001','Nomination Owner A','owner',true),
 ('97000000-0000-0000-0000-000000000002','Nomination Employee A','employee',true),
 ('97000000-0000-0000-0000-000000000003','Nomination Owner B','owner',true);
INSERT INTO public.organization_members(organization_id,user_id,role,role_id,is_active)
SELECT v.organization_id,v.user_id,v.slug,r.id,true
FROM (VALUES
 (970001::bigint,'97000000-0000-0000-0000-000000000001'::uuid,'owner'::text),
 (970001::bigint,'97000000-0000-0000-0000-000000000002'::uuid,'employee'::text),
 (970002::bigint,'97000000-0000-0000-0000-000000000003'::uuid,'owner'::text)
) v(organization_id,user_id,slug)
JOIN public.roles r ON r.organization_id=v.organization_id AND r.slug=v.slug;

SET LOCAL ROLE authenticated;
SELECT set_config('request.jwt.claim.sub','97000000-0000-0000-0000-000000000001',true);
SELECT lives_ok(
  $$INSERT INTO public.super_admin_nominations(organization_id,requested_by,full_name,email)
    VALUES (970001,'97000000-0000-0000-0000-000000000002',
            'Candidate A','candidate-a@example.test')$$,
  'Owner activo puede proponer un candidato para su propia organización'
);
SELECT is(
  (SELECT count(*) FROM public.super_admin_nominations
   WHERE email='candidate-a@example.test' AND requested_by=auth.uid()
     AND status='pending'),
  1::bigint,
  'La propuesta queda asociada al Owner y permanece pendiente'
);
SELECT is(
  (SELECT requested_by::text FROM public.super_admin_nominations
   WHERE email='candidate-a@example.test'),
  '97000000-0000-0000-0000-000000000001',
  'El trigger asigna requested_by desde auth.uid()'
);

SELECT set_config('request.jwt.claim.sub','97000000-0000-0000-0000-000000000002',true);
SELECT throws_ok(
  $$INSERT INTO public.super_admin_nominations(organization_id,full_name,email)
    VALUES (970001,'Employee Candidate','employee-candidate@example.test')$$,
  '42501', NULL,
  'Un empleado no puede proponer un Super Admin'
);
SELECT set_config('request.jwt.claim.sub','97000000-0000-0000-0000-000000000003',true);
SELECT throws_ok(
  $$INSERT INTO public.super_admin_nominations(organization_id,full_name,email)
    VALUES (970001,'Cross Tenant Candidate','cross-tenant@example.test')$$,
  '42501', NULL,
  'Un Owner no puede proponer candidatos para otra organización'
);

RESET ROLE;

SELECT * FROM finish();
ROLLBACK;
