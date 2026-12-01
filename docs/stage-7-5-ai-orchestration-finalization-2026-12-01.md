# Stage 7.5 — Cierre seguro de la orquestación multi-ronda

**Fecha:** 1 de diciembre de 2026  
**Estado:** implementación en revisión; no desplegada.

## Problema observado

Una solicitud que requería varias consultas podía ejecutar hasta tres rondas del modelo y cinco llamadas a herramientas. Si la tercera ronda terminaba solicitando herramientas, el backend ejecutaba las llamadas permitidas y luego lanzaba un error genérico de demasiados pasos, sin dar al modelo una oportunidad final de resumir los resultados que ya estaban disponibles.

## Cambio

Al agotarse las rondas ordinarias, PRI AI realiza una única ronda adicional de síntesis:

- Reutiliza el historial de la solicitud y las respuestas/errores de herramientas ya ejecutadas.
- Envía una solicitud sin definiciones de herramientas.
- Instruye al modelo a no solicitar nuevas consultas y a declarar cualquier información faltante.
- Si el proveedor vuelve a solicitar herramientas o no devuelve texto, se devuelve un error controlado.
- El límite original de cinco llamadas y tres rondas con herramientas no aumenta.

## Seguridad y límites

- No se ejecutan herramientas durante la síntesis final.
- No se amplían permisos, scopes ni datos disponibles.
- Las herramientas siguen reautenticando y autorizando cada ejecución.
- No se introduce SQL, ejecución arbitraria, escrituras ni acceso nuevo a Supabase.
- La síntesis solo puede usar los resultados presentes en el historial de esa solicitud.
- No garantiza que cualquier solicitud compleja pueda completarse; consultas demasiado amplias pueden seguir requiriendo división.

## Pruebas

- Tres rondas con llamadas a herramientas seguidas de síntesis final exitosa.
- La solicitud final se envía con herramientas deshabilitadas.
- Una nueva solicitud de herramienta durante la síntesis se rechaza y no se ejecuta.
- Se mantiene el cierre del cliente del proveedor.

## No incluido

Este cambio no agrega análisis multi-sucursal, nuevas herramientas, pronósticos, consultas paralelas ni acceso a datos adicionales. Tampoco demuestra por sí mismo la causa exacta de la captura en producción; corrige el camino de agotamiento de rondas identificado en el código.
