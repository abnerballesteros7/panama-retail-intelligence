# PRI — matriz de experiencias y permisos por rol

Fecha de auditoría: 2026-12-14  
Rama base: `feat/pri-web-experience`

Este documento registra el estado observado y los criterios para completar las experiencias Owner, Manager, Analyst y Employee. No sustituye el checklist maestro de [Issue #308](https://github.com/abnerballesteros7/panama-retail-intelligence/issues/308).

## Estado comprobado

### Base de datos (lectura de producción)

- `public.permissions`: 25 permisos registrados.
- `public.roles`: 0 roles porque actualmente no hay organizaciones.
- `public.role_permissions`: 0 asignaciones porque no hay organizaciones.
- Perfil global restante: 1 Super Admin.
- Trigger `on_pri_auth_user_created`: crea un perfil global `employee`; el rol Owner se asigna únicamente dentro de la organización durante el onboarding.
- El trigger `trg_pri_default_roles` ejecuta `public.create_pri_default_roles()` al crear una organización.

### Discrepancia de la matriz de permisos

El usuario había acordado como referencia de producto: Owner 20 permisos, Manager 16, Analyst 6 y Employee 3.

La función actual `public.create_pri_default_roles()` no coincide exactamente con esa referencia:

| Rol | Asignación actual definida por la función | Referencia acordada |
|---|---:|---:|
| Owner | 24 (todos menos `users.manage`) | 20 |
| Manager | 18 (16 operativos + evidencia read/submit) | 16 |
| Analyst | 7 (6 de lectura/análisis + evidencia read) | 6 |
| Employee | 3 | 3 |

No se debe cambiar esta matriz por intuición. Antes de una migración se debe resolver, con pruebas, qué permisos nuevos pertenecen a cada rol y si los permisos de evidencia/inteligencia se consideran adicionales o forman parte de los conteos originales.

## Experiencia esperada por rol

### Owner — administración de su organización

- Dashboard consolidado de su organización y sus sucursales.
- Crear y administrar sucursales dentro de su organización.
- Invitar y administrar Manager, Analyst y Employee dentro de su organización, sujeto a la corrección del flujo de invitaciones.
- Administrar configuración organizacional, módulos habilitados y asignaciones autorizadas.
- Gestionar catálogo, precios, inventario, ventas, compras, proveedores, FoodTrace, importaciones y reportes cuando el módulo esté habilitado y el permiso exista.
- No puede administrar otras organizaciones, planes globales ni cuentas Super Admin por tener rol Owner.

### Manager — operación de sucursales asignadas

- Dashboard operativo limitado a las sucursales asignadas.
- Operación diaria de ventas, inventario, productos y precios según permisos.
- Compras, recepción, proveedores, alertas y evidencia operativa cuando se habiliten los permisos específicos.
- No puede cambiar configuración global de la organización, administrar sucursales no asignadas ni conceder privilegios de Owner/Super Admin.
- No debe ver información de sucursales fuera de su alcance aunque cambie filtros o manipule peticiones.

### Analyst — lectura e inteligencia

- Dashboard analítico para sucursales autorizadas.
- Reportes, ventas, productos, inventario, precios y análisis/PRI Intelligence de solo lectura. Excepción acotada: puede guardar artefactos de evaluación de inteligencia mediante la RPC autenticada `persist_intelligence_evaluation_artifact`, que exige `intelligence.evaluations.write`, acceso activo a la sucursal y validación del servidor. La capacidad es append-only e idempotente; no concede INSERT directo ni permite editar ventas, productos, inventario o precios.
- Exportaciones solo cuando exista permiso explícito.
- No registra ventas, modifica inventario/productos/precios, administra usuarios ni modifica configuración.

### Employee — operación asignada

- Experiencia simplificada para tareas asignadas y sucursales autorizadas.
- POS/caja, consulta de productos e inventario y ejecución de tareas solo cuando se concedan permisos específicos.
- No crea productos, administra usuarios, ve información financiera global ni accede a sucursales no asignadas.
- La cuenta global bootstrap `employee` no equivale por sí sola a una membresía organizacional.

## Hallazgos de frontend

En `web/src/App.tsx`:

- La navegación se filtra por permisos y módulos usando `can()`.
- El grupo de administración organizacional se muestra únicamente a Owners.
- Las secciones del Centro de control se reservan para Super Admin.
- Las pantallas operativas que todavía no están conectadas muestran un aviso de “se habilitará al completar su migración funcional”; por tanto, no constituyen dashboards funcionales por rol.
- Inventario reutiliza actualmente `ProductsPage`; Ventas, Precios y Análisis aún no tienen una experiencia operativa completa conectada en esa ruta.

En `web/src/lib/workspace.ts`:

- Se resuelven membresías, roles, sucursales, permisos y módulos habilitados.
- El acceso por sucursal se deriva de `user_supermarket_access`; Owner obtiene las sucursales de su organización.
- Las comprobaciones de permisos frontend son una capa de UX; RLS/RPC/Edge Functions deben aplicar la autorización real.

## Criterios de aceptación por rol

Cada experiencia se considerará terminada solo cuando cumpla todo lo siguiente:

1. Menú y dashboard específicos del rol, sin módulos que terminen en pantallas placeholder.
2. Consultas limitadas a organización y sucursales asignadas.
3. Permisos validados en UI y también en RLS/RPC/Edge Functions.
4. Pruebas positivas y negativas para cada permiso, incluidos intentos de acceso cruzado.
5. Pruebas de flujo real: onboarding, invitación, inicio de sesión y operación.
6. Diseño responsive para escritorio y teléfono.
7. Actualización del checklist maestro #308 con evidencia y PR.

## Secuencia de implementación

1. Resolver y probar la matriz canónica de permisos, sin alterar producción en esta fase.
2. Corregir onboarding e invitaciones para que las membresías y roles se creen de forma consistente.
3. Implementar Owner Workspace y User Access Center funcional.
4. Implementar Manager Workspace con filtros y escrituras por sucursal asignada.
5. Implementar Analyst Workspace de solo lectura con reportes reales.
6. Implementar Employee Workspace/POS con permisos mínimos.
7. Ejecutar pruebas pgTAP, pruebas de funciones y E2E por rol.

## Seguridad y alcance

- Super Admin conserva administración de plataforma; no recibe acceso comercial automático a datos de una organización.
- Owner administra solo su organización.
- Manager, Analyst y Employee operan solo dentro de sucursales autorizadas.
- No usar datos sintéticos como si fueran métricas reales.
- No marcar tareas completadas por documentación o presencia de componentes.
- Esta auditoría no modifica el esquema ni datos de producción.


## Hallazgo crítico corregido en la rama del PR

La Edge Function `manage-organization-users` exigía simultáneamente que el perfil global tuviera `role = owner` y que la membresía de la organización fuera Owner. Esto contradice el modelo de identidad vigente: el trigger de Auth crea el perfil global como `employee`, mientras que Owner es un rol de organización asignado en `organization_members`.

- Se eliminó la comprobación incorrecta del rol global.
- La autorización continúa exigiendo membresía activa Owner, correspondencia con el rol `owner` de esa organización, permiso `organization.manage` y organización activa.
- Super Admin conserva su ruta de autorización de plataforma.
- El cambio está en la rama del PR; no está desplegado en producción.
- Antes de habilitarlo se deben ejecutar pruebas negativas: Manager/Analyst/Employee no pueden administrar usuarios; Owner de otra organización no puede administrar esta; Owner sin `organization.manage` no puede administrar; Super Admin sí puede hacerlo.



## Desalineación adicional en pruebas existentes

La prueba `tests/database/003_role_permissions.sql` actualmente espera Owner=24, Manager=20 y Analyst=9, mientras que la función de seed leída en producción define Owner=24, Manager=18 y Analyst=7. Además, el fixture asigna `profiles.role = owner` al Owner de prueba, aunque el trigger real de Auth inicializa el perfil global como `employee` y el Owner se deriva de la membresía organizacional.

Por tanto, esa prueba no representa de forma fiel el modelo de onboarding actual y sus conteos no coinciden con el seed auditado. No se debe usar como evidencia de que la matriz está aprobada o pasa. El siguiente paso es definir una matriz canónica explícita a partir de las 25 claves, actualizar seed + pruebas en una migración revisable y validar el modelo con perfiles globales employee y roles organizacionales separados. La referencia de producto 20/16/6/3 se conserva como objetivo pendiente, no como comportamiento actualmente demostrado.


## Corrección de contexto multi-organización en el Workspace

El frontend inicialmente elegía el título y las capacidades del Workspace buscando si el usuario tenía algún rol Owner/Manager/Analyst en cualquiera de sus organizaciones. En cuentas con roles diferentes por organización, eso podía presentar un Workspace Owner mientras la organización seleccionada correspondía a una membresía Manager.

Se corrigió `web/src/App.tsx` para resolver el rol a partir de la organización seleccionada. Si se muestran varias organizaciones con roles distintos, presenta un estado neutral de selección multi-organización hasta que el usuario elija una. La etiqueta de rol de la sesión también sigue ese contexto. Esta resolución es presentación; la autorización efectiva continúa en `can()`, Edge Functions y RLS.


## Matriz canónica propuesta para revisión (no aplicada a producción)

La reconciliación confirma que la referencia acordada 20/16/6/3 corresponde a los permisos **core**. Cinco permisos añadidos posteriormente pertenecen a capacidades especializadas de evidencia e inteligencia; se conceden como extensiones explícitas y no alteran el conteo core.

### Permisos core

| Rol | Conteo core | Claves |
|---|---:|---|
| Owner | 20 | Todas las claves organizacionales core: `branches.manage`, `imports.create/read`, `inventory.read/update`, `organization.manage`, `prices.create/read/update`, `products.create/delete/read/update`, `reports.read`, `roles.manage`, `sales.create/delete/read/update`, `users.manage`. |
| Manager | 16 | `products.create/delete/read/update`, `sales.create/delete/read/update`, `inventory.read/update`, `prices.create/read/update`, `imports.create/read`, `reports.read`. |
| Analyst | 6 | `products.read`, `sales.read`, `inventory.read`, `prices.read`, `imports.read`, `reports.read`. |
| Employee | 3 | `products.read`, `sales.read`, `inventory.read`. |

### Extensiones por capacidad

| Rol | Permisos adicionales | Total resultante |
|---|---|---:|
| Owner | `operational_evidence.read/review/submit`, `intelligence.evaluations.read/write` | 25 |
| Manager | `operational_evidence.read/submit` | 18 |
| Analyst | `operational_evidence.read`, `intelligence.evaluations.read` | 8 |
| Employee | Ninguno por defecto | 3 |

Reglas:
- `users.manage` administra miembros de la organización y no concede administración global de Auth ni privilegios Super Admin.
- Super Admin se determina únicamente por el perfil global y mantiene una ruta de administración de plataforma separada.
- Analyst es de solo lectura: no recibe `intelligence.evaluations.write`.
- Manager no recibe `operational_evidence.review` ni permisos de administración de organización/usuarios.
- Employee conserva solo sus tres permisos operativos básicos.
- Los cinco permisos de extensión deben seguir sujetos a permisos de módulo y alcance de sucursal cuando el módulo se habilite.

### Cambios preparados en esta rama

- `supabase/migrations/20261214195500_pri_canonical_role_permission_matrix.sql`: actualiza el trigger de roles predeterminados. No reescribe asignaciones existentes ni se ha aplicado a producción.
- `supabase/migrations/20261214195600_pri_organization_scoped_role_identity.sql`: separa identidad global y rol por organización; cambia la autorización de administración de usuarios a `users.manage`; mantiene el perfil global bootstrap como `employee` en invitaciones; permite roles distintos por organización.
- `tests/database/003_role_permissions.sql`: verifica los conteos core 20/16/6/3, extensiones y que los perfiles de prueba se comporten como el bootstrap Auth real.
- `tests/database/59_organization_scoped_role_identity.sql`: pruebas de contrato para que los roles por organización no se escriban en `profiles.role`.

### Riesgo y validación antes de fusionar

La base de producción sigue teniendo cero organizaciones, por lo que no se han reescrito asignaciones existentes. Las migraciones solo están preparadas en la rama y no se han aplicado. Antes de fusionar deben ejecutarse pgTAP/CI y revisar junto con PR #311, porque ambos trabajos tocan el flujo de invitaciones. La prueba de contrato no sustituye pruebas conductuales de invitación, cambio de rol y aislamiento entre organizaciones.


## Edición atómica de rol y sucursales

Se añadió `pri_update_org_member_access_atomic` para que el cambio de nombre, rol organizacional y sucursales ocurra en una sola transacción:
- El rol global del perfil no cambia.
- Un rol operativo (Manager, Analyst o Employee) requiere al menos una sucursal activa de la organización.
- Owner no recibe asignaciones individuales: tiene alcance sobre todas las sucursales.
- Al cambiar de Owner a un rol operativo, la operación exige seleccionar sucursales.
- Solo se reemplazan los accesos de sucursales de la organización editada; los accesos de otros tenants se conservan.
- Manager no puede ejecutar la operación; solo Owner autorizado o Super Admin.
- La RPC queda reservada a `service_role`; la Edge Function la invoca tras validar la sesión y autorización.
- El antiguo action `update_role` se rechaza para impedir cambios de rol sin alcance de sucursal. La interfaz utiliza el formulario combinado de edición.

El test `60_atomic_member_role_and_branch_access.sql` contiene 12 assertions sobre atomicidad, permisos, perfil global, reemplazo de sucursales, aislamiento entre organizaciones y rechazo de roles operativos sin sucursales.
