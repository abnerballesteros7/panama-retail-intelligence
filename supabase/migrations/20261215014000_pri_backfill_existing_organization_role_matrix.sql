-- Backfill the canonical role matrix for organizations that already exist.
-- Only the canonical PRI permission keys are normalized; custom permissions
-- outside this list remain untouched. Role identity remains tenant-scoped.

DO $$
DECLARE
  v_org record;
  v_role record;
BEGIN
  FOR v_org IN
    SELECT id FROM public.organizations ORDER BY id
  LOOP
    INSERT INTO public.roles (organization_id,name,slug,description,is_system)
    VALUES
      (v_org.id,'Owner','owner','Administración completa de la organización',true),
      (v_org.id,'Manager','manager','Administración de sucursales autorizadas',true),
      (v_org.id,'Analyst','analyst','Consulta de datos e informes',true),
      (v_org.id,'Employee','employee','Acceso operativo limitado',true)
    ON CONFLICT (organization_id,slug) DO UPDATE
      SET name=EXCLUDED.name,
          description=EXCLUDED.description,
          is_system=true;

    -- Replace only canonical PRI grants. This removes stale write grants
    -- from Analyst/Employee without touching custom permission keys.
    DELETE FROM public.role_permissions rp
    USING public.roles r, public.permissions p
    WHERE rp.role_id=r.id
      AND rp.permission_id=p.id
      AND r.organization_id=v_org.id
      AND r.slug IN ('owner','manager','analyst','employee')
      AND p.permission_key IN (
        'branches.manage','imports.create','imports.read',
        'intelligence.evaluations.read','intelligence.evaluations.write',
        'inventory.read','inventory.update',
        'operational_evidence.read','operational_evidence.review','operational_evidence.submit',
        'organization.manage','prices.create','prices.read','prices.update',
        'products.create','products.delete','products.read','products.update',
        'reports.read','roles.manage',
        'sales.create','sales.delete','sales.read','sales.update','users.manage'
      );

    -- Owner: all organization-scoped permissions.
    INSERT INTO public.role_permissions(role_id,permission_id)
    SELECT r.id,p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id=v_org.id AND r.slug='owner'
    ON CONFLICT DO NOTHING;

    -- Manager: 16 core operational permissions plus evidence read/submit.
    INSERT INTO public.role_permissions(role_id,permission_id)
    SELECT r.id,p.id
    FROM public.roles r
    JOIN public.permissions p ON p.permission_key IN (
      'products.read','products.create','products.update','products.delete',
      'sales.read','sales.create','sales.update','sales.delete',
      'inventory.read','inventory.update',
      'prices.read','prices.create','prices.update',
      'imports.read','imports.create','reports.read',
      'operational_evidence.read','operational_evidence.submit'
    )
    WHERE r.organization_id=v_org.id AND r.slug='manager'
    ON CONFLICT DO NOTHING;

    -- Analyst: six core read permissions, evidence read and intelligence read.
    INSERT INTO public.role_permissions(role_id,permission_id)
    SELECT r.id,p.id
    FROM public.roles r
    JOIN public.permissions p ON p.permission_key IN (
      'products.read','sales.read','inventory.read','prices.read',
      'imports.read','reports.read','operational_evidence.read',
      'intelligence.evaluations.read'
    )
    WHERE r.organization_id=v_org.id AND r.slug='analyst'
    ON CONFLICT DO NOTHING;

    -- Employee: three basic read permissions only.
    INSERT INTO public.role_permissions(role_id,permission_id)
    SELECT r.id,p.id
    FROM public.roles r
    JOIN public.permissions p ON p.permission_key IN (
      'products.read','sales.read','inventory.read'
    )
    WHERE r.organization_id=v_org.id AND r.slug='employee'
    ON CONFLICT DO NOTHING;
  END LOOP;
END;
$$;
