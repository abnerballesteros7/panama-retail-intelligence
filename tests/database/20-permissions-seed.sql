-- Catálogo oficial de permisos PRI para pruebas locales.
-- Se ejecuta después del esquema y antes de crear organizaciones.

INSERT INTO public.permissions (id, permission_key, description)
VALUES
    (1,  'products.read',       'Consultar productos'),
    (2,  'products.create',     'Crear productos'),
    (3,  'products.update',     'Modificar productos'),
    (4,  'products.delete',     'Eliminar productos'),
    (5,  'sales.read',          'Consultar ventas'),
    (6,  'sales.create',        'Registrar ventas'),
    (7,  'sales.update',        'Modificar ventas'),
    (8,  'sales.delete',        'Eliminar ventas'),
    (9,  'inventory.read',      'Consultar inventario'),
    (10, 'inventory.update',    'Modificar inventario'),
    (11, 'prices.read',         'Consultar precios'),
    (12, 'prices.create',       'Registrar precios'),
    (13, 'prices.update',       'Modificar precios'),
    (14, 'imports.read',        'Consultar importaciones'),
    (15, 'imports.create',      'Cargar archivos CSV'),
    (16, 'reports.read',        'Consultar informes'),
    (17, 'users.manage',        'Administrar usuarios'),
    (18, 'branches.manage',     'Administrar sucursales'),
    (19, 'roles.manage',        'Administrar roles y permisos'),
    (20, 'organization.manage', 'Administrar organización'),
    (21, 'operational_evidence.read', 'Consultar evidencia operativa'),
    (22, 'operational_evidence.submit', 'Enviar evidencia operativa'),
    (23, 'operational_evidence.review', 'Revisar evidencia operativa')
ON CONFLICT (permission_key)
DO UPDATE SET description = EXCLUDED.description;

SELECT setval(
    pg_get_serial_sequence('public.permissions', 'id'),
    (SELECT MAX(id) FROM public.permissions),
    true
);
