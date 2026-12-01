# Stage 7.7 — Repository schema compatibility audit for operational evidence

**Status:** source-code/schema snapshot review; not a live database inspection.
**Reviewed ref:** main at commit f33173e42b5c5f6c39cf7c0282bc0be30db84ef5.
**Scope:** integration constraints for tenant keys, permissions, audit, and RLS.
**Safety:** no Supabase Principal access, SQL execution, migration, staging creation, production data, or deployment.

## 1. Sources reviewed

- tests/database/schema.sql (repository PostgreSQL 17 test-schema snapshot).
- migrations/20261130031007_move_pri_rls_helpers_to_private_schema.sql.
- migrations/20261130040333_owner_org_branch_permissions.sql.
- migrations/20261130070000_inventory_movement_ledger.sql.
- migrations/20261201040000_harden_public_table_default_privileges.sql.
- tests/database/002_multi_tenant_isolation.sql.
- tests/database/003_role_permissions.sql.
- tests/database/004_table_level_security.sql.

This review covers version-controlled artifacts only. It does not prove that Supabase Principal currently matches the repository snapshot.

## 2. Tenant model

The current model uses organizations.id, public."Supermarkets".id plus organization_id, products.id plus products.supermarket_id, organization_members, roles/role_permissions, and user_supermarket_access.

Every evidence batch should bind to both organization_id and supermarket_id, with a database constraint proving that the branch belongs to the organization. Assortment rows must bind products to that same branch. A client-side branch selector or SKU string is not an authorization boundary.

Follow the existing branch/product integrity patterns and use composite foreign keys after confirming the exact unique constraints and key types in the migration chain.

## 3. Authorization helpers

The repository places helpers in the non-exposed private schema:
- private.can_access_supermarket(bigint)
- private.can_manage_org(bigint)
- private.has_permission(bigint, text)
- private.has_org_permission(bigint, text)
- private.is_super_admin()
- private.is_active_org_member(bigint)

The reviewed migration defines these as SECURITY DEFINER with an empty search_path. private.has_permission checks authenticated profile, active membership, active organization/branch, role permission, and branch access. Owners have organization-wide branch scope; other roles rely on user_supermarket_access.

A future branch-level evidence policy can use private.has_permission(supermarket_id, permission_key), but the permission key and grants must be deliberately seeded. UI checks are supplementary; RLS and server-side operations remain authoritative.

## 4. Permission seeding implications

The default-role trigger in tests/database/schema.sql grants Owner all permissions that exist when an organization is created. Manager, Analyst, and Employee receive explicit permission lists.

Important migration consequence: adding a permission later does not automatically grant it to existing Owner roles. A permission migration must explicitly backfill intended role_permissions rows for existing organizations and test both existing and newly created organizations.

Recommended permission concepts:
- operational_evidence.read — view submissions and review outcomes;
- operational_evidence.submit — submit evidence versions;
- operational_evidence.review — approve/reject/revoke versions.

These keys and role assignments are recommendations, not implemented permissions. Do not grant review to Manager or permit self-approval until the role matrix and separation-of-duties policy are decided. Existing role_permissions policies allow Owners to edit custom roles only (roles.is_system = false); default system-role grants require a migration/backfill.

## 5. Audit architecture

The test schema defines public.audit_logs with supermarket_id, user_id, action, table_name, record_id, old_values, new_values, and created_at.

public.log_pri_audit() derives the actor from auth.uid(), extracts supermarket_id from the row JSON, and records insert/update/delete snapshots. The reviewed schema snapshot has an audit_logs SELECT policy for Super Admin only.

Implications:
1. Evidence batch rows should include supermarket_id for branch association by the generic audit trigger.
2. Generic audit_logs is a low-level mutation trail; it does not model review decision, approval reason, source attestation, content digest, validator version, or supersession as first-class fields.
3. Do not expose global audit_logs to Owners merely to show evidence review history.
4. Use a dedicated tenant-scoped evidence review-event model, or prove a narrowly scoped extension preserving current global audit access.
5. Derive submitter/reviewer identity from auth.uid() in server-side logic. Never trust user_id from UI or CSV.

The private.audit_user_access_request() trigger is specific to user_access_requests and is not automatically suitable for operational evidence.

## 6. RLS and grants

The repository snapshot enables RLS on application tables and uses explicit policies. The 2026-12-01 default-privileges migration revokes broad future table grants from PUBLIC, anon, and authenticated for postgres and supabase_admin. New tables need deliberate grants.

For each new table define RLS, grants, tenant-scoped SELECT, validated INSERT, immutable/version-safe UPDATE/DELETE behavior, reviewer-only state transitions, cross-tenant protections, and supporting indexes.

Avoid policies that recurse through organization_members. Reuse established private SECURITY DEFINER helpers only where their semantics fit, and add pgTAP tests proving the new policies do not recurse.

## 7. Recommended decisions

1. Keep evidence branch-scoped; each batch has one organization and one branch.
2. Keep global audit_logs Super Admin-only; add tenant-scoped evidence review events.
3. Separate read, submit, and review permissions.
4. Use server-side database operations so actor, tenant, digest, and timestamps cannot be spoofed.
5. Make submitted payloads immutable; corrections create new versions.
6. Backfill new default permissions for existing organizations as well as new organizations.
7. Restrict the forecast adapter to approved, non-revoked versions.
8. Validate all RLS and grants in isolated PostgreSQL 17 + pgTAP before deployment.

## 8. Open decisions before migration

- Which roles receive read, submit, and review by default?
- Is self-approval prohibited, or is there a separately audited single-owner exception?
- Must original CSVs be retained, or are normalized rows plus SHA-256 digest sufficient initially?
- What retention period applies to files, normalized evidence, and review events?
- Who may revoke approved evidence?
- Does review require two people for both evidence types, or only higher-impact sources?

No schema or permission changes should be implemented until these decisions and the exact migration/RLS matrix are reviewed.
