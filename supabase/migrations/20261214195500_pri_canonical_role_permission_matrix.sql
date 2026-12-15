-- PRI canonical role matrix.
-- The agreed 20/16/6/3 counts describe core permissions. Evidence and
-- intelligence-evaluation permissions are explicit feature add-ons and do
-- not change those core counts.
--
-- This migration updates the default-role trigger for organizations created
-- after deployment. It deliberately does not rewrite existing role grants:
-- custom grants must not be silently removed or overwritten.

-- Keep intelligence-evaluation write access away from the read-only Analyst role.
CREATE OR REPLACE FUNCTION private.grant_intelligence_evaluation_read()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
BEGIN
    IF NEW.is_system IS TRUE AND NEW.slug IN ('owner', 'manager') THEN
        INSERT INTO public.role_permissions (role_id, permission_id)
        SELECT NEW.id, p.id
        FROM public.permissions p
        WHERE p.permission_key IN (
            'intelligence.evaluations.read',
            'intelligence.evaluations.write'
        )
        ON CONFLICT DO NOTHING;
    ELSIF NEW.is_system IS TRUE AND NEW.slug = 'analyst' THEN
        INSERT INTO public.role_permissions (role_id, permission_id)
        SELECT NEW.id, p.id
        FROM public.permissions p
        WHERE p.permission_key = 'intelligence.evaluations.read'
        ON CONFLICT DO NOTHING;
    END IF;
    RETURN NEW;
END;
$function$;

CREATE OR REPLACE FUNCTION public.create_pri_default_roles()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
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

    -- Manager: 16 core operational permissions.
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
        'reports.read'
      )
    ON CONFLICT DO NOTHING;

    -- Manager feature add-on: evidence read and submit; never review.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'manager'
      AND p.permission_key IN (
        'operational_evidence.read',
        'operational_evidence.submit'
      )
    ON CONFLICT DO NOTHING;

    -- Analyst: 6 core read-only permissions.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'analyst'
      AND p.permission_key IN (
        'products.read', 'sales.read',
        'inventory.read', 'prices.read',
        'imports.read', 'reports.read'
      )
    ON CONFLICT DO NOTHING;

    -- Analyst feature add-on: read evidence and intelligence evaluations.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'analyst'
      AND p.permission_key IN (
        'operational_evidence.read',
        'intelligence.evaluations.read'
      )
    ON CONFLICT DO NOTHING;

    -- Employee: 3 core read permissions; no feature add-ons by default.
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

    -- Owner: all organization-scoped permissions, including users.manage.
    -- users.manage is not platform administration; platform access remains
    -- a separate Super Admin capability and does not grant tenant data access.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'owner'
    ON CONFLICT DO NOTHING;

    RETURN NEW;
END;
$function$;
