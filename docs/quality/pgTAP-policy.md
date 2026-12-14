# PRI database quality gates

pgTAP is the required database regression-test framework for schema, RPC, authorization, and tenant-isolation changes.

## Required checks

1. Run the isolated PostgreSQL 17 + pgTAP test image in GitHub Actions. Never point destructive test fixtures at a customer or production database.
2. Add positive and negative assertions for each affected role and permission.
3. Verify tenant isolation, branch scope, RLS policies, function grants, SECURITY DEFINER behavior, and transaction atomicity where applicable.
4. Exercise RPC contracts and migration behavior against a clean test database.
5. Keep browser authentication and user journeys covered by separate end-to-end tests. pgTAP does not prove that an Edge Function, Auth email invitation, frontend flow, or browser session works end to end.
6. Require the workflow to pass on the exact pull-request head SHA before merge. A missing, skipped, or stale run is not a pass.
7. Do not mark a roadmap item complete based only on UI presence or schema-object existence. Require runtime evidence and documented test results.

## Invitation bootstrap regression

The invited-user bootstrap test verifies the database-side contract for accepting the active employee profile created by the Auth trigger, rejecting incompatible profiles and mismatched email identities, validating organization roles and branch assignments, enforcing service-role-only RPC execution, and recording membership/branch access/audit data atomically.

The database test is necessary but not sufficient. A separate end-to-end test must create an invitation through the deployed Edge Function and verify the invited identity can complete onboarding with only its intended organization and branch permissions.


## Workflow trigger

The security workflow is enabled for pull requests targeting `feat/pri-web-experience`; its base-branch definition includes the invited-user bootstrap regression test so GitHub can execute it for this pull request.

<!-- Trigger a fresh pull_request synchronize run after enabling the base-branch workflow. -->
