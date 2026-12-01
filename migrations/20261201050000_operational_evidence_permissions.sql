-- Stage 7.7: add explicit operational-evidence permissions.
-- Existing system roles are backfilled without changing custom roles or memberships.

INSERT INTO public.permissions (permission_key, description)
VALUES
    ('operational_evidence.read', 'Consultar evidencia operativa aprobada y su historial'),
    ('operational_evidence.submit', 'Enviar evidencia operativa para una sucursal autorizada'),
    ('operational_evidence.review', 'Aprobar, rechazar o revocar evidencia de otro usuario')
ON CONFLICT (permission_key)
DO UPDATE SET description = EXCLUDED.description;

-- Backfill only the built-in system roles. Custom roles receive no implicit grants.
INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles AS r
JOIN public.permissions AS p
  ON p.permission_key IN (
      'operational_evidence.read',
      'operational_evidence.submit',
      'operational_evidence.review'
  )
WHERE r.is_system IS TRUE
  AND r.slug = 'owner'
ON CONFLICT (role_id, permission_id) DO NOTHING;

INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles AS r
JOIN public.permissions AS p
  ON p.permission_key IN (
      'operational_evidence.read',
      'operational_evidence.submit'
  )
WHERE r.is_system IS TRUE
  AND r.slug = 'manager'
ON CONFLICT (role_id, permission_id) DO NOTHING;

INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles AS r
JOIN public.permissions AS p
  ON p.permission_key = 'operational_evidence.read'
WHERE r.is_system IS TRUE
  AND r.slug = 'analyst'
ON CONFLICT (role_id, permission_id) DO NOTHING;

-- Keep future organizations aligned with the same matrix.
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

    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles AS r
    CROSS JOIN public.permissions AS p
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
        'operational_evidence.read',
        'operational_evidence.submit'
      )
    ON CONFLICT (role_id, permission_id) DO NOTHING;

    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles AS r
    CROSS JOIN public.permissions AS p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'analyst'
      AND p.permission_key IN (
        'products.read', 'sales.read',
        'inventory.read', 'prices.read',
        'imports.read', 'reports.read',
        'operational_evidence.read'
      )
    ON CONFLICT (role_id, permission_id) DO NOTHING;

    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles AS r
    CROSS JOIN public.permissions AS p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'employee'
      AND p.permission_key IN (
        'products.read', 'sales.read', 'inventory.read'
      )
    ON CONFLICT (role_id, permission_id) DO NOTHING;

    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles AS r
    CROSS JOIN public.permissions AS p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'owner'
    ON CONFLICT (role_id, permission_id) DO NOTHING;

    RETURN NEW;
END;
$function$;

REVOKE ALL ON FUNCTION public.create_pri_default_roles() FROM PUBLIC, anon, authenticated;
