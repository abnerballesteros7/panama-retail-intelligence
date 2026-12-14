# Owner organization and branch management

## Scope

The customer workspace now exposes an organization settings page to authenticated users whose current organization membership grants `organization.manage`. The page supports:

- Updating the organization's display name and contact email.
- Creating branches under the selected authorized organization.
- Updating active branch names and contact emails.
- Deactivating a branch without deleting its commercial history.

The Owner can now create additional organizations from the "Mis organizaciones" page. The database creates each tenant on the free plan, initializes its standard roles/modules, and assigns the authenticated creator as its Owner. Organization deletion, plan changes, module entitlements, account creation outside the existing invitation workflow, and platform roles remain reserved to the Super Admin.

## Authorization

- The authenticated Supabase client is used for every read and write.
- The application filters organizations by `organization.manage` and branches by `branches.manage`.
- PostgreSQL RLS remains the final authorization boundary for organization updates and branch inserts/updates.
- The organization ID is taken from the current authorized principal; branch updates additionally filter by both branch ID and organization ID.
- An existing active Owner may create a new organization only for themselves; the database derives the creator from `auth.uid()` and does not accept a client-supplied user ID.
- New organizations are always created on the `free` plan. Existing triggers initialize default roles and baseline modules; no paid plan or optional module is granted.
- The Super Admin remains the only role allowed to delete organizations, change plans, manage module entitlements, and manage platform user accounts.

## Data behavior

- Deactivation updates `Supermarkets.is_active`; it does not delete branches, sales, inventory, imports, or audit history. Reactivation remains a Super Admin operation because inactive branches are intentionally excluded from the Owner's active workspace scope.
- The Super Admin's organization `Eliminar` action is a reversible archive: it sets `organizations.is_active=false`, records `deleted_at`/`deleted_by`, and writes an audit event. Archived organizations disappear from active workspaces and can be restored by Super Admin; restoration leaves them suspended until explicitly reactivated. No branches, memberships, commercial records, FoodTrace records, or audit history are deleted. Direct hard deletion through the client API is revoked; permanent data erasure is not exposed in the operational UI.
- Branch identifiers are generated from the branch name for operational convenience; they are not treated as authorization tokens.
- No schema migration or production data changes are included.

## Validation

Offline tests cover slug normalization, optional contact-email validation, and organization/branch authorization scoping. GitHub Actions validates the complete test suite and production Docker image for the pull request.
