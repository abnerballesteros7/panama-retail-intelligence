# PRI — Auditoría de preparación y validación automatizada de base de datos (01-DIC-2026)

**Rama:** `stage6/database-testing-readiness-audit`  
**Pull request:** [#45](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/45)  
**Evidencia principal:** [GitHub Actions #208](https://github.com/abnerballesteros7/panama-retail-intelligence/actions/runs/46577970231)  
**Entorno de validación:** PostgreSQL 17.12 aislado en Docker dentro de GitHub Actions.  
**Producción Supabase:** sin cambios durante esta implementación y ejecución de pruebas.

## 1. Resultado ejecutivo

La reconstrucción automatizada del esquema y las suites de seguridad se ejecutaron satisfactoriamente en CI #214. Esta ejecución incorpora el control de concurrencia de solicitudes de acceso y una recuperación conservadora del estado de invitación.

Resultados de CI #214 (commit `04fc6387da58f2572a80cff179b7eb29cf7c225c`):

- 19 tablas públicas, 61 políticas RLS y 19 triggers no internos en el esquema reconstruido.
- Cuatro suites pgTAP: **109/109 comprobaciones PASS**.
- Python: **192 pruebas y 28 subpruebas PASS**.
- Construcción de la imagen Docker de producción: PASS.
- Construcción e inicialización de PostgreSQL 17/pgTAP aislado: PASS.
- Ambas migraciones nuevas de solicitudes de acceso se ejecutaron durante la inicialización aislada.

El resultado valida la reconstrucción automatizada y los comportamientos cubiertos. No equivale a probar todas las operaciones CRUD de las 19 tablas ni sustituye la aceptación funcional con cuentas de prueba en staging.

## 2. Inventario del esquema reconstruido

| Tabla | Políticas RLS | Observación |
|---|---:|---|
| `Supermarkets` | 4 | Gestión de sucursales |
| `audit_logs` | 1 | SELECT restringido |
| `csv_imports` | 3 | SELECT/INSERT/UPDATE |
| `daily_sales` | 4 | CRUD sujeto a permisos |
| `inventory` | 4 | CRUD sujeto a permisos |
| `inventory_movements` | 2 | SELECT/INSERT; ledger append-only |
| `organization_members` | 4 | Membresías |
| `organizations` | 4 | Gestión de organizaciones |
| `permissions` | 1 | Catálogo de permisos |
| `pri_ai_settings` | 2 | SELECT/UPDATE |
| `price_history` | 4 | CRUD sujeto a permisos |
| `products` | 4 | CRUD sujeto a permisos |
| `profiles` | 3 | Perfil y acceso administrativo |
| `role_permissions` | 3 | Asignaciones de permisos |
| `roles` | 4 | Roles organizacionales |
| `sale_items` | 4 | Líneas de tickets |
| `sales` | 4 | Tickets de venta |
| `user_access_requests` | 2 | Solicitudes de acceso |
| `user_supermarket_access` | 4 | Asignaciones de sucursal |
| **Total** | **61** | **19 tablas** |

El diagnóstico de CI consultó los catálogos PostgreSQL directamente. La suite de humo comprobó las 19 tablas con RLS habilitado.

## 3. Estrategia de reconstrucción aislada

Se utiliza `tests/database/schema.sql` como snapshot del esquema para pruebas. El Dockerfile `tests/database/Dockerfile` construye una imagen basada en PostgreSQL 17.12 con pgTAP y `pg_prove`.

La inicialización del contenedor incluye:

1. `00-test-roles.sql`: crea roles mínimos de prueba, esquema `auth`, tabla simulada `auth.users` y simulación local de `auth.uid()`/`auth.role()`.
2. `schema.sql`: restaura esquema, funciones, políticas, triggers, restricciones y permisos.
3. `20-permissions-seed.sql`: carga los 20 permisos oficiales y sincroniza la secuencia.
4. `30-function-default-privileges.sql`: aplica la migración de endurecimiento de privilegios predeterminados.
5. `40-atomic-access-request-claim.sql`: aplica la migración de reserva atómica de solicitudes.
6. `50-safe-access-request-recovery.sql`: aplica la migración de recuperación conservadora.

El entorno es desechable y aislado. Los roles y la tabla `auth.users` son simulaciones de CI; no son un proyecto Supabase real. No se ejecuta DDL ni DML contra Supabase de producción. El snapshot no se combina con las migraciones históricas anteriores: CI aplica explícitamente las migraciones seleccionadas que forman parte de esta validación.

## 4. Suites pgTAP incorporadas

| Archivo | Cobertura | CI #208 |
|---|---|---:|
| `001_schema_smoke.sql` | Inventario, RLS, políticas, triggers, restricciones, helpers, `search_path`, roles y grants de funciones | 25/25 PASS |
| `002_multi_tenant_isolation.sql` | Aislamiento entre organizaciones y Owners | 12/12 PASS |
| `003_role_permissions.sql` | Matriz Owner, Manager, Analyst y Employee | 14/14 PASS |
| `004_table_level_security.sql` | Acceso por tabla, integridad tenant, auditoría, revisión de solicitudes y reserva/recuperación | 58/58 PASS |
| **Total** | | **109/109 PASS** |

Los fixtures se crean dentro de transacciones y cada suite revierte sus datos al terminar.

### Cobertura y límites

Las pruebas incluyen UPDATE/DELETE seleccionados, integridad de líneas de venta, inventario, precios e importaciones, revisión/aprobación/rechazo de solicitudes por Super Admin, auditoría, `search_path` explícito en funciones `SECURITY DEFINER`, roles de prueba sin bypass RLS y privilegios predeterminados seguros.

Las pruebas nuevas comprueban:
- Una solicitud pendiente puede reclamarse una sola vez y pasa a `processing`.
- Una segunda reclamación de la misma solicitud no obtiene la reserva.
- Una solicitud `processing` puede volver a `pending` si no existe una cuenta Auth con ese correo.
- Si existe una cuenta Auth coincidente (comparación sin distinguir mayúsculas), la recuperación no la desbloquea.
- Los RPC de reserva y recuperación no pueden ejecutarse por `anon` ni `authenticated`; solo `service_role` tiene EXECUTE.

No se afirma cobertura exhaustiva de todas las combinaciones CRUD de las 19 tablas ni de todos los escenarios de negocio. Las expectativas de escritura deben derivarse del contrato de cada tabla: por ejemplo, los registros de auditoría y movimientos pueden ser append-only.

## 5. Flujo de aprobación e invitación de usuarios

El flujo de invitaciones es distribuido entre PostgreSQL y Supabase Auth; no existe una transacción única que abarque el envío de correo y las escrituras en ambos servicios. Se incorporó una reserva para impedir que dos revisiones aprueben simultáneamente la misma solicitud:

- `claim_user_access_request(bigint)` cambia atómicamente `pending` a `processing` mediante UPDATE condicionado por el estado actual.
- El RPC es `SECURITY DEFINER`, tiene `search_path = ''`, verifica `auth.role() = service_role` y concede EXECUTE exclusivamente a `service_role`.
- La aprobación crea la invitación, perfil, membresía y acceso a sucursal, y solo después cambia `processing` a `approved`.
- Si falla una operación posterior y se conoce el ID Auth, PRI intenta compensar eliminando accesos, membresía, perfil y usuario Auth. Si la compensación falla, muestra los recursos que requieren revisión manual.
- Si el intento de invitación devuelve un resultado ambiguo (por ejemplo, error de red), la solicitud permanece en `processing` para evitar enviar una segunda invitación a ciegas.
- `reopen_user_access_request_if_no_auth_user(bigint)` bloquea la fila con `FOR UPDATE` y solo la devuelve a `pending` cuando no encuentra una cuenta Auth con ese correo. Si encuentra una cuenta, mantiene el bloqueo para conciliación manual.

**Límite importante:** la verificación de recuperación consulta Auth y PostgreSQL no puede coordinar una transacción distribuida con el proveedor de correo/Auth. La recuperación es conservadora, pero no reemplaza la conciliación manual de resultados ambiguos ni garantiza atomicidad entre el envío del correo y las escrituras de la aplicación. La tabla `auth.users` usada por pgTAP es una simulación local.

## 6. Integración continua y evidencia

Workflow: `.github/workflows/pri-ai-security-tests.yml`.

El pipeline ejecuta Python, construye la imagen de producción, construye la imagen PostgreSQL/pgTAP, inicializa una base aislada, diagnostica el esquema y ejecuta secuencialmente las cuatro suites pgTAP. El contenedor se elimina incluso si una etapa falla.

### CI #214 — evidencia confirmada

- Run: [#208 — PRI Security and Database Tests](https://github.com/abnerballesteros7/panama-retail-intelligence/actions/runs/46577970231)
- Run ID: `46578773668`.
- Commit de la rama: `04fc6387da58f2572a80cff179b7eb29cf7c225c`.
- Resultado global: `success`.
- Job `Python, PostgreSQL and pgTAP`: `success`.
- Python: 192 pruebas y 28 subpruebas aprobadas.
- pgTAP: 25 + 12 + 14 + 58 = 109 comprobaciones aprobadas.
- Imagen Docker de producción: paso aprobado.
- Imagen PostgreSQL/pgTAP, inicio, inicialización y diagnóstico: pasos aprobados.
- Migraciones de privilegios, reserva y recuperación ejecutadas en la base aislada.

Los avisos de deprecación del runner/acciones no cambiaron el resultado del job; quedan como mantenimiento futuro del workflow.

## 7. Revisión estática inicial de funciones privilegiadas

La inspección del snapshot tests/database/schema.sql identificó 22 funciones: 17 están declaradas SECURITY DEFINER. Las 17 tienen un SET search_path explícito (vacío o pg_catalog) y sus referencias a objetos de aplicación están calificadas por esquema. Se revisaron además los cuerpos de las funciones de auditoría, validación tenant y activación automática de RLS.

La migración de endurecimiento elimina EXECUTE directo para anon y authenticated en las dos funciones que solo sirven como helpers de triggers (set_pri_ai_settings_updated_at() y sync_organization_member_role()). CI #214 comprobó esta restricción en pgTAP.

**Alcance pendiente:** esta inspección estática no constituye todavía una auditoría completa de ACL efectivos, ownership, permisos de esquema, todas las políticas RLS ni secretos/configuración de autenticación. Esos puntos siguen abiertos y deben verificarse antes de cerrar la etapa.

## 7. Seguridad y límites del entorno

- La base de pruebas es un contenedor PostgreSQL desechable de CI.
- `anon`, `authenticated` y `service_role` se simulan para probar grants y RLS.
- `auth.uid()` y `auth.role()` son helpers locales de prueba.
- Los fixtures se revierten al terminar cada suite.
- No se instaló pgTAP en Supabase de producción.
- No se ejecutaron migraciones ni cambios de datos en producción.
- `service_role` se usa para simular el canal privilegiado de revisión; no demuestra aislamiento RLS porque es un rol privilegiado.
- La migración de privilegios predeterminados y las dos migraciones de solicitudes están validadas en CI aislado, pero **no se han aplicado a Supabase de producción**.
- El resultado no reemplaza una revisión independiente de políticas, secretos, autenticación ni aceptación con usuarios reales.

## 8. Checklist de cierre de la Etapa 6

- [x] Reconstrucción PostgreSQL 17.12 en CI aislado.
- [x] Diagnóstico de 19 tablas, 61 políticas RLS y 19 triggers.
- [x] Cuatro suites pgTAP: 108/108 comprobaciones en CI #208.
- [x] Python: 192 pruebas y 28 subpruebas en CI #208.
- [x] Construcción Docker de producción y PostgreSQL/pgTAP.
- [x] Migración de privilegios predeterminados ejecutada en CI aislado.
- [x] Reserva atómica `pending → processing` y rechazo de reclamación duplicada probados.
- [x] Recuperación conservadora probada para ausencia/presencia de cuenta Auth simulada.
- [x] Manejo de compensación y reporte de reversión incompleta cubiertos por pruebas Python.
- [ ] Aceptación funcional con cuentas de prueba en staging aislado (Super Admin, Owner, Manager, Analyst y Employee).
- [ ] Pruebas de negocio en staging para organizaciones/sucursales, ventas, inventario, precios e importaciones.
- [ ] Procedimiento reproducible de regeneración, comparación y revisión del snapshot.
- [ ] Revisión final de SECURITY DEFINER, grants, RLS/policies, autenticación, secretos y drift del snapshot.
- [ ] Aceptación documental final de la Etapa 6.
- [ ] Fusión del PR #45, únicamente con autorización expresa.

## 9. Próximos pasos

1. Preparar un staging aislado con cuentas de prueba y ejecutar la matriz funcional por rol, organización y sucursal.
2. Documentar y verificar el procedimiento reproducible para regenerar y revisar `tests/database/schema.sql` ante cambios del esquema.
3. Completar la revisión final de funciones privilegiadas, grants, políticas RLS, autenticación, secretos y diferencias entre snapshot/migraciones.
4. Actualizar la evidencia y checklist después de cada validación.
5. Mantener el PR #45 abierto y en borrador hasta completar la aceptación. Cualquier fusión requiere autorización expresa.

## 10. Referencias

- [GitHub Actions — ejecución #208](https://github.com/abnerballesteros7/panama-retail-intelligence/actions/runs/46577970231)
- [Pull request #45](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/45)
- [Supabase — Testing and linting](https://supabase.com/docs/guides/local-development/cli/testing-and-linting)
- [Supabase — Testing overview](https://supabase.com/docs/guides/local-development/testing/overview)
- [Supabase — pgTAP](https://supabase.com/docs/guides/database/extensions/pgtap)

---

**Conclusión:** CI #208 confirma la reconstrucción aislada, 108/108 comprobaciones pgTAP, 192 pruebas Python y 28 subpruebas, además de las dos migraciones nuevas de reserva y recuperación. La Etapa 6 sigue abierta: faltan staging funcional, procedimiento de snapshot y revisión final de seguridad. Ninguna de las migraciones de esta etapa se ha aplicado a producción y el PR #45 continúa abierto y en borrador.
