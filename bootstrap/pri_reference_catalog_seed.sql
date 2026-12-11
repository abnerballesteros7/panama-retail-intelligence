-- Static PRI permission catalogue required by default organization roles.
-- No customer roles, users, organizations, branches or operational data are seeded.
INSERT INTO public.permissions (permission_key, description)
VALUES
 ('products.read','Consultar productos'),('products.create','Crear productos'),
 ('products.update','Modificar productos'),('products.delete','Eliminar productos'),
 ('sales.read','Consultar ventas'),('sales.create','Registrar ventas'),
 ('sales.update','Modificar ventas'),('sales.delete','Eliminar ventas'),
 ('inventory.read','Consultar inventario'),('inventory.update','Modificar inventario'),
 ('prices.read','Consultar precios'),('prices.create','Registrar precios'),
 ('prices.update','Modificar precios'),('imports.read','Consultar importaciones'),
 ('imports.create','Cargar archivos CSV'),('reports.read','Consultar informes'),
 ('users.manage','Administrar usuarios'),('branches.manage','Administrar sucursales'),
 ('roles.manage','Administrar roles y permisos'),('organization.manage','Administrar organización')
ON CONFLICT (permission_key) DO UPDATE SET description = EXCLUDED.description;
