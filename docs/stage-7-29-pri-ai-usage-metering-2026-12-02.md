# Stage 7.29 — medición de uso de PRI AI

**Estado:** instrumentación de uso implementada en adaptadores y orquestador; sin persistencia, cuotas ni cobros.  
**Fecha:** 2 de diciembre de 2026.

## Objetivo

Capturar los contadores reales de tokens reportados por el proveedor en cada llamada del modelo, incluidas rondas que solicitan herramientas y ejecuciones con un modelo alternativo. La medición prepara la futura conciliación de costos por organización sin activar facturación.

## Implementación

- Se añade el contrato neutral `ProviderUsage` con proveedor, modelo, tokens de entrada, salida, caché, razonamiento, entrada de herramientas y total.
- El adaptador Gemini normaliza `usage_metadata` del SDK `google-genai` y lo adjunta tanto a respuestas de texto como a respuestas que solicitan herramientas.
- Los campos ausentes, negativos, booleanos o mal tipados permanecen desconocidos; nunca se convierten en cero. Los contadores opcionales conservan su propia cobertura.
- El orquestador acumula cada respuesta del proveedor durante el ciclo de herramientas y durante el fallback de modelo.
- Si una llamada falla después de entrar al adaptador, se registra un intento de uso desconocido. Si una respuesta exitosa no trae métricas, se registra como respuesta sin uso reportado.
- La respuesta completada de PRI AI incluye un resumen agregado, desglose por llamada, cobertura de campos y estado `complete`, `partial`, `unknown` o `unavailable`.
- `usage_complete` solo es verdadero cuando todas las llamadas observadas tienen los contadores obligatorios (entrada, salida y total) y no existen intentos/respuestas sin uso reportado. `billing_ready` permanece siempre falso: todavía no hay tarifas, ledger persistente ni mecanismo de cobro.

## Límites

- No se calcula costo monetario ni créditos: faltan un catálogo de tarifas versionado y una decisión comercial aprobada.
- No se guarda el uso en Supabase, no hay cuotas, reservas, ledger ni paneles de consumo.
- Los intentos que fallan antes de devolver metadatos quedan marcados como desconocidos; no se inventa su consumo.
- El resumen en memoria no sustituye un ledger durable ni conciliación con facturas del proveedor.
- No se almacena prompt, respuesta, datos comerciales ni secretos en el resumen de uso.
- No se ejecutan llamadas reales a Gemini en CI; las pruebas usan respuestas simuladas y no consumen cuota.

## Referencia del proveedor

La documentación del SDK Python de Google Gen AI expone `GenerateContentResponse.usage_metadata` y los contadores `prompt_token_count`, `candidates_token_count`, `cached_content_token_count`, `thoughts_token_count`, `tool_use_prompt_token_count` y `total_token_count`. Se usa la representación snake_case del SDK Python.

## Resultado esperado

PRI AI puede devolver contadores de uso reportados por Gemini para una interacción, pero **no puede facturar ni descontar cuota todavía**. La medición es un prerrequisito técnico; el cobro seguirá bloqueado hasta implementar persistencia, tarifas verificables, reservas atómicas, RLS, conciliación y aprobación comercial.
