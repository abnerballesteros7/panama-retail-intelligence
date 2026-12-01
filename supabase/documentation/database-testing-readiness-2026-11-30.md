# PRI — Auditoría de preparación y validación automatizada de base de datos (01-DIC-2026)

**Rama:** `stage6/database-testing-readiness-audit`  
**Pull request:** [#45](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/45)  
**Entorno de validación:** PostgreSQL 17.12 aislado en Docker dentro de GitHub Actions.  
**Producción Supabase:** sin cambios durante esta implementación y ejecución de pruebas.

## 1. Resultado ejecutivo

La auditoría pasó de identificar un bloqueo de reproducibilidad a disponer de una reconstrucción automatizada y una primera batería pgTAP ejecutada en CI.

La ejecución **GitHub Actions #159** terminó con conclusión `success`. En el contenedor aislado, el paso de diagnóstico confirmó:

- 19 tablas públicas.
- 61 políticas RLS.
- 19 triggers no internos.
- Base de datos: `pri_security_rebuild`.
- Usuario de diagnóstico: `postgres`.

Las cuatro suites pgTAP pasaron: **64/64 comprobaciones**. También finalizaron correctamente la suite Python y la construcción de la imagen Docker de producción.

Este resultado valida la reconstrucción automatizada y los comportamientos cubiertos por las pruebas. No equivale a una auditoría exhaustiva de cada operación CRUD de las 19 tablas ni sustituye la aceptación funcional con cuentas reales de prueba.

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

El paso de diagnóstico de CI consultó los catálogos PostgreSQL directamente y devolvió esos recuentos. La suite de humo además comprobó las 19 tablas con RLS habilitado.

## 3. Estrategia de reconstrucción aislada

Se incorporó `tests/database/schema.sql`, un snapshot del esquema utilizado exclusivamente para las pruebas. El Dockerfile `tests/database/Dockerfile` crea una imagen basada en PostgreSQL 17.12 e instala pgTAP y su adaptador para `pg_prove`.

La inicialización del contenedor se realiza en este orden:

1. `00-test-roles.sql`: crea los roles mínimos de prueba, el esquema `auth`, una tabla `auth.users` y una simulación local de `auth.uid()`.
2. `schema.sql`: restaura el esquema, funciones, políticas, triggers, restricciones y permisos necesarios para las pruebas.
3. `20-permissions-seed.sql`: carga el catálogo oficial de 20 permisos y sincroniza su secuencia.

No se ejecuta DDL ni DML contra Supabase de producción para iniciar la suite. Tampoco se deben reejecutar sobre el snapshot las ocho migraciones incrementales históricas: el snapshot representa el estado de esquema de referencia para esta batería, no una migración base que deba combinarse con esas migraciones.

## 4. Suites pgTAP incorporadas

| Archivo | Cobertura | Resultado CI #159 |
|---|---|---:|
| `001_schema_smoke.sql` | Inventario, RLS, políticas, triggers, restricciones y helpers | 20/20 PASS |
| `002_multi_tenant_isolation.sql` | Aislamiento entre dos organizaciones y sus Owners | 12/12 PASS |
| `003_role_permissions.sql` | Matriz de permisos Owner, Manager, Analyst y Employee | 14/14 PASS |
| `004_table_level_security.sql` | Acceso por tabla, operaciones autorizadas/denegadas, anon, ledger, auditoría y PRI AI settings | 18/18 PASS |
| **Total** | | **64/64 PASS** |

Los fixtures se crean dentro de transacciones y cada archivo termina con `ROLLBACK`, evitando que los datos sintéticos de una suite persistan en la base de pruebas.

### Límites de cobertura actuales

Las 64 comprobaciones cubren estructura, aislamiento multiempresa, permisos por rol y controles seleccionados a nivel de tabla. No afirman probar todas las combinaciones de SELECT/INSERT/UPDATE/DELETE para cada tabla, todos los triggers de negocio ni todas las restricciones de integridad posibles.

La siguiente expansión de cobertura debe priorizar, según el contrato de cada tabla:

- UPDATE y DELETE autorizados y denegados para tablas operativas.
- Falsificación de `supermarket_id`, usuario solicitante y estado.
- Integridad tenant entre sucursales, productos, ventas y líneas.
- Comportamiento de `user_access_requests` y su trigger de validación.
- Restricciones de escritura y lectura de `audit_logs`, `inventory_movements`, `profiles`, `organization_members` y `user_supermarket_access`.

No se debe asumir que todas las tablas necesitan CRUD completo. Las expectativas deben derivarse de sus grants, políticas, triggers y contrato funcional.

## 5. Integración continua

Workflow: `.github/workflows/pri-ai-security-tests.yml`.

El pipeline ahora ejecuta:

1. Checkout y configuración de Python 3.12.
2. Instalación de dependencias y pytest.
3. `python -m pytest -q`.
4. Construcción de la imagen Docker de producción.
5. Construcción de la imagen PostgreSQL/pgTAP de pruebas.
6. Inicio de una base PostgreSQL aislada.
7. Diagnóstico de tablas, políticas, triggers y logs de inicialización.
8. Ejecución secuencial de las cuatro suites pgTAP.
9. Eliminación del contenedor de pruebas incluso si falla una etapa.

Los filtros de `push` incluyen `migrations/**` y `supabase/**`. Los cambios de esquema y configuración relevantes disparan las comprobaciones del workflow.

### Evidencia de CI

- Run: [#159 — PRI Security and Database Tests](https://github.com/abnerballesteros7/panama-retail-intelligence/actions/runs/46569004921)
- Resultado: `success`.
- Diagnóstico: 19 tablas, 61 políticas, 19 triggers.
- pgTAP: cuatro archivos aprobados, 64 comprobaciones.
- Python tests: paso aprobado.
- Docker build de producción: paso aprobado.
- Docker build PostgreSQL/pgTAP: paso aprobado.

La ejecución se realizó en el contexto de validación del PR #45. El PR permanece abierto y en borrador; esta auditoría no lo fusiona ni cambia su estado.

## 6. Seguridad y límites del entorno

- La base de pruebas es un contenedor PostgreSQL desechable de CI.
- Los roles `anon`, `authenticated` y `service_role` se simulan para probar grants y RLS.
- `auth.uid()` lee el claim JWT de la sesión de prueba.
- Los fixtures se revierten al terminar cada suite.
- No se instaló pgTAP en Supabase de producción.
- No se ejecutaron migraciones ni cambios de datos en producción.
- La suite no utiliza `service_role` para demostrar aislamiento RLS.
- El resultado no reemplaza una revisión independiente de políticas, funciones privilegiadas, secretos, autenticación ni pruebas de aceptación con usuarios reales.

## 7. Próximos pasos

1. Ampliar la matriz de pruebas de tabla para cubrir las operaciones y restricciones que aún no están verificadas.
2. Añadir pruebas específicas para triggers y flujos de solicitudes de acceso de Owners.
3. Revisar que el snapshot se regenere de forma controlada cuando cambie el esquema de referencia y que las diferencias se revisen antes de actualizarlo.
4. Actualizar los documentos de cierre de seguridad con los límites y resultados de esta ejecución.
5. Mantener el PR #45 abierto y en borrador hasta completar la revisión global de la Etapa 6 y recibir autorización expresa para cualquier fusión.

## 8. Referencias

- [GitHub Actions — ejecución #159](https://github.com/abnerballesteros7/panama-retail-intelligence/actions/runs/46569004921)
- [Pull request #45](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/45)
- [Supabase — Testing and linting](https://supabase.com/docs/guides/local-development/cli/testing-and-linting)
- [Supabase — Testing overview](https://supabase.com/docs/guides/local-development/testing/overview)
- [Supabase — pgTAP](https://supabase.com/docs/guides/database/extensions/pgtap)

---

**Conclusión:** la reconstrucción de esquema para pruebas ya es reproducible en CI y las cuatro suites iniciales pasan con 64/64 comprobaciones. La auditoría automatizada avanzó sustancialmente, pero la Etapa 6 sigue abierta hasta ampliar la cobertura pendiente, actualizar la documentación restante y completar la revisión final.