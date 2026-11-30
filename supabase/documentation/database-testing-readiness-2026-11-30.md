# PRI — Auditoría de preparación para pruebas de base de datos (30-NOV-2026)

**Rama de auditoría:** `stage6/database-testing-readiness-audit`  
**Alcance:** inspección de GitHub y consultas de solo lectura al proyecto Supabase conectado.  
**Cambios en Supabase:** ninguno. No se instaló pgTAP ni se ejecutó DDL o DML.

## 1. Resultado ejecutivo

La base conectada tiene **19 tablas públicas**, todas con RLS habilitado, y **61 políticas RLS**. El rol `anon` no tiene grants directos sobre las tablas públicas inspeccionadas.

La automatización existente es una suite offline de Python más una construcción Docker. No ejecuta pruebas SQL, no levanta una base local de Supabase y no ejecuta pgTAP.

La matriz documentada de **46/46 comprobaciones** de la Etapa 3 fue una validación transaccional ejecutada directamente en Supabase y revertida con `ROLLBACK`. La evidencia documentada cubre lectura por rol, bloqueos de escritura para Employee/Analyst, actualizaciones permitidas para Manager y aislamiento cross-tenant. No debe confundirse con una suite CRUD automatizada completa ni con cobertura de INSERT/UPDATE/DELETE para todas las tablas.

## 2. Inventario actual del esquema público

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
| `user_access_requests` | 2 | SELECT/INSERT por Owner |
| `user_supermarket_access` | 4 | Asignaciones de sucursal |
| **Total** | **61** | **19 tablas** |

Todas las 19 tablas tienen RLS habilitado. Ninguna tiene `FORCE ROW LEVEL SECURITY`. Esto se registra como estado observado; la suite debe probar las solicitudes bajo los roles reales de la aplicación y no asumir que habilitar RLS por sí solo demuestra aislamiento.

Las dos tablas que explican la diferencia con los documentos antiguos son:

- `inventory_movements`, incorporada por `20261130065412_inventory_movement_ledger`.
- `user_access_requests`, incorporada por `20261130071644_owner_user_access_requests`.

Los documentos anteriores que reportan 17 tablas y 59 políticas necesitan actualizarse cuando exista una base de pruebas reproducible y se cierre la auditoría automatizada.

## 3. Migraciones y reproducibilidad

Supabase reporta estas ocho migraciones aplicadas:

1. `20261128043238_pri_ai_global_model_settings`
2. `20261130031007_move_pri_rls_helpers_to_private_schema`
3. `20261130040333_owner_org_branch_permissions`
4. `20261130041005_rls_policy_performance`
5. `20261130055311_csv_import_file_idempotency`
6. `20261130060454_atomic_individual_sales_import`
7. `20261130065412_inventory_movement_ledger`
8. `20261130071644_owner_user_access_requests`

El repositorio conserva esas migraciones incrementales bajo `migrations/`. La inspección no encontró `supabase/config.toml` ni un directorio `supabase/migrations/`. Tampoco se encontró en el repositorio una migración base que cree desde cero las tablas principales (`organizations`, `profiles`, `products`, `sales`, etc.).

**Bloqueo técnico:** no es correcto agregar simplemente `supabase test db` a CI y asumir que funcionará. La base local necesita un esquema inicial reproducible. Las ocho migraciones incrementales presuponen objetos preexistentes y no reconstruyen por sí solas la base completa desde cero.

No se debe copiar el esquema actual completo como una migración inicial y después volver a ejecutar sobre él las ocho migraciones incrementales: eso duplicaría cambios y produciría conflictos. Primero hay que definir una estrategia de snapshot/base de pruebas que preserve la historia de migraciones ya aplicada en producción.

## 4. Automatización existente

Workflow inspeccionado: `.github/workflows/pri-ai-security-tests.yml`.

Actualmente ejecuta:

1. Checkout.
2. Python 3.12.
3. Instalación de `requirements.txt` y pytest.
4. `python -m pytest -q`.
5. `docker build --tag pri:ci .`.

No instala Supabase CLI, no ejecuta `supabase start`, no ejecuta `supabase test db` y no usa pgTAP.

**Corrección incorporada en esta rama de auditoría:** el filtro de rutas del evento `push` ahora incluye `migrations/**` y `supabase/**`, por lo que los cambios de esquema y configuración también disparan las comprobaciones offline existentes. Este ajuste corrige la omisión de activación, pero **no agrega todavía pruebas SQL ni pgTAP**.

### Alcance de pruebas Python revisado

- `tests/test_inventory.py`: validaciones de payload y aritmética de movimientos; no consulta PostgreSQL.
- `tests/test_user_access_requests.py`: validación de correo, roles y filtros de ámbito con datos en memoria; no consulta RLS.
- `tests/test_auth_session.py`: sesión y autorización de aplicación con clientes Supabase simulados.
- `tests/test_pri_ai_*.py` y otros módulos: pruebas offline de componentes de aplicación.

Estas pruebas son útiles y deben conservarse. No sustituyen pruebas RLS ejecutadas en PostgreSQL.

## 5. Estado de extensiones y seguridad observado

- pgTAP aparece disponible en el catálogo de extensiones, pero no está instalado en la base conectada.
- No se instaló pgTAP en producción.
- No hay grants directos de tablas públicas para `anon`.
- Las 19 tablas tienen RLS habilitado.
- Se observaron 61 políticas públicas.
- Las funciones `SECURITY DEFINER` inspeccionadas no conceden `EXECUTE` a `anon`; los helpers de autorización están en `private` y usan `search_path = ''`.

La ausencia de `FORCE ROW LEVEL SECURITY` no se trata automáticamente como vulnerabilidad: las pruebas deben ejecutar las consultas como `anon` y `authenticated`, nunca como propietario de las tablas o `service_role` cuando se pretenda validar RLS.

## 6. Diseño de pruebas requerido

La futura suite pgTAP debe comprobar, por tabla y según su contrato:

1. Existencia de tabla, RLS, políticas y grants esperados.
2. Lectura propia, lectura de la misma organización y denegación cross-tenant.
3. INSERT permitido y denegado, incluyendo intentos de falsificar tenant, usuario o estado.
4. UPDATE permitido y denegado, incluyendo intentos de mover una fila a otro tenant.
5. DELETE permitido y denegado; las tablas append-only o administrativas deben probar explícitamente el rechazo.
6. Integridad referencial tenant entre sucursal, producto, venta y líneas.
7. Restricciones especiales:
   - `audit_logs`: lectura solo Super Admin; escritura por trigger privilegiado.
   - `inventory_movements`: solo SELECT/INSERT para authenticated; no UPDATE/DELETE directos.
   - `user_access_requests`: solo SELECT/INSERT para authenticated; trigger fuerza solicitante/estado y valida organización, sucursal y rol.
   - `pri_ai_settings`: lectura autorizada y UPDATE reservado a Super Admin.
   - `profiles`, `organization_members` y `user_supermarket_access`: administración de cuentas reservada al Super Admin.
8. Matriz de roles Owner, Manager, Analyst y Employee.
9. Contexto anónimo sin grants de tabla.
10. Fixtures dentro de transacciones revertidas, sin datos persistentes de prueba.

No se debe asumir que todas las tablas necesitan CRUD completo. Las expectativas deben derivarse de sus grants, políticas, triggers y contrato funcional actual.

## 7. Próximos pasos seguros

1. Obtener un snapshot reproducible del esquema actual sin datos de clientes y diseñar cómo cargarlo en el entorno local de pruebas sin reejecutar migraciones históricas.
2. Añadir configuración local Supabase y pruebas pgTAP contra ese esquema aislado.
3. Ejecutar las pruebas localmente con Supabase CLI y verificar que cada archivo revierte sus fixtures.
4. Integrar Supabase CLI y pgTAP en GitHub Actions; la activación por cambios en `migrations/**` y `supabase/**` ya quedó corregida en esta rama, pero falta incorporar la ejecución de pruebas SQL.
5. Mantener separadas las pruebas offline Python, las pruebas SQL locales y la aceptación manual con cuentas reales de prueba.
6. Actualizar los documentos de seguridad y cierre con los resultados verificables.

## 8. Referencias

- [Supabase — Testing and linting](https://supabase.com/docs/guides/local-development/cli/testing-and-linting)
- [Supabase — Testing overview](https://supabase.com/docs/guides/local-development/testing/overview)
- [Supabase — pgTAP](https://supabase.com/docs/guides/database/extensions/pgtap)
- [Supabase — CLI supabase test db](https://supabase.com/docs/reference/cli/supabase-test-db)

---

**Conclusión:** PRI ya tiene una base RLS activa y pruebas transaccionales manuales importantes. El siguiente trabajo no es instalar pgTAP en producción: es hacer reproducible el esquema para que la suite SQL corra de forma aislada y automática sin poner en riesgo los datos de clientes.
