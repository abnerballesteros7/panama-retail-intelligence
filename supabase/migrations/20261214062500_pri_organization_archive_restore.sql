ALTER TABLE public.organizations
  ADD COLUMN IF NOT EXISTS deleted_at timestamptz,
  ADD COLUMN IF NOT EXISTS deleted_by uuid REFERENCES auth.users(id) ON DELETE SET NULL;

ALTER TABLE public.organizations
  DROP CONSTRAINT IF EXISTS organizations_deleted_must_be_inactive;

ALTER TABLE public.organizations
  ADD CONSTRAINT organizations_deleted_must_be_inactive
  CHECK (deleted_at IS NULL OR is_active IS FALSE);
