# Auditoría de seguridad y rendimiento — actualización 02-DIC-2026

**Entorno inspeccionado:** proyecto Supabase conectado de PRI y rama `main`.  
**Tipo de revisión:** catálogo PostgreSQL, RLS, grants, funciones, migraciones, asesores, CI y código de aplicación.  
**Política:** no se creó infraestructura de pago. Las pruebas de aceptación de RPC utilizaron una transacción con `ROLLBACK`.

## 1. Controles verificados

| Control | Resultado |
|---|---:|
| Tablas públicas con RLS habilitado | 26/26 |
| Políticas RLS en `public` | 73 |
| Tablas públicas propiedad de `postgres` | 26/26 |
| Secuencias públicas propiedad de `postgres` | 24/24 |
| Funciones públicas propiedad de `postgres` | 17/17 antes del refactor; la función RPC se trasladó a `private` |
| Objetos actuales de aplicación propiedad de `supabase_admin` en `public` | Ninguno observado |
| Privilegios directos de `anon` sobre tablas/secuencias de aplicación | Ninguno observado |
| Migraciones registradas remotamente | 21 |

RLS habilitado no equivale por sí solo a una auditoría CRUD completa. La matriz de lectura/escritura por tabla, rol y operación sigue siendo un criterio de aceptación pendiente.

## 2. Hallazgos de seguridad

### 2.1 Privilegios predeterminados de `supabase_admin` — pendiente del proveedor

Los valores predeterminados de objetos futuros creados por `supabase_admin` en `public` siguen incluyendo privilegios amplios para `anon`, `authenticated` y `service_role`.

La conexión de migración utiliza `postgres`, no es miembro de `supabase_admin` y no puede modificar los defaults de ese rol proveedor. Las migraciones endurecen los defaults de `postgres`, no los de `supabase_admin`.

**Mitigación vigente:** los objetos de aplicación inspeccionados pertenecen a `postgres`. No crear objetos de aplicación bajo `supabase_admin`; verificar propietario y ACL de cada objeto nuevo. Resolver los defaults del rol proveedor requiere un mecanismo soportado por Supabase.

### 2.2 RPC de importación diaria — refactor aplicado y verificado

La migración remota `private_daily_sales_import_rpc` trasladó la implementación privilegiada a `private.pri_import_daily_sales_observation` y dejó `public.pri_import_daily_sales_observation` como wrapper `SECURITY INVOKER`.

Verificación alojada:
- La función pública es `SECURITY INVOKER`, con `search_path` vacío.
- La implementación privada es `SECURITY DEFINER`, propiedad de `postgres`, con `search_path` vacío.
- `PUBLIC` y `anon` no tienen EXECUTE.
- `authenticated` puede ejecutar el wrapper y la implementación interna para la delegación.
- El asesor de Supabase ya no reporta `authenticated_security_definer_function_executable`.

Se ejecutó una prueba transaccional alojada con dos tenants, dos sucursales, productos, una importación y un usuario Owner. La llamada RPC insertó un hecho de ventas diarias y su snapshot de procedencia (1/1); la transacción terminó con `ROLLBACK`. Una consulta posterior confirmó cero usuarios, organizaciones, sucursales, ventas y snapshots de prueba persistidos.

### 2.3 Protección contra contraseñas filtradas — pendiente

El asesor todavía reporta desactivada la protección de contraseñas comprometidas. La organización está en el plan Free; no se realizó upgrade ni se generó gasto. No hay una acción de configuración Auth disponible en la conexión utilizada. Mantener el hallazgo visible y activar la función solo cuando el plan y el presupuesto lo permitan. No declarar este control resuelto.

### 2.4 Cuentas Auth sin perfil — pendientes de reconciliación

Se observaron dos cuentas de `auth.users` sin fila correspondiente en `public.profiles`. No tienen membresías organizacionales ni acceso de sucursal observados en la inspección. No se eliminaron ni modificaron: una se había considerado para un alta de usuario y la segunda requiere identificar su propósito. Reconciliar cada cuenta con el Super Admin y el flujo de alta antes de crear perfiles, desactivar o eliminar.

## 3. Rendimiento

### 3.1 Índices de claves foráneas

La migración `index_all_public_foreign_keys` añadió índices de cobertura para las 17 claves foráneas que carecían de un índice válido con columnas iniciales en el mismo orden. La consulta de catálogo posterior devuelve **0 claves foráneas públicas sin índice de cobertura**.

El asesor reporta 35 índices sin uso observado en la inspección posterior. Las tablas operativas y de evidencia tienen pocos o ningún registro real, por lo que las estadísticas de uso no representan una carga real. No se eliminaron índices en bloque; revisar con consultas reales y `EXPLAIN (ANALYZE, BUFFERS)` cuando exista carga representativa.

### 3.2 Paginación y workspace

La PR #89 se fusionó. El workspace evita cargar los datasets de KPIs en páginas que no los utilizan; los datos del dashboard se cargan en Inicio. Se eliminó una lectura de historial de precios no utilizada.

`fetch_all_pages()` tiene un límite de seguridad de 50,000 filas y genera un error explícito si la consulta supera el límite; no presenta un resultado parcial como total. Esto evita crecimiento ilimitado, pero no sustituye la siguiente fase de escalabilidad: agregaciones de KPIs en PostgreSQL, paginación visible en tablas grandes y límites/ventanas para historiales extensos. No truncar datos que alimenten indicadores.

## 4. Evidencia de evaluación PRI AI

`public.intelligence_evaluation_artifacts` existe con RLS y permisos de lectura restringidos; la escritura queda reservada a `service_role`. No se debe exponer esa clave a Streamlit ni al navegador.

La tabla no contiene todavía artefactos operativos integrados al pipeline. La persistencia del esquema no significa que exista evaluación comercial ni que los pronósticos estén habilitados para decisiones de compra.

## 5. Datos disponibles para aceptación

La base alojada sigue sin datos operativos representativos de productos, ventas, inventario, precios e importaciones. Por ello no se puede certificar rendimiento real ni aceptación funcional completa con volúmenes de supermercados.

La CI ejecuta Python, construye el contenedor de aplicación y reconstruye PostgreSQL 17 en Docker con migraciones y pgTAP. La suite incluye pruebas de identidad, aislamiento multiempresa, permisos, importaciones, evidencia operativa, RPC, ledger de inventario e índices de FK. Las pruebas usan fixtures aislados y rollback.

## 6. Cambios aplicados durante esta revisión

- PR #89: optimización de carga de datos del workspace y límite seguro de paginación.
- PR #90: documentación del estado funcional real del workspace y aceptación pendiente.
- PR #91: reconciliación de los 19 archivos de migración existentes con el historial remoto.
- PR #92: alineación de CI/contenedor con Python 3.14.10.
- PR #93: migración de índices de las 17 claves foráneas y prueba de regresión.
- PR #94: ampliación de pruebas de seguridad del RPC y corrección de documentación de evaluación.
- PR #96: traslado de la implementación privilegiada del RPC a `private`, wrapper público `SECURITY INVOKER`, actualización del Dockerfile de pruebas y pgTAP.
- Se aplicaron a Supabase las migraciones de índices y refactor RPC. La migración de índices se verificó con 0 FK sin cobertura; el RPC se probó con una transacción revertida.
- No se eliminaron cuentas Auth ni se alteraron datos operativos de clientes.

## 7. Criterios que siguen abiertos antes de producción comercial

1. Resolver mediante Supabase un mecanismo soportado para los defaults de `supabase_admin`.
2. Activar protección de contraseñas filtradas cuando esté disponible dentro del plan/presupuesto aprobado.
3. Reconciliar las dos cuentas Auth sin perfil con el Super Admin; no eliminarlas automáticamente.
4. Completar pruebas CRUD/RLS por tabla, rol y operación con identidades aisladas.
5. Completar aceptación funcional E2E del workspace y flujos de escritura/importación con datos sintéticos representativos y luego datos autorizados de un piloto.
6. Implementar agregaciones SQL y paginación visible para historiales grandes sin truncamiento silencioso.
7. Integrar el escritor seguro de artefactos de evaluación con el pipeline y la interfaz; probar aislamiento e inmutabilidad.
8. No habilitar pronósticos comerciales hasta demostrar autenticidad POS/ERP, cobertura histórica y evaluación temporal reproducible.
9. Configurar correo de producción, monitoreo, copias de seguridad, restauración, retención y respuesta a incidentes.
10. Completar preparación y validación de infraestructura de producción.

**Conclusión:** se cerraron los hallazgos corregibles de índices de FK y exposición del RPC público SECURITY DEFINER, y se mejoró la carga del workspace. La auditoría global y la aceptación comercial siguen abiertas; PRI no debe declararse todavía listo para producción.
