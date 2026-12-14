# PRI — Stage 5 closure
**Date:** 2026-11-30  
**Status:** Development scope closed; production readiness continues in Stage 6.

## Objective

Complete the essential SaaS workflows required for a multi-organization supermarket platform: secure imports, operational inventory, business reporting, organization/branch administration, and centrally governed user onboarding.

## Delivered

### 1. Reliable data imports
- CSV imports for products, daily sales, inventory, price history, and individual POS tickets.
- Header normalization for common Spanish column names, bounded file size/row count, and validation.
- Duplicate handling and SHA-256 file idempotency scoped by branch and import type.
- Atomic POS ticket ingestion through a tenant-validated database RPC.
- Import status/error handling and paginated catalog reads.
- Authenticated Supabase client and RLS remain the final data access boundary.

### 2. Business reporting
- Reports use authenticated tenant-scoped Supabase data rather than the old demonstration CSV.
- Date filters, KPIs, product/branch rankings, and CSV export.
- Explicit source selection between daily aggregate sales and individual POS tickets; the two sources are not automatically added together, avoiding double-counted revenue.
- POS ticket analytics aggregate ticket headers and item lines by Panama-local date.

### 3. Inventory operations
- Stock entry, exit, and adjustment movements.
- Append-only inventory movement ledger with before/after quantities, reason, actor, and timestamp.
- Atomic stock application, row locking, negative-stock prevention, and tenant-scoped RLS.
- Minimum-stock configuration remains separate from stock movement history.

### 4. Organization and branch management
- Owner can update their own organization contact details and manage branches within that organization.
- Branch deactivation is soft; history is preserved.
- Owners cannot create/delete organizations, change subscription plans, or manage user accounts and memberships.

### 5. User administration and onboarding
- Direct account creation and invitation remain Super Admin-only.
- Owners can submit access requests for an active branch in their own organization.
- Requests are limited to Manager, Analyst, and Employee; Owner and Super Admin roles cannot be requested through this workflow.
- Super Admin reviews and approves/rejects requests. Only approval creates the Auth invitation, profile, organization membership, and branch access.
- Request visibility and insertion are tenant-scoped by RLS; request creation and review are audited.
- Migration recorded in Supabase as `20261130071644_owner_user_access_requests`.

### 6. Quality and delivery controls
- Automated tests cover import logic, report aggregation, inventory ledger rules, organization scoping, user access requests, and security boundaries.
- CI runs the full automated test suite and builds the production Docker image.
- Main branch CI for commit `4136436da5703b78a465fdd20140f51782f30bb7` passed after the user-access-request feature was merged.
- Stage 5 implementation PRs #28–#43 contain the detailed change history.

## Verified operational checks

- Owner A can submit a request for an active branch in organization 6.
- Under Owner A's authenticated RLS context, the request is visible in organization 6 and not visible in organization 10.
- The database test was rolled back; no QA request was retained.
- RLS is enabled on `user_access_requests`; authenticated grants are SELECT and INSERT only. No authenticated UPDATE/DELETE grants or policies exist.
- The temporary POS ticket QA product `PRI-TEST-TICKET-20261130` was removed after verifying it had no dependent sales, sale items, daily sales, inventory, inventory movements, or price history.
- No synthetic sales or inventory records were added to customer data.

## Explicit limitations carried into Stage 6

These are not reasons to keep Stage 5 open; they are production rollout and real-data validation requirements:

1. **Email sender readiness:** Supabase Auth invitation delivery depends on a verified sender/domain and the production email provider configuration. The invitation flow is implemented, but delivery to real customer inboxes must be validated after sender verification.
2. **Real customer data:** Current sales, daily sales, inventory, inventory movements, and import history are empty in the connected project. Realistic end-to-end report validation requires customer-provided or approved QA data.
3. **Role-by-role live acceptance:** Automated authorization tests exist, but a production-like browser acceptance pass for Manager, Analyst, and Employee should be completed with controlled test accounts before customer rollout.
4. **Production operations:** Azure deployment, secrets management, backups/restore, monitoring, domain, and production release are Stage 6 work.

## Closure decision

Stage 5 is considered **closed for feature development**. The core SaaS feature set is implemented, integrated into `main`, and covered by automated CI. Stage 6 owns production deployment, verified email delivery, and final live acceptance with real or controlled data.

## Policy addendum — 2026-12-14

The centralized-invitation policy documented above is historical and is superseded for the current PRI web product by the organization-scoped administration model:

- An active Owner may invite and administer Manager, Analyst, and Employee memberships **only within the Owner's own active organization**, and only while the Owner's organization role has `organization.manage`.
- An Owner cannot create organizations, change plans, grant another Owner role, grant Super Admin, or administer another organization.
- Super Admin retains platform-level administration, but that role does not itself grant commercial data access to an organization.
- Manager, Analyst, and Employee do not gain user-administration privileges by default.
- Every invitation must validate the organization, role, active branch assignments, Auth email, and tenant scope server-side; the membership, branch access, and audit record must be committed atomically.
- This policy is not considered production-verified until the invitation migration is applied through controlled release and role-by-role end-to-end tests pass.

This addendum records the current intended policy; it does not claim that the pending invitation fix has been deployed.
