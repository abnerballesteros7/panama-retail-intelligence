# PRI — Cierre de Etapa 3: Base de datos y seguridad

**Fecha de validación:** 30 de noviembre de 2026  
**Proyecto Supabase:** `zirernbajgmoqhusnccw`  
**PostgreSQL:** 17.12  
**Estado:** Base de seguridad validada; cierre de etapa técnica.

## 1. Alcance de esta etapa

La Etapa 3 establece las garantías fundamentales de base de datos y aislamiento multiempresa de PRI:

- Row Level Security (RLS) en las tablas expuestas.
- Privilegios SQL mínimos para solicitudes anónimas y usuarios autenticados.
- Autorización por organización, sucursal, rol y permiso.
- Integridad referencial para impedir relaciones entre tenants.
- Funciones privilegiadas aisladas y con configuración segura.
- Auditoría de operaciones comerciales.
- Pruebas reales de aislamiento y matriz de permisos.

Este cierre valida la base de seguridad de la plataforma. No equivale a una certificación externa ni a una autorización para abrir producción sin las pruebas previas al lanzamiento descritas al final.

## 2. Estado de la base de datos

- Proyecto Supabase en estado `ACTIVE_HEALTHY`.
- PostgreSQL 17.12.
- 17 tablas base en `public`; las 17 tienen RLS habilitado.
- El rol `anon` no tiene privilegios de tabla sobre los objetos de aplicación revisados.
- Las políticas RLS están dirigidas a `authenticated` y aplican autorización por tenant y permiso.
- Las funciones de autorización `private.*` con `SECURITY DEFINER` usan `search_path = ''` y no conceden ejecución a `anon`.
- Las claves foráneas compuestas de ventas, partidas, productos, inventario, ventas diarias e historial de precios refuerzan la integridad entre sucursal y producto/venta.
- Las políticas de perfiles, membresías y asignaciones de sucursales reservan la administración de cuentas al Super Admin. Los Owners no invitan ni administran cuentas de usuario.

## 3. Migraciones aplicadas y sincronizadas

Las cuatro versiones registradas en Supabase coinciden con los archivos versionados en el repositorio:

1. `20261128043238_pri_ai_global_model_settings`
2. `20261130031007_move_pri_rls_helpers_to_private_schema`
3. `20261130040333_owner_org_branch_permissions`
4. `20261130041005_rls_policy_performance`

No se reaplicaron migraciones durante esta revisión.

## 4. Validación de aislamiento multiempresa

La revisión documentada con dos Owners de organizaciones distintas confirmó:

- Cada Owner solo puede leer los registros de su tenant.
- Las actualizaciones afectan sus propios registros y no los de la otra organización.
- Los INSERT cross-tenant en las siete tablas comerciales probadas son rechazados.
- Owner A puede crear sucursales en su organización, pero no en la organización ajena.
- Los Owners no pueden modificar perfiles o membresías ajenas ni realizar eliminaciones físicas reservadas al Super Admin.
- Las pruebas anteriores utilizaron fixtures dentro de transacciones con `ROLLBACK`.

## 5. Matriz RLS adicional por rol — 30 de noviembre

Se ejecutó una prueba transaccional directamente contra Supabase con los roles Manager, Analyst y Employee. Se usó una identidad de prueba existente, cambiando temporalmente su asignación de rol y restaurándola mediante `ROLLBACK`. No se crearon usuarios ni se dejaron cambios persistentes.

**Resultado: 46 de 46 comprobaciones aprobadas.**

| Rol | Lectura en su sucursal | Escritura | Comprobación cross-tenant |
|---|---|---|---|
| Employee | Productos, ventas, partidas, ventas diarias e inventario | Bloqueada | Productos y ventas de otro tenant no visibles |
| Analyst | Las siete tablas comerciales probadas | Bloqueada | Productos y ventas de otro tenant no visibles |
| Manager | Las siete tablas comerciales probadas | Actualización permitida en las siete | Productos y ventas de otro tenant no visibles |

Comprobaciones adicionales:

- Los tres roles pudieron acceder a la sucursal asignada durante la prueba.
- Ninguno pudo leer los productos ni las ventas de la otra sucursal.
- Los intentos de actualización sobre productos de otro tenant afectaron cero filas.
- Employee y Analyst no pudieron actualizar sus registros.
- Manager pudo actualizar sus propios registros en productos, ventas, partidas, ventas diarias, inventario, precios e importaciones.

### Verificación de reversión

Después de finalizar las pruebas se consultó nuevamente la base de datos:

- El perfil de prueba conservó su rol original `owner`.
- La membresía conservó su rol original `owner`.
- No quedó ninguna asignación temporal de acceso.
- No quedó ninguno de los registros de prueba en las siete tablas.

## 6. Auditoría

Los triggers de auditoría están activos en estas siete tablas comerciales:

- `products`
- `sales`
- `sale_items`
- `daily_sales`
- `inventory`
- `price_history`
- `csv_imports`

La tabla `audit_logs` solo permite lectura al Super Admin y las escrituras de los eventos se realizan mediante la función de trigger privilegiada.

**Alcance conocido:** esta auditoría automática no cubre todavía todas las operaciones administrativas de organizaciones, perfiles, membresías, roles y asignaciones de sucursales. La ampliación de esos eventos queda identificada como mejora de trazabilidad antes de una operación comercial de mayor escala.

## 7. Asesores de Supabase

### Seguridad

Un único aviso:

- **Leaked Password Protection Disabled.** La comprobación de contraseñas comprometidas no está habilitada por la limitación del plan/configuración actual de Supabase Auth. Está documentada como pendiente de habilitar cuando el plan lo permita.

No se encontraron otros avisos en el asesor de seguridad durante esta revisión.

### Rendimiento

- Una clave foránea sin índice en `pri_ai_settings.updated_by`. La tabla es una configuración singleton; añadir un índice de bajo valor no se considera necesario en esta etapa.
- Ocho índices aparecen como no utilizados. Las tablas operativas están vacías o tienen poco tráfico en este entorno; no se eliminan índices previstos para las operaciones comerciales.

### Salud

El asesor de salud no devolvió hallazgos.

## 8. Automatización y CI

El workflow **PRI AI Security Tests** ejecutó `python -m unittest discover -s tests -v` y terminó en SUCCESS en el run #90:

- Run: [46357564433](https://github.com/abnerballesteros7/panama-retail-intelligence/actions/runs/46357564433)
- Job: Offline security tests
- Resultado: SUCCESS

La prueba RLS de 46 comprobaciones fue ejecutada directamente en Supabase en una transacción aislada y revertida. No forma parte todavía del workflow offline.

## 9. Criterio de cierre de Etapa 3

Se considera completada la **base técnica de datos y seguridad** de PRI:

- [x] RLS habilitado en todas las tablas públicas de aplicación.
- [x] Sin privilegios de tabla para `anon`.
- [x] Helpers de autorización aislados en el esquema `private`.
- [x] Permisos por organización, sucursal y rol verificados.
- [x] Aislamiento de dos Owners entre tenants verificado.
- [x] Matriz RLS de Manager, Analyst y Employee validada con 46 comprobaciones.
- [x] Integridad referencial y restricciones tenant verificadas.
- [x] Migraciones de seguridad aplicadas y sincronizadas.
- [x] Avisos de Supabase revisados y limitaciones documentadas.
- [x] Fixtures de prueba revertidos; sin datos temporales persistentes.

## 10. Pendientes que NO deben confundirse con el cierre técnico

Antes de habilitar producción comercial se debe completar:

1. Automatizar con pgTAP o una suite equivalente las pruebas INSERT, UPDATE y DELETE permitidas/denegadas por tabla y rol.
2. Repetir la matriz con cuentas dedicadas reales de Owner, Manager, Analyst y Employee.
3. Ampliar la auditoría automática a las operaciones administrativas sensibles.
4. Repetir los asesores de Supabase después de poblar datos representativos y antes del lanzamiento.
5. Resolver la protección de contraseñas filtradas cuando el plan/configuración de Auth lo permita.
6. Ejecutar una prueba funcional integral de la aplicación con cada rol.

Estos puntos quedan como criterios de preparación para el piloto y el lanzamiento; no se presentan como tareas ya completadas.

---

**Panama Retail Intelligence (PRI)**  
*Registro de cierre técnico de la Etapa 3.*
