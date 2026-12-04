-- Keep platform user administration outside tenant Owner defaults.
-- Tenant Owners manage their organization and may request collaborators, but
-- only Super Admin creates/invites Auth users and assigns memberships.

BEGIN;

DELETE FROM public.role_permissions rp
USING public.roles r, public.permissions p
WHERE rp.role_id = r.id
  AND rp.permission_id = p.id
  AND r.is_system IS TRUE
  AND r.slug = 'owner'
  AND p.permission_key = 'users.manage';

CREATE OR REPLACE FUNCTION public.create_pri_default_roles()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $$
BEGIN
    INSERT INTO public.roles
        (organization_id, name, slug, description, is_system)
    VALUES
        (NEW.id, 'Owner', 'owner',
         'Administración completa de la organización', TRUE),
        (NEW.id, 'Manager', 'manager',
         'Administración de sucursales autorizadas', TRUE),
        (NEW.id, 'Analyst', 'analyst',
         'Consulta de datos e informes', TRUE),
        (NEW.id, 'Employee', 'employee',
         'Acceso operativo limitado', TRUE)
    ON CONFLICT (organization_id, slug) DO NOTHING;

    -- Manager: operational permissions plus evidence read/submit.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'manager'
      AND p.permission_key IN (
        'products.read', 'products.create',
        'products.update', 'products.delete',
        'sales.read', 'sales.create',
        'sales.update', 'sales.delete',
        'inventory.read', 'inventory.update',
        'prices.read', 'prices.create', 'prices.update',
        'imports.read', 'imports.create',
        'reports.read',
        'operational_evidence.read', 'operational_evidence.submit'
      )
    ON CONFLICT DO NOTHING;

    -- Analyst: read permissions plus evidence read.
    -- Forecast evaluation artifact persistence is granted separately by its
    -- dedicated migration and remains a narrow append-only capability.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'analyst'
      AND p.permission_key IN (
        'products.read', 'sales.read',
        'inventory.read', 'prices.read',
        'imports.read', 'reports.read',
        'operational_evidence.read'
      )
    ON CONFLICT DO NOTHING;

    -- Employee: limited operational read permissions.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'employee'
      AND p.permission_key IN (
        'products.read', 'sales.read', 'inventory.read'
      )
    ON CONFLICT DO NOTHING;

    -- Owner receives tenant permissions, never platform user administration.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'owner'
      AND p.permission_key <> 'users.manage'
    ON CONFLICT DO NOTHING;

    RETURN NEW;
END;
$$;

COMMIT;
