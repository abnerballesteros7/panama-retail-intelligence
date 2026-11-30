# PRI — Revisión de seguridad y rendimiento (30-NOV-2026)

## Alcance y límites

Esta revisión se ejecutó contra el proyecto Supabase de PRI y la rama `infra/azure-container-prep`. Incluye inventario de tablas, RLS, políticas, grants, funciones privilegiadas, asesores de Supabase y pruebas transaccionales de aislamiento multiempresa con dos Owners.

No es una certificación externa ni sustituye pruebas CRUD completas por cada rol. Las tablas comerciales todavía no contienen registros operativos, por lo que las políticas de lectura/escritura sobre ventas, productos, inventario, precios e importaciones requieren pruebas con fixtures representativos antes de producción.

## Hallazgos verificados

- 17 tablas base en el esquema `public`; las 17 tienen RLS habilitado.
- El rol `anon` no tiene privilegios SELECT, INSERT, UPDATE ni DELETE sobre esas tablas.
- El rol `authenticated` dispone únicamente de los grants de tabla configurados; RLS sigue determinando las filas y operaciones permitidas.
- Las políticas se aplican a `authenticated`, no a `PUBLIC`.
- Las funciones de autorización `private.*` que usan `SECURITY DEFINER` tienen `search_path = ''`; no conceden ejecución a `anon`. Las funciones de trigger privilegiadas no conceden ejecución directa a `anon` ni a `authenticated`.
- `audit_logs` solo permite SELECT al Super Admin.
- La gestión de perfiles, membresías y asignaciones de sucursales continúa reservada al Super Admin. Los Owners no crean, invitan ni administran cuentas de usuario.
- Los dos Owners de prueba conservaron aislamiento en organizaciones y sucursales: cada uno actualizó su propia organización/sucursal (1 fila) y no modificó las de la otra organización (0 filas).
- Se cargaron fixtures temporales para ambos tenants y se verificó que cada Owner solo ve una fila propia en cada una de estas siete tablas: `products`, `sales`, `sale_items`, `daily_sales`, `inventory`, `price_history` y `csv_imports`.
- Para ambos Owners, los intentos de UPDATE sobre los dos tenants afectaron únicamente la fila propia (1 fila por tabla); los registros del otro tenant quedaron invisibles para la operación.
- Con Owner A, los INSERT cross-tenant en esas siete tablas fueron rechazados por RLS. También se confirmó que puede insertar una sucursal en su propia organización y que no puede insertarla en la organización ajena.
- Owner A no pudo modificar el perfil ni la membresía de un usuario de otro tenant (0 filas), eliminar físicamente su propia sucursal (0 filas) ni eliminar la organización ajena (0 filas). Esto respalda que la administración de cuentas y las eliminaciones físicas siguen siendo exclusivas del Super Admin.
- Todas las pruebas de fixtures y escrituras se ejecutaron dentro de transacciones con `ROLLBACK`; no se dejaron datos de prueba persistentes.
- La política de SELECT de `profiles` se consolidó en una única política equivalente para Super Admin, propietario autorizado y lectura del propio perfil.
- La política de actualización de `pri_ai_settings` usa subconsultas para evitar reevaluaciones innecesarias de las funciones de identidad.
- Se añadieron índices para `csv_imports.uploaded_by`, `daily_sales.product_id` e `inventory.product_id`.
- El workspace inicial (`src/workspace.py`) consulta con el cliente Supabase autenticado y obtiene identidad, organizaciones, sucursales y permisos desde el Security Engine. La navegación comercial depende de permisos por sucursal; la sección Organización requiere `organization.manage` a nivel de organización. No utiliza el cliente service-role ni datos sintéticos para clientes.
- La suite offline del workspace cubre la navegación de Employee, Analyst y Manager, el acceso organizacional condicionado a `organization.manage`, la separación de permisos entre sucursales y la agregación diaria de ventas. Incluye una regresión que convierte cualquier `FutureWarning` de pandas en fallo de prueba.
- GitHub Actions run #64 (`46352354408`) terminó correctamente después de estos cambios.
- GitHub Actions ejecutó correctamente el run #63 (`a992f367a9dcba6d6de7885dc796ffafb341dd91`), incluyendo las pruebas offline y los checks de compilación de `dashboard.py` y `src/workspace.py`.

## Migraciones relevantes aplicadas

- `20261130031007_move_pri_rls_helpers_to_private_schema`
- `20261130040333_owner_org_branch_permissions`
- `20261130041005_rls_policy_performance`

Se verificó que los cuatro archivos versionados del directorio `migrations/` coinciden exactamente con las cuatro versiones registradas en Supabase. No se volvió a ejecutar ninguna de estas migraciones durante la alineación del repositorio.

## Matriz de roles configurada en Supabase

Los roles base consultados en las organizaciones activas mantienen estas cantidades de permisos asignados:

| Rol | Permisos |
|---|---:|
| Owner | 19 |
| Manager | 16 |
| Analyst | 6 |
| Employee | 3 |

La plantilla Employee permite leer ventas, inventario y productos. Analyst añade lectura de importaciones, precios e informes. Manager dispone además de permisos operativos de escritura. Owner incluye administración de organización/sucursales y roles. Los usuarios de prueba activos disponibles para las comprobaciones de aislamiento son Owners; todavía no hay cuentas Manager, Analyst y Employee activas con las que completar la matriz de pruebas funcionales por rol.

## Avisos actuales de Supabase

### Seguridad

Permanece un aviso: **Leaked Password Protection Disabled**. Supabase Auth no está comprobando contraseñas comprometidas contra HaveIBeenPwned. Se documenta como limitación de configuración/plan; debe habilitarse cuando el plan y la configuración de Auth lo permitan.

### Rendimiento

- Permanece una FK sin índice en `pri_ai_settings.updated_by`. La tabla es una configuración singleton (una fila), por lo que no se añadió un índice de bajo valor.
- El asesor informa índices no utilizados. Esto es esperable en tablas vacías o con muy poco tráfico durante la fase actual; no se eliminan índices de acceso previstos para los módulos operativos.
- No se observan otros avisos de seguridad en la consulta actual del asesor.

## Trabajo que aún debe completarse antes de producción

1. Incorporar pruebas automatizadas pgTAP por tabla para SELECT, INSERT, UPDATE y DELETE, incluyendo casos permitidos y denegados para anon, usuarios autenticados de la misma organización y usuarios de otro tenant.
2. Ejecutar pruebas CRUD con fixtures transaccionales en las tablas comerciales cuando estén definidos los contratos de importación y operación.
3. Validar permisos de Manager, Analyst y Employee con cuentas de prueba dedicadas; la prueba de dos Owners no sustituye esa matriz.
4. Probar integridad tenant de ventas, partidas, productos, inventario, precios e importaciones con intentos explícitos de asociar IDs de otra sucursal.
5. Repetir los asesores tras poblar datos de prueba y antes de producción.

## Referencias de comprobación

- [Supabase Row Level Security](https://supabase.com/docs/guides/database/postgres/row-level-security)
- [Supabase Database Linter](https://supabase.com/docs/guides/database/database-linter)
- [Supabase Password Security](https://supabase.com/docs/guides/auth/password-security#password-strength-and-leaked-password-protection)
