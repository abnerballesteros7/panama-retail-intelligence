BEGIN;

SELECT plan(10);

INSERT INTO auth.users(id,email)
VALUES
 ('96400000-0000-0000-0000-000000000001','matrix.owner@example.test'),
 ('96400000-0000-0000-0000-000000000002','matrix.invited@example.test'),
 ('96400000-0000-0000-0000-000000000003','matrix.superadmin@example.test');

INSERT INTO public.organizations(id,name,slug,is_active,subscription_plan)
VALUES (964001,'PRI Invitation Lifecycle','pri-invitation-lifecycle',true,'free');

INSERT INTO public."Supermarkets"(id,organization_id,name,slug,is_active)
VALUES (964001,964001,'PRI Invitation Branch','pri-invitation-branch',true);

UPDATE public.profiles SET full_name='PRI Lifecycle Owner',role='employee',is_active=true
WHERE id='96400000-0000-0000-0000-000000000001';
UPDATE public.profiles SET full_name='PRI Lifecycle Super Admin',role='super_admin',is_active=true
WHERE id='96400000-0000-0000-0000-000000000003';

INSERT INTO public.organization_members(organization_id,user_id,role,role_id,is_active)
SELECT 964001,'96400000-0000-0000-0000-000000000001','owner',r.id,true
FROM public.roles r WHERE r.organization_id=964001 AND r.slug='owner';

SET LOCAL ROLE service_role;

SELECT lives_ok(
 $$SELECT public.pri_register_org_invited_user_atomic(
  '96400000-0000-0000-0000-000000000001'::uuid,
  964001,
  '96400000-0000-0000-0000-000000000002'::uuid,
  'PRI Invited Employee',
  'matrix.invited@example.test',
  (SELECT id FROM public.roles WHERE organization_id=964001 AND slug='employee'),
  ARRAY[964001]::bigint[]
 )$$,
 'Owner can invite a new Auth user into the organization atomically'
);

SELECT is(
 (SELECT role FROM public.organization_members
  WHERE organization_id=964001 AND user_id='96400000-0000-0000-0000-000000000002'),
 'employee',
 'Invitation creates the selected organization role'
);

SELECT is(
 (SELECT role FROM public.profiles WHERE id='96400000-0000-0000-0000-000000000002'),
 'employee',
 'Invitation preserves employee as the global bootstrap identity'
);

SELECT ok(
 EXISTS(SELECT 1 FROM public.user_supermarket_access
  WHERE user_id='96400000-0000-0000-0000-000000000002'
    AND supermarket_id=964001 AND is_active=true),
 'Invitation grants only the selected branch'
);

SELECT ok(
 EXISTS(SELECT 1 FROM public.audit_logs
  WHERE action='INVITE' AND record_id='96400000-0000-0000-0000-000000000002'),
 'Invitation writes an audit event'
);

SELECT lives_ok(
 $$SELECT public.pri_set_org_member_active_atomic(
  '96400000-0000-0000-0000-000000000001'::uuid,
  964001,
  (SELECT id FROM public.organization_members
   WHERE organization_id=964001 AND user_id='96400000-0000-0000-0000-000000000002'),
  false
 )$$,
 'Owner can suspend a member in the organization'
);

SELECT is(
 (SELECT is_active FROM public.organization_members
  WHERE organization_id=964001 AND user_id='96400000-0000-0000-0000-000000000002'),
 false,
 'Suspension deactivates the organization membership'
);

SELECT lives_ok(
 $$SELECT public.pri_set_org_member_active_atomic(
  '96400000-0000-0000-0000-000000000001'::uuid,
  964001,
  (SELECT id FROM public.organization_members
   WHERE organization_id=964001 AND user_id='96400000-0000-0000-0000-000000000002'),
  true
 )$$,
 'Owner can reactivate a suspended member'
);

SELECT is(
 (SELECT is_active FROM public.organization_members
  WHERE organization_id=964001 AND user_id='96400000-0000-0000-0000-000000000002'),
 true,
 'Reactivation restores the organization membership'
);

SELECT throws_ok(
 $$SELECT public.pri_set_profile_active_atomic(
  '96400000-0000-0000-0000-000000000003'::uuid,
  '96400000-0000-0000-0000-000000000001'::uuid,
  false
 )$$,
 'P0001',
 'No puedes suspender al último Owner activo de una organización.',
 'Super Admin cannot suspend the last active Owner'
);

SELECT * FROM finish();
ROLLBACK;
