# PRI AI — modo demostración seguro de la burbuja (4 dic 2026)

## Objetivo

Permitir probar el chat flotante, el dictado y la lectura en voz alta cuando el
proyecto Gemini está en nivel gratuito o su nivel de tratamiento de datos no
está verificado, sin transmitir contexto comercial.

## Comportamiento

- La burbuja sigue exigiendo una identidad autenticada y conserva el historial
  acotado por usuario.
- Cuando falta la clave Gemini o \`PRI_AI_DATA_PROCESSING_TIER\` no es
  \`standard_paid\`, la interfaz muestra el aviso **MODO DEMOSTRACIÓN SEGURO**.
- En ese camino se renderizan los controles de voz y el formulario de chat.
- Las respuestas proceden de reglas locales deterministas y texto ilustrativo.
  No se consulta Supabase para obtener datos de negocio, no se cargan ajustes
  globales de modelo y no se llama al proveedor Gemini.
- Las respuestas identifican expresamente que son simuladas y que no se
  consultaron datos reales.
- El dictado sigue sujeto al soporte y permisos del navegador; la lectura en
  voz alta sigue siendo iniciada por el usuario.

## Modo conectado

Solo cuando la clave esté configurada y el administrador haya verificado las
condiciones aplicables de Standard Paid se utiliza el flujo existente de PRI AI:
ajustes globales, orquestador, autorización, herramientas permitidas y RLS.
Este cambio no modifica ni eleva \`PRI_AI_DATA_PROCESSING_TIER\`.

## Límites de la demostración

- No es un LLM ni una prueba de precisión analítica.
- No devuelve cifras de ventas, inventario, márgenes ni resultados de clientes.
- No es una certificación de seguridad, aceptación de piloto ni habilitación
  comercial.
- No se ha validado el micrófono/TTS en todos los navegadores reales.
- No requiere una migración Supabase, facturación Gemini ni servicios pagados.

## Validación

Las pruebas unitarias comprueban que las respuestas de demostración son
deterministas, se identifican como simuladas y no afirman haber leído datos.
