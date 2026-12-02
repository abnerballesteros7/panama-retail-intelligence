# Stage 7 — PRI AI Usage & Billing: arquitectura de consumo y costos

**Fecha:** 1 de diciembre de 2026  
**Estado:** arquitectura base; medición de uso en memoria implementada en Stage 7.29 y protección de datos de proveedor incorporada en Stage 7.30. No implementa cobros, no crea tablas ni modifica Supabase.

**Implementaciones relacionadas:**
- [Stage 7.29 — medición de uso de PRI AI](stage-7-29-pri-ai-usage-metering-2026-12-02.md)
- [Stage 7.30 — política de datos de PRI AI](stage-7-30-pri-ai-customer-data-policy-gate-2026-12-02.md)

## Estado técnico actual

- `ProviderUsage` normaliza los contadores reportados por Gemini por llamada/modelo.
- El adaptador conserva métricas de respuestas de texto y de solicitudes de herramientas.
- El orquestador suma rondas, síntesis final y fallback; los intentos sin métricas quedan marcados como desconocidos.
- `usage_complete` describe la integridad de los contadores obligatorios. `billing_ready` permanece siempre falso.
- No existe catálogo de precios ejecutable, estimador monetario, ledger, cuotas, reservas, persistencia ni facturación.
- El envío de contexto comercial a Gemini está bloqueado por defecto. Solo se permite con la declaración administrativa `PRI_AI_DATA_PROCESSING_TIER=standard_paid`; PRI no puede verificar automáticamente el nivel real de la cuenta.


## 1. Objetivo

Construir un sistema central para medir, limitar y controlar el costo de PRI AI por organización. El modelo comercial elegido es una **cuota compartida por organización**: los usuarios y sucursales autorizados de una misma organización consumen una bolsa común; una organización nunca puede utilizar la cuota de otra.

PRI será responsable de la relación con el proveedor de IA. Los supermercados no necesitarán una API key propia ni una cuenta de proveedor para utilizar PRI AI.

## 2. Decisión de medición: tokens observables y créditos de consumo

PRI registrará los tokens reales reportados por el proveedor, separados por categoría cuando estén disponibles:
- tokens de entrada;
- tokens de salida;
- tokens de entrada en caché;
- tokens de razonamiento/pensamiento, si el proveedor los informa;
- modelo y proveedor utilizados.

Sin embargo, **la cuota comercial no debe ser un simple contador de tokens sumados**. Un token de entrada, uno de salida, uno en caché y los tokens de distintos modelos pueden tener precios diferentes. Si PRI vende la misma cantidad nominal de tokens para todos los modelos, puede perder margen o crear una asignación injusta.

Propuesta: cada plan incluye una bolsa de **créditos PRI AI** compartida por organización. Los créditos se calculan a partir del costo del proveedor medido con un catálogo de precios versionado. El panel también muestra tokens de entrada/salida para que el cliente entienda su actividad. El costo interno del proveedor se mantiene separado del consumo comercial y de los importes facturados.

No se fijan todavía equivalencias, precios, cantidades de créditos ni márgenes. Esos valores requieren validar los modelos habilitados, tarifas oficiales, impuestos, moneda, facturación y estrategia comercial.

## 3. Flujo de una solicitud

1. **Autenticación y autorización:** PRI obtiene el principal desde la sesión existente y vuelve a validar la organización activa y los permisos. Nunca confía en organization_id enviado por el navegador, el prompt o el LLM.
2. **Preflight de cuota:** el servidor calcula la organización propietaria de la solicitud, consulta el período de cuota y comprueba que la organización esté activa y tenga saldo suficiente.
3. **Reserva atómica:** crea una reserva de créditos para evitar que dos solicitudes simultáneas gasten el mismo saldo. La operación debe ser transaccional/atómica y tener clave de idempotencia.
4. **Ejecución del proveedor:** PRI llama al adaptador registrado (Gemini inicialmente). Cada ronda del modelo, incluidas rondas que solicitan herramientas, debe aportar su propio uso para sumar el consumo de toda la interacción.
5. **Liquidación:** al terminar, PRI suma el uso reportado por todas las rondas, calcula costo con la versión de tarifas aplicable y liquida la reserva. La cuota se descuenta una sola vez.
6. **Registro y respuesta:** guarda un evento de consumo auditable y devuelve la respuesta. El usuario no recibe secretos ni detalles internos sensibles.

## 4. Eventos y estados

Cada interacción tendrá un identificador único y un registro principal de uso. Los campos conceptuales mínimos:

- id de interacción e idempotency_key;
- organization_id derivado por el servidor;
- user_id autenticado;
- sucursal/alcance solicitado, si aplica y fue autorizado;
- proveedor, modelo y versión del catálogo de precios;
- tokens de entrada/salida/caché/razonamiento, si están disponibles;
- costo de proveedor y moneda;
- créditos reservados, liquidados y liberados;
- estado: reserved, completed, failed, usage_unknown, released;
- fecha de inicio/fin, latencia y código de error normalizado;
- metadatos técnicos mínimos, sin prompt completo por defecto ni secretos.

Los eventos serán inmutables o corregibles mediante eventos compensatorios auditables. No se editará el historial para ocultar consumo.

## 5. Manejo de fallos y consistencia

- Si falla la autenticación, autorización o preflight, no se llama al proveedor ni se consume cuota.
- Si la reserva no puede confirmarse, no se inicia la llamada.
- Si falla antes de enviar la solicitud al proveedor, se libera la reserva.
- Si el proveedor reporta uso aunque la respuesta final falle, se liquida el costo verificable.
- Si el proveedor pudo haber procesado la solicitud pero no devuelve métricas de uso, se marca usage_unknown; no se inventa un número de tokens ni se carga al cliente un consumo no verificado. Se conserva la reserva temporal según una política de conciliación y se genera una alerta operativa.
- La recuperación de reservas abandonadas debe ser conservadora, idempotente y con trazabilidad.
- Reintentos y fallback de modelo cuentan como llamadas independientes: cada intento que alcance al proveedor puede generar costo.
- Los límites de solicitudes por minuto/día y la cuota de créditos son controles distintos.

## 6. Arquitectura propuesta

- **Usage Meter:** normaliza metadatos de uso de cada proveedor.
- **Pricing Catalog:** precios versionados por proveedor, modelo, modalidad de token y fecha de vigencia; nunca valores inventados ni precios codificados sin fuente.
- **Cost Engine:** convierte uso normalizado en costo estimado/verificado.
- **Quota Manager:** aplica cuota compartida, reservas atómicas, límites y período por organización.
- **Usage Ledger:** historial auditable de reservas, liquidaciones, liberaciones y ajustes.
- **Billing Layer:** relaciona consumo, plan, excedentes, facturas y pagos; no debe confundirse el registro técnico de uso con una factura emitida.
- **Super Admin Console:** visión global de consumo, costos, fallos, límites y margen.
- **Organization Usage View:** vista de consumo agregado para Owner y usuarios autorizados, sin revelar costos internos ni datos de otras organizaciones.

## 7. Límites y controles

- La organización se resuelve en el backend desde la identidad y membresía autorizadas.
- La cuota pertenece a la organización, no a una sucursal ni al usuario individual.
- Los usuarios/sucursales solo pueden consultar su propio consumo según permisos.
- El Super Admin puede consultar métricas globales.
- La API key del proveedor vive únicamente en Secrets/entorno servidor; nunca en navegador, logs, base de datos en texto claro ni respuestas.
- Se aplican límites de longitud de prompt, rondas, herramientas, tiempo, solicitudes concurrentes y gasto.
- Los cálculos de PRI Intelligence que no llamen a un LLM no consumen créditos de IA generativa; sus costos de infraestructura se miden por separado.
- El contenido de prompts/respuestas no se almacena en el ledger de uso por defecto. Se guardan métricas y metadatos mínimos.

## 8. Modelo de datos futuro (conceptual, no migración)

Tablas candidatas, sujetas a diseño detallado y revisión RLS:
- pri_ai_plans: planes y asignación de créditos/cuotas.
- pri_ai_quota_periods: asignación por organización y período.
- pri_ai_usage_events: interacción, identidad, modelo, tokens, estado y costo.
- pri_ai_credit_ledger: movimientos inmutables de reserva, liquidación, liberación y ajuste.
- pri_ai_pricing_catalog: tarifas por modelo y tipo de token con fuente y vigencia.

Antes de crear tablas se debe revisar si existe una estructura de planes/configuración reutilizable, cómo se relacionan organizaciones y membresías, y qué políticas RLS/funciones atómicas se requieren. Las tablas no se crean en Supabase Principal como parte de esta fase.

## 9. Paneles y permisos propuestos

**Super Admin**
- consumo global y por organización;
- tokens por proveedor/modelo;
- costo real/estimado del proveedor;
- créditos asignados, consumidos y disponibles;
- solicitudes fallidas, desconocidas y reservas pendientes;
- margen bruto estimado por organización/plan;
- posibilidad de ajustar cuotas mediante acciones auditadas, con límites y confirmación.

**Owner**
- créditos incluidos en su plan;
- consumo del período y saldo;
- desglose por usuario/sucursal si la política lo permite;
- solicitudes y tendencias de consumo;
- aviso de umbrales y reglas de excedentes.

Los demás roles verán solo el resumen que permita su permiso; no podrán administrar planes ni cuotas.

## 10. Entrega por etapas

1. **Contratos de medición:** implementado parcialmente con `ProviderUsage`; faltan contratos de tarifas, créditos y períodos.
2. **Medición offline:** implementada con pruebas simuladas de múltiples rondas, tool calls, síntesis final, fallback y ausencia de métricas.
3. **Integración controlada:** adaptador Gemini y orquestador devuelven métricas por interacción; no hay persistencia ni llamadas reales en CI.
4. **Protección de datos:** gate fail-closed documentado en Stage 7.30; requiere confirmación manual del Standard Paid Tier antes de enviar contexto comercial.
5. **Catálogo de precios y Cost Engine:** pendiente; necesita tarifas oficiales versionadas y validación de todos los contadores facturables.
6. **Persistencia y cuota:** pendiente; esquema, funciones transaccionales, idempotencia, RLS y pruebas cross-tenant en base de pruebas aislada.
7. **Paneles:** vistas Super Admin y Owner pendientes.
8. **Piloto y facturación:** validar tarifas, límites, excedentes, conciliación con facturas del proveedor y condiciones comerciales antes de cobrar clientes.

## 11. Criterios de aceptación antes de cobrar

- No es posible consumir cuota de otra organización.
- Solicitudes concurrentes no sobrepasan el saldo por carreras.
- Cada ronda, reintento y fallback se contabiliza sin duplicar eventos.
- Los eventos son idempotentes y auditables.
- Los tokens y costos se basan en metadatos y tarifas verificables.
- Los casos sin usage metadata no se convierten en consumo inventado.
- Los errores liberan o concilian reservas de forma segura.
- Owner y Super Admin solo ven el alcance permitido.
- Se prueban permisos y RLS en entorno aislado, nunca contra Supabase Principal.
- No se habilita cobro automático hasta conciliar el costo de PRI con el estado de cuenta del proveedor.

## 12. Fuera del alcance de este documento

No se implementan todavía cuotas reales, cobros, facturas, pagos, excedentes, tablas, migraciones, cambios de proveedor ni modificaciones de producción. Este documento establece el diseño que se revisará antes de implementar esos componentes.
