# React user management Edge Function

## Function

`manage-organization-users` is the server-side boundary used by the React **Usuarios y accesos** screen.

The React client invokes this function with the authenticated user's JWT. The function verifies the session, reads the caller's active PRI profile, and uses the server-only Supabase service key for the protected Auth and membership operations. The service key must never be added to Vite variables, browser code, or client-side secrets.

## Supported actions

- `list`: list the selected organization's memberships, profiles, roles, branches, and Auth email addresses.
- `invite`: invite a new Auth user and create the matching profile, organization membership, and selected branch assignments.
- `update_user`: update a member's display name and branch assignments within the selected organization.
- `update_role`: assign an organization role permitted to the caller.
- `set_membership_active`: suspend or reactivate one organization's membership without deleting branch assignments.
- `set_profile_active`: Super Admin only; suspend or reactivate a platform account.
- `set_platform_admin`: Super Admin only; grant or revoke platform-wide Super Admin status.

## Authorization boundaries

- Super Admin operations are global and require an active profile whose platform role is `super_admin`.
- Owner operations require an active Owner membership and the `organization.manage` permission for the exact organization in the request.
- Owners can invite, edit, change roles, and suspend/reactivate only Manager, Analyst, and Employee memberships in their own organization.
- Owners cannot create or administer another Owner, grant Super Admin, or modify another organization's records.
- The function validates role and branch ownership again on the server before writing.
- The last active Owner and last active Super Admin protections are enforced by the function.
- Membership suspension preserves existing branch assignments; reactivation does not grant new branch access.
- Users with different active organization roles are rejected during role changes because the current identity model still mirrors one role on `profiles.role`.

## Audit and data preservation

Sensitive actions append a row to `audit_logs`. If the business operation succeeds but the audit insert fails, the function returns `success: true` with an explicit `audit_warning`; the UI displays that warning rather than falsely reporting that the entire operation failed. Reconcile these cases in the audit log before considering the action fully compliant. User suspension is soft deactivation; it does not delete Auth accounts, profiles, memberships, or business records. Invite provisioning attempts compensating cleanup if profile, membership, or branch-access provisioning fails after Auth returns a user ID.

## Deployment requirements

The function source is committed under `supabase/functions/manage-organization-users/index.ts`, but it is **not deployed** to the connected Supabase project yet.

Before deployment:
1. Confirm the Auth email provider and sender configuration can deliver invitations.
2. Set `PRI_APP_URL` as a Supabase Edge Function secret to the exact deployed React app URL, including the trailing slash if desired.
3. Keep JWT verification enabled (`verify_jwt = true`).
4. Deploy the function only after the owner and Super Admin authorization tests below pass.

No production deployment or database write is performed by this document.

## Required validation before enabling

- Owner A can list and invite only operational users in Organization A.
- Owner A cannot list or modify Organization B, create another Owner, grant Super Admin, or suspend an Owner.
- Owner B cannot access Organization A.
- Super Admin can administer memberships across organizations and grant/revoke platform Super Admin status.
- Neither Owner nor Super Admin can remove the last active Owner of an organization.
- No caller can remove or suspend the last active Super Admin.
- A membership reactivation restores only its original branch assignments.
- Invite failure and partial provisioning do not leave an orphan profile or membership.
- Every successful administrative mutation produces an audit entry; if the API returns `audit_warning`, verify and reconcile the missing audit record before closing the incident.
- Build the React app and test invitation email redirect, password setup, login, and role-scoped access end to end.
