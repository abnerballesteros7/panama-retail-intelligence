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
| Interfaz Streamlit | Pendiente de aceptación E2E | Falta recorrerla con sesiones reales de cliente |
| POS/ERP | Pendiente | No hay proveedor piloto ni export auténtico validado |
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

Cada rol debe iniciar sesión con una cuenta Auth independiente y recorrer la interfaz real. La matriz RLS transaccional no sustituye esta prueba.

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

- Las cuentas reales de cada rol inician sesión correctamente.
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
- Cuentas y sesiones reales de Owner/Manager/Analyst.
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

**Prioridad de cierre sin gasto:** confirmar la revisión desplegada, completar auditoría de navegación y permisos con las pruebas automatizadas disponibles, y preparar un guion de aceptación manual que pueda ejecutarse cuando existan cuentas Auth independientes. El piloto comercial continúa condicionado a exportaciones POS/ERP auténticas, autorización del supermercado y conciliación de datos.
