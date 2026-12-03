# Aceptación transaccional alojada — 2-DIC-2026

**Proyecto:** Panama Retail Intelligence  
**Supabase:** proyecto conectado de PRI, PostgreSQL 17.12  
**Repositorio:** rama `main`, commit base `b9f17c7e48b79c6b9fe6adacb7c67b620f5d3464`  
**Tipo de prueba:** operaciones reales contra PostgreSQL alojado usando el rol `authenticated`, identidad Owner y claims JWT de prueba; todas las escrituras dentro de transacciones terminadas con `ROLLBACK`.

## Resultado

La capa de base de datos y RLS permitió ejecutar las operaciones autorizadas en la sucursal propia y bloqueó intentos cross-tenant. Las escrituras temporales se revirtieron; la consulta final no encontró filas de prueba persistentes.

## Evidencia ejecutada

### 1. Aislamiento entre organizaciones

Se utilizaron dos perfiles Owner ya existentes, pertenecientes a organizaciones y sucursales distintas.

- Owner de organización 6: vio 1 organización y 1 sucursal autorizadas.
- Owner de organización 10: vio 1 organización y 1 sucursal autorizadas.
- Cada Owner pudo insertar un producto en su propia sucursal.
- Los intentos de insertar productos en la sucursal del otro tenant fueron rechazados por RLS con SQLSTATE `42501`.

### 2. Operaciones CRUD comerciales — Owner

Dentro de una transacción revertida se comprobaron:

| Módulo | Operaciones verificadas |
|---|---|
| Productos | INSERT, UPDATE y DELETE |
| Ventas POS | INSERT de venta y líneas, UPDATE de línea, DELETE de línea y venta; RPC atómica, idempotencia de ticket y rechazo cross-tenant |
| Ventas diarias | INSERT, UPDATE y DELETE |
| Historial de precios | INSERT, UPDATE y DELETE |
| Importaciones CSV | INSERT y UPDATE de estado |

Las consultas posteriores dentro de la transacción confirmaron que las filas creadas para productos, ventas, líneas, ventas diarias y precios habían sido eliminadas antes del `ROLLBACK`.

La RPC `pri_import_sale_with_items` se ejecutó con dos líneas y devolvió una venta de USD 8.50 con dos ítems. Una segunda solicitud con el mismo identificador externo devolvió `duplicate: true` y `items_inserted: 0`. Un Owner que intentó invocarla sobre la sucursal del otro tenant recibió SQLSTATE `42501`. Las tres pruebas se revirtieron.

### 3. Inventario y ledger

Se probó la ruta de inventario con un producto temporal:

1. Upsert del mínimo de reposición.
2. Entrada de 6 unidades.
3. Actualización del mínimo sin alterar la existencia.
4. Salida de 2 unidades.

Resultado observado:

- Existencia final: 4.
- Mínimo de reposición: 4.
- Movimientos: 2.
- Saldos anteriores: `[0, 6]`.
- Saldos posteriores: `[6, 4]`.
- El usuario registrado en los movimientos coincidió con `auth.uid()`.

Una salida adicional de 2 unidades cuando solo quedaba 1 fue rechazada por el trigger con el error `Inventory movement would result in negative stock` (SQLSTATE `P0001`).

### 4. Matriz RBAC alojada — Manager, Analyst y Employee

Se ejecutaron pruebas adicionales en PostgreSQL alojado para los tres roles operativos de la organización 6 y la sucursal 11. Para no crear cuentas ni dejar datos, se utilizó el UUID de un Owner de prueba existente: dentro de cada transacción se cambió temporalmente `profiles.role` y `organization_members.role/role_id`, se asignó el acceso temporal a la sucursal 11 y se estableció el claim JWT del mismo usuario. Cada transacción terminó con `ROLLBACK`; la cuenta quedó restaurada como Owner.

**Lectura visible por rol** (cada fila de datos de prueba existió únicamente dentro de su transacción):

| Recurso | Manager | Analyst | Employee |
|---|---:|---:|---:|
| Productos | 1 | 1 | 1 |
| Inventario | 1 | 1 | 1 |
| Historial de precios | 1 | 1 | 0 |
| Ventas diarias | 1 | 1 | 1 |
| Ventas POS | 1 | 1 | 1 |
| Líneas de venta | 1 | 1 | 1 |
| Importaciones | 1 | 1 | 0 |

**Escrituras y límites de permisos:**

- Manager: INSERT de producto permitido; UPDATE de inventario y precios permitido (1 fila cada uno); UPDATE de organización no autorizado (0 filas).
- Analyst: INSERT de producto rechazado por RLS con SQLSTATE `42501`; UPDATE de inventario y precios no produjo filas (0).
- Employee: INSERT de producto rechazado por RLS con SQLSTATE `42501`; UPDATE de inventario y precios no produjo filas (0).
- Los tres roles vieron 1 fila de su sucursal autorizada y 0 filas de la sucursal del otro tenant.

El repositorio también contiene pruebas unitarias de navegación por permisos en `tests/test_workspace.py`: Manager no recibe administración de organización ni usuarios; Analyst recibe páginas de lectura; Employee no recibe Importaciones, Precios ni Reportes; y la navegación no mezcla permisos entre sucursales.

**Importante:** esto es una matriz RLS/RBAC transaccional, no tres sesiones de login reales. En la prueba transaccional documentada en esta sección no se crearon usuarios Auth ni se probaron sesiones de navegador. Una actualización posterior del 3-DIC-2026 registra que las cuatro cuentas independientes de laboratorio sí fueron creadas y utilizadas.

### 5. Solicitudes de acceso y límite de autoridad Owner

- El Owner de organización 6 pudo crear una solicitud temporal para un colaborador con rol Employee y sucursal 11. La fila quedó en estado `pending`, vinculada a `auth.uid()`, y fue revertida.
- El mismo Owner intentó insertar directamente una membresía en `organization_members`; RLS la rechazó con SQLSTATE `42501`.
- No se creó ninguna cuenta Auth ni perfil. La creación de cuenta, perfil, membresía y acceso a sucursal permanece reservada al flujo de aprobación del Super Admin.

### 6. Limpieza y ausencia de cambios persistentes

Después de las pruebas se consultaron los registros con prefijo `PRI-E2E-` y el archivo `pri-e2e-`:

| Tipo de registro | Filas persistentes |
|---|---:|
| Productos | 0 |
| Movimientos de inventario | 0 |
| Existencias de inventario | 0 |
| Historial de precios | 0 |
| Ventas diarias | 0 |
| Ventas POS | 0 |
| Importaciones | 0 |
| Solicitudes de acceso | 0 |

No se crearon usuarios Auth, organizaciones ni sucursales. No se modificaron datos operativos preexistentes. Las secuencias identity pueden avanzar aunque una transacción se revierta; eso no representa filas persistidas.

## Límites de esta aceptación

Esta validación cubre PostgreSQL alojado, políticas RLS, triggers, constraints y operaciones de escritura/lectura en el contexto Owner. **No equivale a una prueba E2E completa de Streamlit** ni a una aceptación comercial.

Continúan pendientes:

- Consolidar la evidencia detallada del recorrido por interfaz y formularios para cada una de las cuatro cuentas independientes ya utilizadas por el usuario. No se debe volver a crear esas cuentas ni repetir su primer login como tarea pendiente.
- Validar el flujo real de invitación y correo de esos roles desde el Centro de Control del Super Admin.
- Probar cargas CSV completas desde la interfaz y verificar resultados/errores de usuario.
- Validar los módulos con datos representativos y volumen de supermercado.
- Confirmar el despliegue actual de Streamlit Community Cloud desde la propia aplicación.

No se creó una rama Supabase de pago. No se utilizaron credenciales `service_role` para las operaciones de clientes.

## Conclusión

**Aprobado parcialmente:** aislamiento multiempresa y operaciones PostgreSQL/RLS de Owner para los módulos indicados. **Aceptación E2E de interfaz y roles todavía abierta.** Esta evidencia no declara PRI listo para producción comercial.


## 7. Pruebas de interfaz Streamlit por rol — 2-DIC-2026

Se añadieron y fusionaron dos bloques de pruebas automatizadas de interfaz:

- [PR #154 — vista comercial de demostración](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/154): AppTest verifica que el dashboard comercial renderice sus indicadores, filtros, gráficos y exportación con datos sintéticos; también comprueba que un error de carga impida mostrar el control de exportación.
- [PR #155 — navegación del Workspace por rol](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/155): AppTest ejecuta el Workspace con principales simulados para Owner, Manager, Analyst y Employee y comprueba título, navegación visible y ausencia de errores de renderizado.

Ambas PR se fusionaron después de que la CI correspondiente aprobara la suite Python, la construcción de la imagen de producción, la imagen de pruebas PostgreSQL 17, el diagnóstico del esquema y pgTAP. La CI posterior a la fusión de PR #154 también terminó correctamente. La ejecución posterior a la fusión de PR #155 debe conservarse como evidencia separada en GitHub Actions.

**Alcance y limitación:** estas pruebas automatizan la representación de la interfaz con datos sintéticos y principales simulados. No crean ni autentican usuarios reales, no prueban envío/recepción de invitaciones, no abren sesiones independientes del navegador y no verifican que Streamlit Community Cloud haya desplegado el último commit. Por tanto, mejoran la cobertura de UI pero no cierran la aceptación E2E alojada.

## 8. Estado de cierre

**Aprobado en código/CI:** aislamiento RLS/RBAC transaccional documentado en las secciones anteriores; pruebas automatizadas de la vista comercial de demostración; y pruebas Streamlit AppTest de navegación de los cuatro roles.

**Pendiente fuera del alcance de estas pruebas automatizadas:**

1. Consolidar en una matriz la evidencia de acciones permitidas/denegadas y pantallas recorridas con las cuatro cuentas Auth independientes ya creadas y utilizadas.
2. Completar la prueba de formularios y módulos en navegador, incluyendo cargas CSV e intentos de acceso no autorizado por URL directa cuando aplique.
3. Confirmar el commit desplegado en Streamlit Community Cloud y validar el comportamiento de la versión publicada.
4. Configurar un dominio remitente verificado y SMTP de producción para invitaciones.
5. Probar con exportaciones auténticas de POS/ERP, con autorización del supermercado y datos minimizados.
6. Revisar las alertas pendientes de Supabase Security Advisor, copias de seguridad, monitoreo y recuperación antes de producción.

Las PR #154 y #155 no crearon cuentas Auth, no modificaron producción ni desplegaron infraestructura pagada. Las cuatro cuentas de laboratorio se crearon y utilizaron posteriormente, según la actualización del 3-DIC-2026.


## 9. Actualización posterior — 3-DIC-2026

- PR #164 corrigió los permisos predeterminados de Owner y su migración fue aplicada a Supabase (versión `20261203004213`). Los cuatro roles Owner de las organizaciones existentes revisadas tienen 24 permisos y no reciben `users.manage`. Esta corrección no crea cuentas ni membresías.
- PR #165 actualizó los ejemplos sintéticos para que `daily_sales.csv` y el archivo de tickets representen el mismo total de 4 unidades y USD 6.00 en 2026-12-01. Son formatos alternativos, no fuentes que deban importarse simultáneamente.
- PR #166 documentó el cierre técnico y las dependencias externas del piloto; su CI de PR terminó correctamente. No hubo ejecución post-merge porque el cambio fue solo documental.
- El HEAD de `main` se verificó como `0a5c7c778f76647d963feea64059c3701e28b819`. La revisión actualmente desplegada en Streamlit Community Cloud no se pudo confirmar desde GitHub; requiere verificación en el panel de Streamlit.
- El usuario reportó una prueba manual positiva de la aplicación publicada (“10/10”). Se registra como revisión manual de la interfaz, no como aceptación E2E independiente por rol.
- La creación y primer uso de las cuatro cuentas Auth independientes ya se completó según confirmación del usuario. Continúan pendientes la documentación detallada de acciones por rol, el flujo de invitaciones/correo de producción, importación integral desde navegador, exportaciones POS/ERP auténticas y conciliación del supermercado.


## 10. Corrección de estado — cuatro cuentas de laboratorio utilizadas, 3-DIC-2026

El usuario confirma que construimos y utilizamos las cuatro cuentas independientes de PRI en la organización **Supermercados El Istmeño Test (ID 7)**, sucursal **PRI Laboratorio de Pruebas (ID 12)**:

- Owner: `pri.owner.test@proton.me`
- Manager: `pri.manager.test@proton.me`
- Analyst: `pri.analyst.test@proton.me`
- Employee: `pri.employee.test@proton.me`

Por tanto, se corrige la afirmación histórica de que no existían cuentas Auth independientes: esa afirmación describía la prueba transaccional del 2-DIC y quedó superada por la provisión y uso posterior de las cuatro cuentas. **La creación y primer uso/login de las cuatro cuentas ya no son pendientes.**

El uso de las cuatro cuentas se registra como validación manual confirmada por el usuario. No se atribuyen PASS a acciones específicas que no estén documentadas individualmente en este acta. La aceptación E2E integral continúa abierta hasta conservar resultados por rol para permisos, navegación, formularios, importaciones CSV, aislamiento cross-tenant y confirmación del SHA desplegado. No se requiere recrear las cuentas.
