# PRI Intelligence — procedencia del artefacto de evaluación (etapa 7.24)

**Fecha:** 2 de diciembre de 2026  
**Estado:** contrato implementado en el motor experimental; no existe todavía una atestación de build.  
**Alcance:** vincular cada resultado experimental con metadatos explícitos de código y entorno sin inventar información ausente.

## 1. Contrato

`forecast_product_demand` acepta opcionalmente `build_provenance`, un objeto con estos campos:

- `source_revision`: SHA-1/SHA-256 hexadecimal del commit de código.
- `dependency_lock_sha256`: digest SHA-256 de un lockfile completo.
- `dependency_manifest_sha256`: digest SHA-256 de un manifiesto de dependencias, por ejemplo `requirements.txt`.
- `runtime_image_digest`: digest OCI/Docker con formato `sha256:<64 hex>`.
- `python_version`: versión exacta de Python.

Los campos ausentes se conservan como `unknown`. No se infiere el commit desde el nombre de una rama, no se supone que `requirements.txt` sea un lockfile y no se calcula un digest de imagen a partir de una etiqueta mutable.

## 2. Declaración frente a verificación

El resultado incluye `build_provenance` con:

- `status`: `unknown` o `partially_declared`;
- `claims_verified: false`;
- `attestation: none`;
- `metadata_source: caller_supplied_unverified`.

Los valores declarados son afirmaciones del caller, no hechos verificados. La validación de formato evita metadatos mal formados, pero no demuestra que el commit, lockfile, imagen o runtime correspondan realmente al proceso que ejecutó el cálculo.

## 3. Integridad del resultado

La canonicalización `pri_forecast_result_v1` ahora incluye el objeto `build_provenance`. Por tanto, una diferencia en los metadatos declarados cambia la huella del resultado. La huella sigue sin autenticar el origen de los datos ni certificar el entorno.

## 4. Reproducción exacta: requisitos externos pendientes

Para reconstruir una ejecución deben conservarse, fuera de esta huella:

1. Los datos autorizados exactos y su contexto de confianza.
2. El commit inmutable y el código fuente correspondiente.
3. Un lockfile completo con versiones transitivas y hashes de paquetes.
4. La imagen de ejecución identificada por digest, no solo por tag.
5. La versión/runtime de Python y las dependencias del sistema operativo.
6. Los parámetros de evaluación y el resultado exportado.

El repositorio fija dependencias directas en `requirements.txt`, pero no dispone actualmente de un lockfile completo. Por eso, `dependency_lock_sha256` debe permanecer `unknown` hasta que exista uno. Tampoco se declara reproducibilidad bit a bit entre entornos.

## 5. Seguridad y límites

- Metadatos desconocidos nunca se rellenan con valores supuestos.
- Los campos no admitidos y formatos inválidos se rechazan.
- Los metadatos de build no pueden elevar el nivel de autenticidad POS/ERP.
- No se crean secretos, tablas, migraciones, buckets, integraciones ni almacenamiento.
- No se modifica Supabase ni producción.
- El pronóstico continúa como `experimental_baseline`; no habilita PRI AI, recomendaciones ni decisiones comerciales.

## 6. Pruebas

Se cubren valores desconocidos por defecto, aceptación de declaraciones bien formadas, sensibilidad de la huella de resultado a cambios de procedencia y rechazo de campos/formats inválidos.
