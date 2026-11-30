# PRI Identity Service — Architecture and Migration Plan

**Status:** Architecture baseline / not yet deployed  
**Date:** 2026-11-30  
**Repository:** `abnerballesteros7/panama-retail-intelligence`

## 1. Objective

Build a first-party identity service owned and operated by Panama Retail Intelligence. PRI Identity Service will own account credentials, authentication, sessions, invitations, password recovery, MFA, token issuance, and identity security events.

The service must not depend on Supabase Auth, AWS Cognito, Microsoft Entra, Auth0, or another hosted identity provider to authenticate PRI users. It must remain portable between hosting providers.

This does not mean zero infrastructure dependencies: it still needs compute, a database, secure key storage, DNS/TLS, and an email delivery route. Those are infrastructure dependencies, not delegated identity providers.

## 2. Current-state findings (verified 2026-11-30)

### Application
- `src/auth.py` calls `supabase.auth.sign_in_with_password()` and `supabase.auth.sign_out()`.
- `src/login_view.py` uses Supabase Auth for invite/recovery token exchange, OTP verification, password updates, and password-reset email.
- `src/super_admin.py` uses the Supabase Admin API to list users and send invitations.
- `src/supabase_client.py` creates both a public-key client and a service-role client.
- `src/pri_ai_core/security.py` obtains the principal using `supabase.auth.get_user()`.
- `dashboard.py` currently trusts Streamlit session-state profile data to route the dashboard; this must be backed by a verified PRI session on every protected request.

### Database
- `public.profiles`: 3 rows.
- `auth.users`: 5 rows.
- 2 Auth records currently have no matching profile; do not delete them until they are classified.
- No foreign key from `public.profiles.id` to `auth.users.id` was found in the inspected public foreign-key relationships.
- `public.organization_members.user_id` references `public.profiles.id`, so preserving existing profile UUIDs preserves membership relationships.
- 59 public RLS policies were found; 8 policy expressions directly reference `auth.uid()`.
- The seven PRI helper functions in `private` rely on `auth.uid()`; the audit trigger function `public.log_pri_audit()` also records `auth.uid()`.

### Current identity boundary
The current app is coupled to Supabase Auth in multiple modules. Replacing only the login form would not replace identity, session lifecycle, invitation/recovery flows, or database identity claims.

## 3. Architecture decision

### Phase A — first-party OIDC issuer, existing PRI database retained
Implement a standalone PRI Identity Service that acts as the OIDC issuer. It will:
- Own credential records and password verification.
- Issue asymmetric-signed JWT access tokens.
- Publish OIDC discovery metadata at `/.well-known/openid-configuration`.
- Publish public signing keys at a JWKS endpoint.
- Use stable UUID subjects matching existing `profiles.id` values.
- Include the required database role claim `role: authenticated` in access tokens sent to Supabase APIs.
- Keep platform role and organization permissions in PRI's database; do not trust user-editable metadata or client-provided role claims for authorization.
- Provide short-lived access tokens and rotating, revocable refresh tokens.
- Store only hashes of refresh tokens and one-time invitation/recovery tokens.
- Maintain server-side sessions and security/audit events.

Configure the existing Supabase project to trust the custom OIDC issuer as a third-party auth provider. This allows the existing database API and RLS to validate PRI-issued JWTs during the transition. Existing UUID subjects allow the current `auth.uid()` checks to continue working, subject to an integration test proving the custom provider token is accepted and resolves to the expected UUID.

**Important platform limitation:** Supabase currently does not allow Supabase Auth to be disabled. PRI will stop using Supabase Auth for its users, but the Supabase project may retain the Auth service as an unused platform component while the database remains on Supabase. Third-party JWT integration requires asymmetric signing, an HTTPS OIDC discovery endpoint, a `kid` header, and a `role` claim. Check any applicable third-party-auth MAU quota/charges before enabling it.

### Phase B — database and API independence
When PRI migrates away from Supabase Database/API, move data access behind PRI's own backend/API and PostgreSQL infrastructure. At that point, remove Supabase-specific JWT validation and RLS helper dependencies in a separately tested migration. Do not combine this future infrastructure migration with the first identity rollout.

## 4. Identity service components

Suggested initial implementation:
- Python service using FastAPI.
- PostgreSQL identity schema/database with migrations.
- Argon2id password hashing through a maintained, audited library.
- OIDC-compliant asymmetric JWT signing (ES256 or RS256) using a maintained JOSE library.
- Private signing keys held in a cloud-neutral secret/KMS abstraction; private keys must never be committed to Git.
- JWKS key rotation with `kid`, overlap period, and revocation procedure.
- Email delivery through an adapter (SMTP/provider can be replaced without changing identity logic).
- Rate limiting and abuse protection at the service boundary.
- Structured security logs with secrets, tokens, and passwords redacted.

Do not implement cryptographic primitives, password hashing, JWT signing, or OIDC protocol details from scratch.

## 5. Required capabilities

1. Sign in with email and password.
2. Secure logout and server-side session revocation.
3. Short-lived access tokens and refresh-token rotation with reuse detection.
4. Super Admin-controlled account creation and invitations by email.
5. One-time invitation acceptance and password setup.
6. Password recovery with one-time, expiring, hashed tokens.
7. Account activation/deactivation and global session revocation.
8. MFA foundation (TOTP first; passkeys/WebAuthn as a later capability).
9. Login throttling, credential-stuffing defenses, and bot protection.
10. Audit events for login success/failure, logout, refresh, MFA, invitations, password changes, recovery, account status changes, and administrative actions.
11. OIDC discovery and JWKS endpoints.
12. Health/readiness endpoints that reveal no secrets or sensitive account information.

## 6. Authorization rules that must remain unchanged

- Only the PRI Super Admin may create, invite, modify, deactivate, or delete platform user accounts.
- Organization Owners do not create or invite platform accounts.
- Organization roles (Owner, Manager, Analyst, Employee) remain in PRI's authorization database and are not assigned by trusting client input.
- Preserve existing `profiles.id` UUIDs and all `organization_members.user_id` relationships.
- Continue enforcing tenant isolation in PostgreSQL RLS and server-side authorization.
- Every protected request must validate a cryptographically verified session/token and active PRI profile. Streamlit session-state values alone are not proof of identity.

## 7. Migration plan — no destructive cutover

### Stage 0 — inventory and design (current)
- [x] Inspect application login/logout implementation.
- [x] Inspect invitation and password recovery implementation.
- [x] Inspect user-management implementation.
- [x] Count profiles and Auth records without exposing account details.
- [x] Inspect RLS policies and helper functions using `auth.uid()`.
- [x] Record the architecture decision and migration constraints.
- [ ] Classify the two Auth records without profiles.
- [ ] Inspect current account lifecycle, email templates, redirect URLs, and session expiry settings.
- [ ] Confirm Supabase third-party-auth availability, quotas, and project settings.

### Stage 1 — isolated identity-service foundation
- Create the service skeleton, configuration model, database migrations, health checks, and test harness.
- Implement credential storage, Argon2id verification, session persistence, token rotation, key/JWKS handling, and OIDC discovery.
- Use test identities only. Do not change production login.
- Add unit, integration, abuse, and key-rotation tests.

### Stage 2 — Supabase OIDC compatibility proof
- Deploy the issuer to a test HTTPS hostname.
- Register it as a custom OIDC provider in a controlled test environment.
- Verify the JWT signature, `kid`, issuer, audience, expiry, UUID subject, and `role=authenticated`.
- Verify a test user's JWT reaches the database and RLS resolves exactly that user's UUID.
- Run cross-tenant tests and test audit-log attribution.
- Do not proceed if any RLS check fails or the provider integration is not available on the current plan.

### Stage 3 — dual-running application integration
- Add PRI Identity Service client/session handling without deleting the current Supabase Auth path.
- Add a controlled Super Admin-only test path and feature flag.
- Keep all existing users and the current login path operational.
- Test invitation, recovery, logout, revocation, deactivation, multiple sessions, and Streamlit reruns/browser refreshes.

### Stage 4 — account migration
- Preserve the existing profile UUIDs and memberships.
- Determine whether existing password hashes can be transferred securely and verified by the new service. Never assume hash-format compatibility.
- If safe hash migration cannot be proven, require a secure password reset/invitation flow for each real user.
- Classify orphan Auth records before deciding whether to migrate or retire them.
- Migrate only after verified backups, reconciliation reports, and a rollback plan.

### Stage 5 — controlled cutover
- Enable PRI Identity Service for the Super Admin first, then a small test cohort, then all users.
- Monitor sign-in, token refresh, RLS denials, session revocations, and audit events.
- Keep rollback available until the new path is stable.
- Stop calling Supabase Auth only after acceptance tests pass.

### Stage 6 — decouple from Supabase infrastructure
- Separately migrate the database/API when the platform is ready.
- Replace Supabase-specific auth claims and helpers with the new backend's verified principal context.
- Re-run the full RLS/tenant isolation and authorization suite before production cutover.

## 8. Acceptance criteria

- A user can authenticate without any Supabase Auth endpoint being called.
- PRI controls credentials, sessions, invitations, recovery, MFA, and token issuance.
- A disabled account cannot obtain a new session; existing sessions can be revoked.
- Refresh-token reuse is detected and the affected session family is revoked.
- Tokens are asymmetric-signed and independently verifiable through the published JWKS.
- Existing profile UUIDs, memberships, roles, and permissions remain intact.
- Cross-organization access tests remain denied.
- Only Super Admin can administer platform accounts.
- Login, invitation, recovery, and administrative events are auditable.
- A documented rollback exists before any production cutover.

## 9. Explicit non-goals for the first rollout

- Do not rewrite the entire PRI database.
- Do not change organization roles or permissions.
- Do not alter production RLS policies until the OIDC proof-of-concept is successful.
- Do not delete Supabase Auth users or disable existing login during development.
- Do not commit credentials, signing keys, refresh tokens, or password hashes.
- Do not build cryptographic algorithms from scratch.

## 10. Current status

Architecture and initial dependency inventory are documented. No production database schema, user account, password, session, RLS policy, or login behavior was changed as part of this planning step.
