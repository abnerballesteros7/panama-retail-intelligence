# PRI — Auditoría de preparación y validación de base de datos (01-DIC-2026)

**Rama:** `stage6/database-testing-readiness-audit`  
**Pull request:** [#45](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/45) — fusionada el 01-DIC-2026 (commit `b2f4334b78ba60cd3f5f78bf5f605bd514e9b290`).  
**Evidencia principal:** [GitHub Actions #286 (reintento, intento 2)](https://github.com/abnerballesteros7/panama-retail-intelligence/actions/runs/46583903052)  
**Commit validado:** `d117b19f19f300f6f83fa61232065f9feeb3d73a`  
**Entorno:** PostgreSQL 17.12 + pgTAP aislado en Docker/GitHub Actions.  
**Producción Supabase:** sin cambios; ninguna migración de esta etapa se ha aplicado allí.

## Estado de cierre

**Etapa 6 — alcance automatizable: CERRADO.** El PR #45 fue fusionado el 01-DIC-2026 después de validar el commit y la suite completa en CI. La aceptación en un proyecto Supabase staging real no formó parte del cierre automatizable y permanece como requisito de aceptación previo a producción comercial. No se aplicaron las migraciones de esta etapa a Supabase de producción.

## 1. Resultado ejecutivo

CI #286 terminó con `success` en el intento 2 y validó el commit indicado:

- 19 tablas públicas.
- 61 políticas RLS.
- 19 triggers no internos.
- **159/159 comprobaciones pgTAP PASS**.
- **192 pruebas Python y 28 subpruebas PASS**.
- Construcción de la imagen Docker de producción: PASS.
- Construcción, inicio, inicialización y diagnóstico de PostgreSQL 17/pgTAP: PASS.
- Limpieza del contenedor de pruebas: PASS.

Desglose pgTAP:

| Suite | Cobertura | Resultado |
|---|---|---:|
| `001_schema_smoke.sql` | Inventario, RLS, funciones, search_path, ACL actuales y privilegios predeterminados | 28/28 |
| `002_multi_tenant_isolation.sql` | Aislamiento entre organizaciones y Owners | 12/12 |
| `003_role_permissions.sql` | Matriz Owner, Manager, Analyst y Employee | 14/14 |
| `004_table_level_security.sql` | Seguridad operativa por tabla, inventario, precios, importaciones, auditoría y solicitudes | 58/58 |
| `005_sales_import_integrity.sql` | Importación POS, idempotencia, líneas, totales, descuentos, permisos y ventas diarias | 24/24 |
| `006_owner_organization_boundaries.sql` | Límites Owner/Super Admin, sucursales y roles personalizados | 23/23 |
| **Total** | | **159/159** |

Esta evidencia valida los casos automatizados cubiertos. No equivale a probar todas las combinaciones CRUD de las 19 tablas ni sustituye la aceptación funcional con cuentas reales en staging.

## 2. Inventario del esquema

El diagnóstico del contenedor encontró 19 tablas públicas, 61 políticas y 19 triggers no internos. Las 19 tablas tienen RLS habilitado.

| Tabla | Políticas | Observación |
|---|---:|---|
| `Supermarkets` | 4 | Sucursales |
| `audit_logs` | 1 | Lectura Super Admin |
| `csv_imports` | 3 | Importaciones |
| `daily_sales` | 4 | Ventas diarias |
| `inventory` | 4 | Existencias |
| `inventory_movements` | 2 | Ledger append-only |
| `organization_members` | 4 | Membresías |
| `organizations` | 4 | Organizaciones |
| `permissions` | 1 | Catálogo de permisos |
| `pri_ai_settings` | 2 | Configuración global |
| `price_history` | 4 | Historial de precios |
| `products` | 4 | Productos |
| `profiles` | 3 | Perfiles |
| `role_permissions` | 3 | Permisos por rol |
| `roles` | 4 | Roles organizacionales |
| `sale_items` | 4 | Líneas de tickets |
| `sales` | 4 | Tickets |
| `user_access_requests` | 2 | Solicitudes de acceso |
| `user_supermarket_access` | 4 | Accesos a sucursales |
| **Total** | **61** | **19 tablas** |

Las políticas están dirigidas a `authenticated`. La inspección del snapshot no encontró grants de tabla para `anon`; los permisos SQL de `authenticated` son específicos por tabla y RLS determina qué filas y operaciones están autorizadas. `service_role` conserva privilegios de servidor y no se usa como evidencia de aislamiento RLS.

## 3. Funciones privilegiadas, grants y RLS

### Funciones

La inspección del snapshot identificó 22 funciones; 17 están declaradas `SECURITY DEFINER`. Las 17 tienen `search_path` explícito (vacío o `pg_catalog`) y sus referencias a objetos de aplicación están calificadas por esquema.

Se verificaron las funciones de autorización `private.*`, auditoría, validación tenant, activación automática de RLS y la RPC de importación de tickets. La RPC `pri_import_sale_with_items` es invoker (no SECURITY DEFINER) y comprueba identidad, acceso a sucursal, permiso `sales.create`, pertenencia de productos a la sucursal e idempotencia del ticket.

### Endurecimiento aplicado en la rama

- `20261202001141_harden_public_function_default_privileges.sql`: revoca EXECUTE predeterminado para `PUBLIC` en funciones futuras creadas por `postgres`, y para `anon`/`authenticated` en `public` y `private`. No modifica los privilegios predeterminados de `supabase_admin`, que siguen pendientes.
- La misma migración retira EXECUTE directo de `anon` y `authenticated` en `set_pri_ai_settings_updated_at()` y `sync_organization_member_role()`, que son helpers invocados por triggers.
- `20261202001153_revoke_anon_sequence_privileges.sql`: revoca privilegios actuales de secuencias públicas para `PUBLIC` y `anon`, y evita que se concedan por defecto en secuencias futuras creadas por `postgres`. No modifica los valores predeterminados de `supabase_admin`.
- `20261202001156_harden_public_table_default_privileges.sql`: revoca privilegios predeterminados sobre tablas futuras para `PUBLIC`, `anon` y `authenticated`, globalmente y en `public`/`private`, para objetos creados por `postgres`. No modifica los grants de tablas existentes ni los valores predeterminados de `supabase_admin`.
- pgTAP comprueba los permisos de las dos funciones auxiliares, los RPC de invitaciones, los privilegios predeterminados de funciones/tablas, el acceso actual de `anon` a tablas y su acceso actual/futuro a secuencias.

Las políticas RLS revisadas aplican controles de organización/sucursal y permisos. Las operaciones globales sobre perfiles, membresías, asignaciones de sucursal y configuración de plataforma están reservadas al Super Admin; los Owners no crean ni administran cuentas de usuario. Los Owners pueden gestionar únicamente su organización, sucursales y roles personalizados conforme a sus permisos.

**Límite:** el inventario estático y las pruebas cubiertas no equivalen a una auditoría externa ni a una verificación en vivo de todos los ACL/owners de un proyecto Supabase. La aceptación de staging sigue pendiente.

## 4. Autenticación, cliente privilegiado y secretos

Revisión estática de los archivos de aplicación:

- `src/auth.py` autentica con Supabase Auth, carga el perfil desde la base, valida que esté activo y que el rol sea permitido.
- Para usuarios no Super Admin, valida membresía activa, organización activa y acceso a una sucursal activa; rechaza la sesión si los roles del perfil y membresía no coinciden.
- `validate_session()` vuelve a consultar el usuario autenticado y revalida el perfil/autorización en cada ejecución protegida de Streamlit. Ante error invalida la sesión local.
- `dashboard.py` ejecuta la validación antes de enrutar; el Centro de Control y el cliente administrativo se usan desde la ruta Super Admin.
- `src/supabase_client.py` lee credenciales desde `st.secrets`; el cliente administrativo usa `SUPABASE_SERVICE_ROLE_KEY` en el servidor.
- `docker/entrypoint.py` toma secretos del entorno de ejecución, crea `secrets.toml` con permisos restrictivos y no los incorpora a la imagen.
- `.gitignore` y `.dockerignore` excluyen archivos de secretos.

La inspección de código no verifica los valores reales ni los permisos del entorno de despliegue. No se copiaron, solicitaron ni imprimieron credenciales.

**Aviso histórico que requiere reconfirmación:** la revisión de seguridad del 30-NOV-2026 registró `Leaked Password Protection Disabled` en Supabase Auth. Debe revisarse nuevamente en el entorno de staging y habilitarse si está disponible en el plan/configuración; si no, documentar el riesgo residual antes de producción.

## 5. Invitaciones y solicitudes de acceso

El flujo de invitaciones es distribuido entre PostgreSQL y Supabase Auth; no existe una transacción única que abarque el envío del correo y las escrituras en ambos servicios.

- `claim_user_access_request(bigint)` reserva atómicamente una solicitud mediante transición `pending → processing`.
- `reopen_user_access_request_if_no_auth_user(bigint)` bloquea la fila y solo devuelve `processing → pending` si no existe una cuenta Auth con ese correo.
- Ambos RPC son `SECURITY DEFINER`, fijan `search_path = ''`, leen el claim de rol con `auth.jwt()` y conceden EXECUTE exclusivamente a `service_role`.
- El fixture de CI simula `auth.jwt()` leyendo el objeto JSON de `request.jwt.claims`; no usa la función obsoleta `auth.role()`.
- La aplicación evita reclamaciones duplicadas, no reenvía automáticamente invitaciones con resultado ambiguo y deja los casos inciertos para conciliación manual.
- Si se conoce la cuenta Auth y falla una escritura posterior, intenta compensar eliminando accesos, membresía, perfil y usuario. Si la compensación queda incompleta, informa qué recursos requieren revisión.

**Límite:** la recuperación conservadora reduce el riesgo de invitaciones duplicadas, pero no hace atómica la operación entre PostgreSQL, Auth y correo. Los fixtures de `auth.users` y helpers Auth son simulaciones locales; falta probar el flujo real de correo/invitación en staging.

## 6. Reconstrucción y snapshot

El snapshot base está en `tests/database/schema.sql`. El Dockerfile `tests/database/Dockerfile` construye PostgreSQL 17.12 + pgTAP y aplica en orden:

1. `00-test-roles.sql`: roles mínimos, esquema `auth`, tabla simulada `auth.users`, `auth.uid()` y `auth.jwt()`.
2. `schema.sql`: estructura, funciones, triggers, políticas, constraints y ACL del snapshot.
3. `20-permissions-seed.sql`: catálogo de 20 permisos.
4. Las cinco migraciones versionadas de esta etapa: privilegios predeterminados de funciones, reserva atómica, recuperación conservadora, revocación de secuencias y endurecimiento de privilegios predeterminados de tablas.

### Procedimiento de regeneración que debe usarse

La regeneración queda condicionada a disponer de un proyecto Supabase de staging aislado, nunca producción:

1. Confirmar que el origen de staging representa el esquema base esperado antes de aplicar las migraciones nuevas de Stage 6.
2. Mantener la cadena de conexión de staging en una variable local/segura (`PRI_STAGING_DB_URL`); no escribirla en comandos guardados, logs ni archivos versionados.
3. Usar Supabase CLI `db dump` con `--db-url`, salida a `tests/database/schema.sql` y alcance explícito de esquemas `public,private`. Consultar primero `supabase db dump --help` para confirmar los flags de la versión instalada. No usar `supabase link` hacia producción.
4. Revisar el diff del snapshot: solo DDL/ACL, sin datos de clientes, usuarios Auth, contraseñas, tokens ni secretos.
5. Reconstruir la imagen Docker de pruebas y ejecutar las seis suites pgTAP; aceptar el snapshot solo con CI verde y revisión del diff.
6. Registrar fecha, origen (staging), versión PostgreSQL/CLI, commit y resultado CI.

**Estado del procedimiento:** documentado como protocolo seguro, pero todavía no ejecutado de extremo a extremo porque no hay evidencia de un proyecto de staging aislado disponible. No se ejecutó `db reset` contra una base remota. La documentación de Supabase advierte que `db reset --db-url` elimina objetos de usuario en la base objetivo; no debe usarse en este flujo.

## 7. Evidencia CI

### CI #286 y #287 — validación final del commit actual

- [#286 — push, intento 2](https://github.com/abnerballesteros7/panama-retail-intelligence/actions/runs/46583903052): `success`. El primer intento tuvo una terminación inesperada de conexión PostgreSQL durante la suite de esquema; el reintento completo pasó sin cambios de código.
- [#287 — pull request](https://github.com/abnerballesteros7/panama-retail-intelligence/actions/runs/46583909738): `success`.
- Commit: `d117b19f19f300f6f83fa61232065f9feeb3d73a`.
- Python: 192 pruebas y 28 subpruebas en ambas ejecuciones.
- pgTAP: 28 + 12 + 14 + 58 + 24 + 23 = 159 comprobaciones aprobadas en ambas ejecuciones.
- Docker de producción: PASS en ambas ejecuciones.
- PostgreSQL 17.12/pgTAP: build, inicio, inicialización, diagnóstico y seis suites PASS.
- Limpieza del contenedor: PASS.

## 8. Alcance cerrado y seguimiento post-cierre

- [x] Reconstrucción PostgreSQL 17.12 en CI aislado.
- [x] Diagnóstico de 19 tablas, 61 políticas RLS y 19 triggers.
- [x] Seis suites pgTAP: 159/159 en CI #286/#287.
- [x] Python: 192 pruebas y 28 subpruebas en CI #286/#287.
- [x] Construcción de las imágenes Docker de producción y pruebas.
- [x] Migraciones de privilegios predeterminados de funciones y tablas, validadas en CI.
- [x] Revocación de acceso de `PUBLIC`/`anon` a secuencias y eliminación de privilegios predeterminados de tablas para `PUBLIC`, `anon` y `authenticated`, validadas en CI.
- [x] Reserva atómica y recuperación conservadora de solicitudes, validadas en CI aislado.
- [x] Revisión estática inicial de 22 funciones y 61 políticas RLS.
- [x] Revisión estática de autenticación, cliente privilegiado y manejo de secretos.
- [x] Protocolo seguro de regeneración del snapshot documentado.
- [ ] Ejecutar regeneración/revisión del snapshot desde staging aislado.
- [ ] Aceptación funcional con cuentas de prueba: Super Admin, Owner, Manager, Analyst y Employee.
- [ ] Probar organizaciones/sucursales, ventas, inventario, precios e importaciones en staging.
- [ ] Probar invitaciones por correo, activación y recuperación con Supabase Auth real.
- [ ] Reconfirmar Leaked Password Protection y configuración de Auth en staging.
- [ ] Revisar ACL efectivos/owners y drift en el proyecto de staging.
- [x] Cierre del alcance automatizable documentado y PR #45 fusionado.

Los siguientes puntos son **seguimiento post-cierre** para aceptación previa a producción, no bloquean el cierre del alcance automatizable de Stage 6:

## 9. Límites y estado operativo

- Las migraciones nuevas se probaron únicamente en PostgreSQL aislado de CI.
- No se aplicó ninguna migración de Stage 6 a Supabase de producción.
- No se usó producción para pruebas ni para regenerar el snapshot.
- La simulación local de Auth no sustituye una prueba de staging.
- 159/159 no significa CRUD exhaustivo en todas las tablas ni certificación de seguridad.
- PR #45 fue fusionado el 01-DIC-2026. El cierre corresponde exclusivamente al alcance automatizable validado en CI; no certifica aceptación de Supabase staging ni preparación para producción.



## 11. Reconciliación del historial de migraciones remoto (02-DIC-2026)

Se comparó el historial real de `supabase_migrations.schema_migrations` del proyecto conectado con los 19 archivos versionados en `migrations/`. Se encontraron 12 archivos cuyo prefijo de versión no coincidía con la versión registrada remotamente.

- Los 12 nombres de archivo se alinearon con la versión exacta registrada por Supabase.
- En 7 migraciones, el SQL del archivo ya coincidía exactamente con el SQL almacenado en el historial; se conservó su contenido y se corrigió únicamente el prefijo de versión.
- En 5 migraciones, el archivo contenía SQL adicional que no aparece en el historial remoto. Se restauró el archivo al SQL efectivamente registrado, para que el repositorio no afirme que se aplicaron sentencias que no se ejecutaron.
- Se actualizaron las referencias del Dockerfile de pruebas y de esta documentación.
- Esta reconciliación es documental/de repositorio: no ejecuta SQL, no altera el esquema remoto y no aplica migraciones.

**Riesgo residual confirmado:** los privilegios predeterminados de objetos propiedad de `supabase_admin` en `public` siguen concediendo privilegios amplios a `anon`, `authenticated` y `service_role` según el tipo de objeto. El rol de migración conectado es `postgres`, no es miembro de `supabase_admin` y no puede cambiar esos valores predeterminados. No se deben crear objetos de aplicación bajo `supabase_admin`; las migraciones de aplicación deben ejecutarse con el propietario previsto y verificar owner/ACL de cada objeto. La corrección de esos defaults requiere un mecanismo soportado por Supabase o intervención del proveedor; no se intentará forzarla desde producción.

## 10. Referencias

- [GitHub Actions — CI #286, intento 2](https://github.com/abnerballesteros7/panama-retail-intelligence/actions/runs/46583903052)
- [Pull request #45](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/45)
- [Supabase CLI — db dump](https://supabase.com/docs/reference/cli/supabase-db-dump)
- [Supabase — Database migrations](https://supabase.com/docs/guides/local-development/database-migrations)
- [Supabase — Row Level Security](https://supabase.com/docs/guides/database/postgres/row-level-security)

---

**Conclusión:** el alcance automatizable de Stage 6 queda completado y validado en CI aislado: 159/159 comprobaciones pgTAP y 192 pruebas Python más 28 subpruebas, con CI de push y pull request exitosos para el mismo commit. La aceptación de Supabase real queda expresamente diferida porque no se creó staging: antes de producción comercial aún deben realizarse las pruebas funcionales de Auth/roles, comprobar ACL efectivos y protección de contraseñas filtradas, y regenerar/verificar el snapshot desde un entorno aislado. Ninguna migración de esta etapa se aplicó a Supabase de producción. PR #45 fue fusionado el 01-DIC-2026; la aceptación real en staging sigue pendiente y debe completarse antes de producción comercial.
