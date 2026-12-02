# Stage 7.30 — protección de datos comerciales enviados a PRI AI

**Estado:** protección fail-closed implementada; PRI AI queda bloqueado para solicitudes a Gemini mientras el nivel de tratamiento no esté confirmado.  
**Fecha:** 2 de diciembre de 2026.

## Motivo

La página oficial de precios de Gemini Developer API diferencia explícitamente el tratamiento del contenido:

- **Free Tier:** Google indica que el contenido puede utilizarse para mejorar sus productos.
- **Standard Paid Tier:** Google indica que el contenido no se utiliza para mejorar sus productos. La opción Contributor es una excepción documentada y no queda aprobada por esta configuración.

PRI AI construye contexto con identidad, permisos y datos comerciales de las organizaciones. Por tanto, no debe enviar información de clientes a un proyecto Gemini cuyo nivel de tratamiento sea gratuito o desconocido.

Fuente oficial: https://ai.google.dev/gemini-api/docs/pricing/

## Protección implementada

- La nueva configuración de servidor `PRI_AI_DATA_PROCESSING_TIER` admite únicamente el valor habilitante `standard_paid` (Standard Paid Tier); cualquier valor ausente, vacío, `unverified` o `free` bloquea la llamada al proveedor.
- El valor predeterminado es `unverified`. No se activa ninguna facturación ni se cambia el plan de Google.
- El backend aplica la condición antes de crear el adaptador o enviar contexto al modelo. La interfaz también informa que PRI AI está pausado por protección de datos.
- El punto de entrada Docker solo reenvía la variable mediante su allowlist explícita.
- README y ejemplos locales/Docker dejan el valor en `unverified`.

## Límite importante de la confirmación

`PRI_AI_DATA_PROCESSING_TIER = "standard_paid"` es una declaración operativa del administrador después de revisar el proyecto en Google AI Studio. PRI no puede consultar ni verificar automáticamente el nivel de facturación del proyecto. No debe establecerse en `standard_paid` por conveniencia ni como forma de probar la interfaz.

## Consecuencias operativas

- El resto de PRI (autenticación, Workspace, importaciones, reportes y PRI Intelligence determinista) puede seguir funcionando.
- PRI AI no llama a Gemini mientras la condición no esté satisfecha.
- Las pruebas automatizadas usan dobles y no hacen llamadas reales ni consumen cuota.
- No se envían datos de clientes a Gemini Free Tier.
- El bloqueo se aplica en backend, por lo que no depende de que la interfaz oculte el chat.

## Alcance fuera de esta entrega

- No se compra ni activa un plan pagado.
- No se crea una clave nueva ni se cambia la clave existente.
- No se modifican Supabase, RLS, permisos ni tablas.
- No se habilita facturación a clientes de PRI.
- No se sustituye una revisión contractual/legal de tratamiento de datos ni un acuerdo de procesamiento de datos cuando sea necesario.

## Criterios de aceptación

1. Sin configuración de nivel, la llamada al proveedor no ocurre.
2. Con `free`, la llamada al proveedor no ocurre.
3. Solo con `standard_paid` la orquestación permite continuar al proveedor.
4. La interfaz presenta el estado protegido mientras el nivel no esté confirmado.
5. Docker conserva la configuración mediante la allowlist, sin exponer secretos adicionales.
6. Ninguna prueba requiere una API key real ni una solicitud de Gemini.
