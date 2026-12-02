# Auditoría de seguridad y rendimiento — 02-DIC-2026

**Entorno inspeccionado:** proyecto Supabase conectado de PRI y rama `main` del repositorio.  
**Tipo de revisión:** lectura de catálogo, RLS, grants, funciones, migraciones, asesores y código.  
**Cambios aplicados al proyecto Supabase durante esta auditoría:** ninguno.

## 1. Controles verificados

| Control | Resultado observado |
|---|---|
| Tablas en `public` | 26 |
| Tablas con RLS habilitado | 26/26 |
| Políticas RLS en `public` | 73 |
| Tablas públicas propiedad de `postgres` | 26/26 |
| Secuencias públicas propiedad de `postgres` | 24/24 |
| Funciones públicas propiedad de `postgres` | 17/17 |
| Objetos actuales de aplicación propiedad de `supabase_admin` en `public` | Ninguno observado |
| Privilegios directos de `anon` sobre tablas y secuencias de aplicación | Ninguno observado |
| Migraciones registradas remotamente | 19 |

RLS habilitado no equivale por sí solo a una auditoría CRUD completa. La cobertura de aislamiento y permisos debe seguir ampliándose por tabla, rol y operación.

## 2. Hallazgos de seguridad

### 2.1 Privilegios predeterminados de `supabase_admin`

Los valores predeterminados registrados para objetos futuros creados por `supabase_admin` en `public` siguen incluyendo privilegios amplios para `anon`, `authenticated` y `service_role`:

- Tablas: privilegios de lectura y escritura.
- Secuencias: privilegios de lectura y uso.
- Funciones: EXECUTE.

La conexión de migración utiliza el rol `postgres`, que no es miembro de `supabase_admin`; por eso no puede modificar los valores predeterminados de ese propietario. Las migraciones endurecen los valores predeterminados de `postgres`, no los de `supabase_admin`.

**Mitigación vigente:** los objetos actuales de aplicación inspeccionados en `public` pertenecen a `postgres`. No crear objetos de aplicación bajo `supabase_admin`. Mantener una prueba que detecte objetos públicos de aplicación con ese propietario. Cualquier cambio a los defaults administrados por Supabase debe utilizar un mecanismo soportado por el proveedor; no intentar asumir ese rol ni ejecutar cambios forzados.

### 2.2 RPC de importación con SECURITY DEFINER

`public.pri_import_daily_sales_observation(...)` es una función `SECURITY DEFINER` ejecutable por `authenticated`, no por `anon`. Es parte del flujo de importación diaria y su cuerpo valida identidad autenticada, permisos, sucursal, importación y período antes de persistir observaciones.

El asesor de Supabase la señala por estar en el esquema público. No se revoca de forma aislada porque rompería la importación.

**Mejora recomendada:** trasladar la implementación privilegiada a `private` y conservar una función pública pequeña `SECURITY INVOKER` como interfaz RPC. Debe crearse una migración nueva, probarse en PostgreSQL aislado y aplicarse al proyecto alojado únicamente después de aceptación y autorización.

### 2.3 Protección contra contraseñas filtradas

El asesor de seguridad reporta desactivada la protección de contraseñas comprometidas. No se cambió desde esta auditoría porque no hay una acción de configuración Auth disponible en la conexión utilizada.

**Acción manual pendiente:** activar *Leaked Password Protection* en la configuración de Authentication del proyecto Supabase y verificar que el registro y cambio de contraseña continúen funcionando.

### 2.4 Cuentas Auth sin perfil

Se observaron dos cuentas en `auth.users` sin fila correspondiente en `public.profiles`. No se eliminaron ni modificaron. Antes de cualquier limpieza hay que identificar si son cuentas de prueba, invitaciones incompletas o cuentas legítimas y reconciliarlas con el flujo de alta de usuarios.

## 3. Rendimiento

El asesor informa 17 claves foráneas sin índice y 19 índices sin uso observado.

Además, `fetch_all_pages()` pagina hasta agotar los resultados, pero no impone un máximo total. Los módulos de productos, inventario, precios e informes pueden cargar el historial completo de una sucursal. La pantalla Inicio también procesa las filas recuperadas en memoria. Esto funciona con los volúmenes actuales, pero el costo de red, tiempo y memoria crece con el tamaño de cada tenant.

Las tablas comerciales y de evidencia consultadas tienen muy pocos o ningún registro operativo. En ese estado, los contadores de uso no representan carga real.

**Decisión:** no crear ni eliminar índices en bloque. Priorizar índices cuando exista una consulta de producto concreta, datos representativos y evidencia de `EXPLAIN (ANALYZE, BUFFERS)`. La PR abierta #89 elimina lecturas repetidas del workspace, pero no resuelve todavía la carga completa de datasets. La siguiente optimización debe añadir agregaciones del lado de PostgreSQL para KPIs, paginación visible en tablas grandes y límites/ventanas de retención para historiales extensos; no truncar silenciosamente datos usados en métricas.

## 4. Evidencia de evaluación PRI AI

`public.intelligence_evaluation_artifacts` existe con 20 columnas, RLS habilitado y propietario `postgres`. Los clientes autenticados tienen lectura autorizada; la escritura queda reservada a `service_role`. No se debe exponer esa clave a Streamlit ni al navegador.

La tabla no contiene todavía artefactos operativos integrados al pipeline. La persistencia de esquema no significa que exista evaluación comercial ni que los pronósticos estén habilitados para decisiones de compra.

## 5. Datos disponibles para aceptación

En el momento de la inspección, las tablas operativas de productos, ventas, inventario, precios e importaciones no contenían datos representativos. Por ello no se puede certificar todavía rendimiento real ni aceptación funcional completa del workspace.

Se dispone de datos sintéticos en el repositorio para demostración. Los tests de PostgreSQL/pgTAP utilizan fixtures aislados y rollback; no escriben en el proyecto Supabase conectado.

## 6. Cambios y límites de esta revisión

- Se prepara en PR la reconciliación de las 19 migraciones del repositorio con las 19 versiones registradas remotamente; las 12 discrepancias de versión quedan alineadas en la rama de revisión.
- Se añadieron pruebas pgTAP para el ledger de inventario: atomicidad, rechazo de saldo negativo, atribución del actor, inmutabilidad y aislamiento entre tenants.
- La PR abierta #89 propone optimizar el workspace para no cargar datasets de KPIs en páginas que no los usan; permanece sin fusionar.
- La PR abierta #92 propone alinear CI y el contenedor con Python 3.14.10, la versión observada en el despliegue; permanece sin fusionar.
- No se aplicaron migraciones, no se modificó Auth, no se alteraron datos y no se desplegó código a producción.

## 7. Criterios antes de producción comercial

1. Completar aceptación de Auth, RLS y flujos CRUD con cuentas de prueba aisladas.
2. Resolver o documentar formalmente la vía soportada para los defaults de `supabase_admin`.
3. Reubicar el worker `SECURITY DEFINER` de importación detrás de una interfaz pública `SECURITY INVOKER`, con migración y pruebas.
4. Activar protección contra contraseñas filtradas y validar el flujo Auth.
5. Validar inventario, importaciones, precios y ventas con datos sintéticos representativos y, después, datos autorizados de un piloto.
6. Definir monitoreo, copias de seguridad, restauración, retención, soporte y respuesta a incidentes.
7. No habilitar pronósticos comerciales hasta demostrar autenticidad de fuente, cobertura histórica y evaluación temporal reproducible.
