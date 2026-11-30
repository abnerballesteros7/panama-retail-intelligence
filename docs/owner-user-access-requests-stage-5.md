# Owner user access requests

## Purpose

Owners can request additional staff accounts for their own organization without receiving direct access to Supabase Auth or platform-wide user administration.

## Owner workflow

1. The Owner opens **Personal** in the organization workspace.
2. The Owner selects one active organization branch.
3. The Owner enters the collaborator's full name and email and requests one of the operational roles: Manager, Analyst, or Employee.
4. PRI stores the request as pending and shows its status in the organization's request history.
5. The Owner cannot create the Auth account, send an invitation, approve a request, change its status, or assign Owner/Super Admin roles.

## Super Admin workflow

1. The Super Admin opens **Gestión global de usuarios → Solicitudes de acceso**.
2. The Super Admin reviews organization, branch, name, email, and requested role.
3. On approval, PRI verifies the organization, branch, role, email uniqueness, and current Super Admin session.
4. PRI invites the user by email and creates the profile, organization membership, and branch access.
5. If any database step fails after Auth invitation creation, PRI attempts to remove the partial access records and Auth account.
6. Rejections retain a review note and reviewer/timestamp for traceability.

## Database security

- `user_access_requests` has RLS enabled.
- Authenticated Owners can only SELECT requests for organizations where their active role has `organization.manage`.
- Authenticated Owners can INSERT pending requests only for their own organization; the database trigger stamps `requested_by` from `auth.uid()`.
- The database trigger verifies that the branch is active and belongs to the requested organization, and that the role belongs to that organization and is Manager, Analyst, or Employee.
- Authenticated users receive no UPDATE or DELETE privileges on requests.
- Only the Super Admin approval UI uses the server-side service-role client to approve/reject and create accounts.
- Audit entries capture request creation and review status changes.
- No user account, organization membership, or branch access is created when an Owner submits a request.

## Email delivery

Approval uses the existing Supabase Auth `invite_user_by_email` flow and the same PRI redirect URL as direct Super Admin invitations. Delivery therefore remains dependent on the project's configured Auth email provider and verified sender configuration.

## Validation

Offline tests cover email validation, allowed role boundaries, and organization/branch scoping. CI runs the complete automated test suite and builds the production Docker image. Database migration tests must additionally verify RLS behavior as Owner A, Owner B, and Super Admin before the feature is considered production-validated.
