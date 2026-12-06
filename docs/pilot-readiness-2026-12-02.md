# PRI — paquete de preparación para piloto comercial

**Fecha:** 2 de diciembre de 2026  
**Estado:** preparación documental; no constituye aceptación de un cliente ni certificación de producción.

## 1. Objetivo

Establecer un recorrido repetible para validar PRI con un supermercado real, sin crear datos ficticios en producción ni confundir pruebas de base de datos con aceptación E2E del producto.

La meta del piloto es demostrar que una organización puede operar sus sucursales, importar datos POS/ERP, consultar indicadores y mantener el aislamiento multiempresa.

## 2. Estado actual de preparación

| Área | Estado | Evidencia / límite |
|---|---|---|
| Multiempresa y RBAC | Implementado | Aislamiento RLS y pruebas transaccionales Owner/Manager/Analyst/Employee |
| Importación CSV | Implementada | Cinco plantillas oficiales y guía de incorporación |
| PRI Intelligence | Implementación disponible | Pronósticos continúan bloqueados por autenticidad/completitud y evaluación |
| PRI AI — medición | Implementada en memoria | Tokens por llamada/ronda/modelo; no hay ledger ni costo monetario |
| PRI AI — privacidad | Gate fail-closed | No envía contexto comercial hasta confirmar Standard Paid Tier |
| PostgreSQL/RLS | Validado en pruebas alojadas y CI | No sustituye login real ni recorrido visual |
| Paginación de seguridad | Implementada en auth, PRI AI y Centro de Control | No sustituye paginación visual ni pruebas de volumen con datos de supermercado |
| Interfaz Streamlit | Validación manual de cuatro roles reportada por el usuario | Las cuatro cuentas de laboratorio fueron creadas y utilizadas; falta consolidar evidencia detallada por acción y validar el despliegue/flujo completo de importación |
| POS/ERP | Sistema de referencia identificado; validación pendiente | ICG FrontRetail 2022 + CSP Conectividad reportados para el entorno piloto; faltan exportaciones auténticas, mapeo y conciliación |
| Correo de invitación | Pendiente para producción | Resend continúa en modo de prueba; requiere dominio verificado o SMTP |
| Dominio propio | Pendiente | No comprado ni configurado |
| Hosting alternativo | Pendiente de decisión | La imagen Docker se construye; no hay proveedor cloud alternativo desplegado |

## 3. Prerrequisitos del supermercado piloto

Antes de crear cuentas o recibir archivos, acordar:

- Organización legal/comercial y nombre visible.
- Sucursales incluidas y sus identificadores externos.
- Responsable operativo y responsable técnico del POS/ERP.
- Proveedor, producto y versión POS/ERP.
- Método autorizado de exportación y frecuencia.
- Período histórico disponible y zona horaria de negocio.
- Moneda, impuestos, descuentos, devoluciones, anulaciones y cierres.
- Totales de control que el supermercado pueda entregar para conciliar.
- Autorización para tratar los archivos y definición de retención/eliminación.

No pedir contraseñas del POS/ERP ni credenciales personales. No incluir datos personales de compradores, números de tarjetas, teléfonos, correos ni nombres de clientes en los archivos del piloto. Para tickets, usar el identificador de transacción que el POS permita exportar sin datos personales.

## 4. Cuentas y autoridad

El Super Admin crea las cuentas de plataforma y las vincula a la organización/sucursales confirmadas. No crear usuarios Auth de prueba en producción ni reutilizar identidades sin autorización.

Secuencia de roles:

1. **Super Admin:** crea la organización y sucursales, invita al Owner y valida la autoridad global.
2. **Owner:** confirma que solo ve su organización; gestiona su operación y sucursales según permisos. Puede enviar solicitudes de acceso para colaboradores de su propia organización (Manager, Analyst o Employee), indicando la sucursal y el rol propuestos. No crea cuentas Auth, no envía invitaciones directamente ni asigna membresías o accesos; el Super Admin revisa la solicitud y, si la aprueba, ejecuta el alta y la invitación.
3. **Manager:** prueba las acciones de gestión permitidas en las sucursales asignadas.
4. **Analyst:** confirma lectura de información comercial y ausencia de escrituras operativas (ventas, productos, inventario, precios, importaciones y evidencia). La matriz concede además `intelligence.evaluations.write`, limitado a guardar artefactos de evaluación append-only mediante RPC; no permite editar registros comerciales ni constituye escritura general. Esta ruta todavía no está integrada al pipeline de pronósticos, dashboard o PRI AI Core.
5. **Employee (si aplica):** confirma el alcance operativo mínimo asignado.

Las cuatro cuentas Auth independientes de laboratorio ya fueron creadas y utilizadas por el usuario en PRI. La matriz RLS transaccional no sustituye el registro detallado de qué acciones y denegaciones se comprobaron en cada sesión.

## 5. Paquete de archivos para la primera sucursal

Usar las plantillas de `docs/import-templates/`:

| Archivo | Propósito | Requisito |
|---|---|---|
| `products.csv` | Catálogo maestro | SKU estable y único |
| `daily_sales.csv` o `individual_sales.csv` | Ventas históricas | Elegir uno como fuente principal; no mezclarlos para completar faltantes |
| `inventory.csv` | Existencia al corte | Fecha de corte documentada |
| `prices.csv` | Observaciones de precio | Definir precio regular/promocional e impuestos |
| Calendario operativo | Días abiertos/cerrados | Una fila por fecha del período |
| Historial de surtido | Disponibilidad por SKU | Cobertura sin huecos ni solapamientos |

Los archivos deben ser exportaciones autorizadas del sistema fuente. Conservar el original en el entorno controlado del cliente y registrar su digest, período y totales de control. La huella SHA-256 identifica bytes, pero no autentica por sí sola el POS/ERP.

## 6. Recorrido E2E del piloto

### A. Acceso y aislamiento

- Owner inicia sesión y ve la organización/sucursales correctas.
- Owner puede enviar una solicitud de acceso limitada a su propia organización y sucursal activa.
- Owner no puede crear cuentas Auth, invitar directamente, crear membresías ni asignar accesos; esas acciones requieren revisión y aprobación del Super Admin.
- Manager ve solo las sucursales asignadas y sus acciones permitidas.
- Analyst puede consultar y no ejecutar escrituras operativas. La única excepción de la matriz es `intelligence.evaluations.write`, una capacidad separada y acotada a artefactos de evaluación append-only; no debe confundirse con edición de datos comerciales.
- Una cuenta de otra organización no puede leer ni modificar datos del piloto.
- Los intentos no autorizados quedan bloqueados y auditados.

### B. Importaciones

- Importar catálogo y revisar SKU.
- Importar el conjunto de ventas acordado.
- Importar inventario y precios con fecha de corte.
- Importar calendario y surtido históricos.
- Repetir un archivo para verificar idempotencia.
- Probar un archivo inválido en entorno controlado y comprobar que los errores se explican sin corromper datos.
- Conciliar conteos, unidades e importes contra los reportes de control del POS/ERP.

### C. Workspace e inteligencia

- Revisar indicadores de ventas, productos, departamentos y sucursales.
- Comparar períodos equivalentes y revisar filtros de fecha.
- Confirmar que las vistas no mezclan organizaciones.
- Registrar diferencias entre PRI y los reportes del POS/ERP.
- No interpretar ausencia de observaciones como ventas cero ni disponibilidad confirmada.
- No usar pronósticos como recomendación comercial hasta superar los gates de autenticidad, completitud y evaluación temporal.

### D. PRI AI

PRI AI está bloqueado por defecto para proteger datos comerciales. No enviar datos de cliente mediante Gemini Free Tier. Solo habilitarlo después de confirmar el Standard Paid Tier en el proyecto Gemini y configurar `PRI_AI_DATA_PROCESSING_TIER=standard_paid` en el entorno servidor. Esa variable es una declaración del administrador, no una verificación automática de Google.

La medición de tokens no es facturación: el ledger, tarifas ejecutables, cuotas y conciliación siguen pendientes.

## 7. Evidencias que deben conservarse

- Identificador de organización/sucursal y fecha de la prueba.
- Versión/commit de PRI desplegado.
- Identidad/rol probado, sin almacenar contraseñas ni tokens.
- Nombre lógico del archivo, digest, período, filas y totales de control.
- Resultado de cada importación y errores relevantes sin PII.
- Capturas de pantalla sin datos personales ni secretos.
- Resultado de conciliación con POS/ERP.
- Evidencia de pruebas cross-tenant.
- Incidencias, responsables y decisión de aceptación.

## 8. Criterios de aceptación del piloto

El piloto solo se declara aceptado cuando:

- Las cuatro cuentas independientes de laboratorio ya fueron utilizadas; para cerrar la aceptación formal deben conservarse resultados por rol, acciones autorizadas/denegadas y evidencia sin PII.
- Cada rol ve y ejecuta únicamente las acciones autorizadas.
- Los datos importados coinciden con los controles acordados o las diferencias están explicadas y aceptadas.
- No existen duplicados inesperados ni errores de aislamiento.
- Las vistas del Workspace reflejan los datos correctos y sus períodos.
- El origen, alcance y límites de autenticidad/completitud están documentados.
- Las incidencias críticas están cerradas.
- El responsable autorizado del supermercado firma la aceptación.

## 9. Dependencias externas y de pago

### Requieren colaboración externa, no necesariamente dinero

- Un supermercado piloto que autorice el proceso.
- Exportaciones auténticas del POS/ERP y sus totales de control.
- Exportaciones auténticas del POS/ERP y sus totales de control.
- Identificación del proveedor POS/ERP y su método verificable de origen.
- Confirmación del commit que realmente está desplegado en Streamlit.

### Requieren gasto o activación comercial cuando se decida

- Gemini Standard Paid Tier para procesar contexto comercial con PRI AI.
- Dominio propio y verificación DNS.
- Envío real de invitaciones por correo mediante dominio verificado/SMTP.
- Supabase Pro si se decide habilitar funciones de seguridad que actualmente requieren ese plan.
- Hosting alternativo, si se decide migrar de Streamlit Community Cloud.
- Servicios de monitoreo, backups o soporte que se aprueben para el nivel de servicio comercial.

No comprar ni activar nada como parte de este paquete. Confirmar precios, condiciones y necesidad real antes de cualquier contratación.

## 10. Estado de salida

**PRI está preparado para continuar validación técnica y organizar un piloto controlado, pero todavía no está aceptado comercialmente por un supermercado.** El siguiente bloqueo principal no es solo el pago: también se necesita un socio piloto, sesiones reales y exportaciones POS/ERP auténticas.

Este documento sirve como lista de ejecución y evidencia; no autoriza crear cuentas, recibir datos ni contratar servicios.


## Actualización de estado — 3 de diciembre de 2026

- PR #164 quedó fusionada y su migración RBAC se aplicó en Supabase. Los roles Owner existentes de las organizaciones revisadas tienen 24 permisos y ninguno incluye `users.manage`. El alta de cuentas Auth, invitaciones y membresías continúa reservada al Super Admin.
- PR #165 quedó fusionada. Los archivos de ejemplo de ventas diarias y tickets son dos representaciones alternativas del mismo conjunto sintético; debe elegirse una sola fuente para evitar duplicar ventas.
- PR #166 actualizó el estado documental de cierre técnico y dependencias del piloto; la CI de la PR terminó correctamente. Al ser un cambio solo documental, no hubo ejecución post-merge del workflow filtrado por rutas.
- El HEAD de `main` verificado es `0a5c7c778f76647d963feea64059c3701e28b819`. La revisión desplegada por Streamlit Community Cloud aún debe confirmarse desde su panel o runtime.
- La revisión manual del usuario sobre la aplicación publicada fue positiva (“10/10”), pero no sustituye sesiones Auth independientes para Owner, Manager, Analyst y Employee.
- La protección contra contraseñas filtradas sigue desactivada en Supabase; requiere plan Pro o superior según la documentación del proveedor. No se habilitó ni se cambió el plan.
- PRI AI sigue bloqueado para contexto comercial hasta verificar Standard Paid Tier y condiciones de Google. No se habilitó facturación ni se modificaron claves.
- El ensayo de restauración de backups sigue pendiente; tener un runbook no demuestra que la recuperación haya sido probada.

**Prioridad de cierre sin gasto:** confirmar la revisión desplegada, consolidar la evidencia detallada de navegación y permisos de las cuatro cuentas independientes de laboratorio ya utilizadas, y completar las pruebas de importación/conciliación que puedan realizarse con datos sintéticos. No recrear las cuentas ni repetir su primer login. El piloto comercial continúa condicionado a exportaciones POS/ERP auténticas, autorización del supermercado y conciliación de datos.

## 11. Guion ejecutable de aceptación por sesión — 3-DIC-2026

Este guion está diseñado para ejecutarse cuando existan identidades Auth independientes. No requiere modificar la base de datos para cada prueba y no autoriza crear usuarios en producción por sí solo.

### Preparación del entorno

- [ ] Confirmar en Streamlit Cloud el commit desplegado y anotarlo en el acta.
- [ ] Usar una organización y sucursal de laboratorio autorizadas; nunca datos de un cliente real para las primeras pruebas.
- [ ] Confirmar que la organización tiene los roles de sistema Owner, Manager, Analyst y Employee provisionados.
- [ ] Preparar cuatro correos distintos controlados por los participantes. Cada persona usa su propia sesión privada del navegador; no compartir cuentas.
- [ ] El Super Admin crea/invita las cuentas y asigna rol/sucursal conforme al flujo aprobado. El Owner no debe recibir permisos de administración de plataforma.
- [ ] Usar únicamente datos sintéticos y archivos de ejemplo mientras no exista autorización de datos reales.
- [ ] Registrar hora, navegador, commit, organización y sucursal. No registrar contraseñas, cookies, JWT, API keys ni datos personales.

### Matriz de comprobación por rol

| Prueba | Owner | Manager | Analyst | Employee |
|---|---|---|---|---|
| Login y cierre de sesión | Debe pasar | Debe pasar | Debe pasar | Debe pasar |
| Ver organización y sucursales asignadas | Sí | Solo asignadas | Solo asignadas | Solo asignadas |
| Consultar ventas/productos/inventario | Sí | Según permisos | Lectura | Alcance mínimo |
| Crear/editar productos | Según permisos | Permitido por rol | Denegado | Denegado |
| Modificar inventario/precios | Según permisos | Permitido por rol | Denegado | Denegado |
| Importar CSV | Según permisos | Según permisos habilitados | Denegado | Denegado |
| Administrar usuarios/invitaciones | No | No | No | No |
| Enviar solicitud de acceso de colaborador | Sí, propia organización | No asumir autoridad | No | No |
| Leer datos de otra organización | Nunca | Nunca | Nunca | Nunca |

**Nota de interpretación:** las pruebas de PostgreSQL alojado ya comprobaron parte de la matriz RBAC dentro de transacciones revertidas. Esta tabla exige comprobar el comportamiento visible de la aplicación con cuatro sesiones Auth reales. Si una acción no aparece en el menú, también se debe intentar acceder a su ruta de forma directa cuando sea posible; ocultar un botón no sustituye autorización del servidor.

### Ejecución — repetir para cada cuenta

- [ ] Iniciar sesión con la cuenta individual y confirmar que el rol mostrado coincide con el asignado.
- [ ] Confirmar que la organización y sucursal visibles son las autorizadas.
- [ ] Abrir cada módulo que el rol debe poder consultar y registrar resultado.
- [ ] Intentar abrir una función no autorizada desde navegación y URL directa; debe denegarse sin exponer datos ni ejecutar cambios.
- [ ] En Owner, probar solicitud de acceso a un colaborador dentro de su organización. Confirmar que no puede crear Auth users, invitar directamente, aprobar solicitudes ni asignar membresías.
- [ ] En Manager, probar una escritura operativa autorizada con un registro sintético y comprobar el resultado en la interfaz.
- [ ] En Analyst y Employee, intentar una escritura operativa no autorizada; debe rechazarse y no debe persistir ninguna modificación.
- [ ] Cerrar sesión y comprobar que la siguiente cuenta no hereda la sesión anterior.

### Prueba de aislamiento entre organizaciones

- [ ] Usar una segunda organización/sucursal de laboratorio con datos sintéticos distintos.
- [ ] Iniciar sesión con un usuario de la organización A e intentar consultar el identificador conocido de un registro de B mediante filtros/rutas disponibles.
- [ ] Repetir desde B hacia A.
- [ ] Resultado esperado: cero filas ajenas o denegación explícita; nunca revelar nombres, importes ni metadatos del otro tenant.
- [ ] Verificar que los intentos no dejaron escrituras parciales.

### Registro de resultado

Completar una fila por prueba, sin credenciales ni datos sensibles:

| Fecha/hora | Commit desplegado | Rol | Módulo/acción | Resultado esperado | Resultado observado | Evidencia sin PII | Incidencia |
|---|---|---|---|---|---|---|---|
| | | | | | | | |

Estados permitidos: **PASS**, **FAIL**, **BLOCKED** o **NOT RUN**. No marcar PASS por inferencia ni por una prueba de base de datos si el caso exige navegador.

### Criterio de cierre

La aceptación de roles queda cerrada solo cuando las cuatro sesiones independientes completan login, alcance de sucursal, navegación, denegaciones y aislamiento; las escrituras autorizadas se verifican; y no quedan fallos críticos/altos sin resolver. Si el flujo de invitación por correo no está operativo, registrar ese subcaso como **BLOCKED**; no invalida el hecho de que las cuatro cuentas de laboratorio existentes ya fueron utilizadas.

**Estado histórico al publicar este guion:** preparado para ejecución; en ese momento aún no se había documentado el uso de las cuatro cuentas. La actualización de 3-DIC-2026 confirma que las cuatro cuentas de laboratorio fueron creadas y utilizadas. No se deben recrear. La matriz detallada por acción sigue pendiente de consolidación.



## 12. Actualización — validación de cuatro cuentas de laboratorio, 3-DIC-2026

El usuario confirma que las cuatro cuentas independientes se construyeron y se utilizaron en PRI:

| Rol | Cuenta de laboratorio | Organización | Sucursal |
|---|---|---|---|
| Owner | `pri.owner.test@proton.me` | Supermercados El Istmeño Test (ID 7) | PRI Laboratorio de Pruebas (ID 12) |
| Manager | `pri.manager.test@proton.me` | Supermercados El Istmeño Test (ID 7) | PRI Laboratorio de Pruebas (ID 12) |
| Analyst | `pri.analyst.test@proton.me` | Supermercados El Istmeño Test (ID 7) | PRI Laboratorio de Pruebas (ID 12) |
| Employee | `pri.employee.test@proton.me` | Supermercados El Istmeño Test (ID 7) | PRI Laboratorio de Pruebas (ID 12) |

**Estado corregido:** ya no se considera pendiente crear estas cuentas ni realizar su primer uso/login. El uso de las cuatro cuentas queda registrado como validación manual reportada por el usuario. Este registro no inventa resultados detallados de cada permiso, pantalla, URL directa, importación CSV o intento cross-tenant: para certificar esos casos se requiere conservar una matriz PASS/FAIL/BLOCKED por acción y evidencia sin datos sensibles.

Continúan pendientes por separado: confirmar el SHA realmente desplegado en Streamlit Cloud; completar la prueba integral de importaciones y conciliación; validar exportaciones auténticas POS/ERP con autorización; y preparar operación comercial (correo verificado, backups/restauración, monitoreo y soporte). No se requiere volver a crear las cuatro cuentas para continuar.


## Actualización — 4 de diciembre de 2026: corrección de PRI AI en modo demostración

- PR #211 (`fix(pri-ai): answer demo permission questions directly`) quedó fusionada en `main`.
- Commit de integración: `658b1401d9873db3a0956ca13ebed1aae4b209fe`.
- La corrección prioriza las preguntas sobre permisos, capacidades y acciones administrativas antes de clasificar términos de inventario/ventas. Evita que una pregunta como «¿puedes modificar precios, registrar ventas, cambiar inventarios o crear usuarios?» reciba una respuesta genérica sobre inventario.
- Se añadieron pruebas de regresión para preguntas de permisos y capacidades.
- Validación del commit fusionado en GitHub Actions: Branch Guard aprobado; suite Python aprobada; auditoría de dependencias aprobada; escaneo de secretos aprobado; construcción de imagen de producción aprobada; imagen PostgreSQL 17 aprobada; pruebas pgTAP aprobadas.
- Alcance de la prueba: el modo demostración responde de forma simulada y de solo lectura. No demuestra funcionamiento conectado a Gemini ni consulta datos comerciales reales.
- No se modificaron Supabase, secretos, facturación de Gemini ni despliegue de producción. La disponibilidad en Streamlit Cloud depende de confirmar que el commit `658b140` haya sido desplegado.

**Resultado:** queda cerrada la corrección y validación automatizada de esta incidencia. No equivale a aceptación comercial ni elimina los pendientes de POS/ERP, importaciones reales, correo de invitación, restauración de backups y validación del despliegue.


## Evidencia funcional recuperada — sesión Owner, 3-DIC-2026

Se conserva el siguiente resultado reportado por el usuario para la cuenta Owner existente de laboratorio:

- Organización visible: **Supermercados El Istmeño Test**.
- Sucursal activa: **PRI Laboratorio de Pruebas (#12)**.
- Rol mostrado: **Propietario (Owner)**.
- Módulos visibles: Inicio, Ventas, Inventario, Productos, Importaciones, Precios, Reportes, Organización, Personal, Evidencia operativa, Inteligencia y PRI AI.
- Estado inicial del workspace observado: **$0, 0 importaciones, 0 unidades, 0 productos y 0 alertas**.

**Interpretación y límites:** esto confirma el acceso Owner y la visibilidad de esos módulos en la sesión reportada. Los contadores en cero describen el estado vacío observado, no una prueba de importación ni de conciliación. La visibilidad de módulos tampoco demuestra que cada acción de escritura, URL directa o denegación haya sido ejecutada y verificada. No se registran aquí resultados detallados de acciones para Manager, Analyst o Employee, ni se afirma una prueba cross-tenant. Las cuatro cuentas de laboratorio existentes ya fueron utilizadas; no recrearlas ni repetir sus primeros accesos. Completar únicamente la matriz de acciones/evidencias que falte, respetando el registro real y sin inventar PASS.


## 12. PRI AI — consulta de preparación de pronósticos

La capacidad `assess_product_demand_forecast_readiness` está integrada en PRI AI Core como consulta autenticada de solo lectura. Requiere `sales.read` y `operational_evidence.read` en la sucursal solicitada y vuelve a validar el alcance de la sucursal antes de consultar.

La consulta informa por separado:
- evidencia aprobada de calendario y surtido;
- clasificación diaria de disponibilidad;
- cobertura estructural de observaciones `daily_sales`;
- autenticidad del origen POS/ERP;
- aprobación de evaluación del modelo.

La consulta no genera ni persiste pronósticos. Aunque calendario, surtido, disponibilidad y cobertura estructural resulten completos, los gates de autenticidad POS/ERP y aprobación del modelo permanecen cerrados hasta contar con evidencia independiente y aprobación documentada. Los CSV manuales, las revisiones internas, SHA-256, fixtures sintéticos y resultados de CI no sustituyen esas pruebas.

La suite de seguridad incluye una prueba que garantiza que incluso una serie estructuralmente completa no habilita un pronóstico si faltan autenticidad de fuente y aprobación del modelo. La prueba de integración debe permanecer en CI; no requiere migración ni escritura en Supabase alojado.


## 11. Actualización de estado — 6-DIC-2026

- **POS/ERP:** se identificó como sistema de referencia reportado por el usuario **ICG FrontRetail 2022 junto con CSP Conectividad**. La identificación no demuestra integración ni compatibilidad. Siguen pendientes exportaciones auténticas autorizadas, confirmación de formatos/campos, mapeo, conciliación de totales y pruebas representativas de los cinco tipos de importación.
- **Backup y restore:** se completó un ensayo local desde un respaldo cifrado AES-256. Se verificaron integridad SHA-256, restauración de esquema y datos, paridad de conteos en las 28 tablas públicas y controles de claves foráneas, secuencias, triggers y permisos RPC. La evidencia está en `docs/backup-and-restore-validation-2026-12-06.md` cuando se integre a `main`.
- **Límites:** el ensayo fue local; no valida restauración en infraestructura externa ni fija RPO/RTO. Tampoco sustituye la aceptación E2E, la importación con datos auténticos ni la aceptación comercial de un supermercado.
