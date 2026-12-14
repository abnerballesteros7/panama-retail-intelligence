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
- Reportes, ventas, productos, inventario, precios y análisis/PRI Intelligence de solo lectura.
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
