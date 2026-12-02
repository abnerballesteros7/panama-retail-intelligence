# PRI Intelligence — procedencia del artefacto de evaluación (etapa 7.24)

**Estado:** implementado en contrato Python experimental; pendiente de CI y revisión  
**Fecha:** 2026-12-02  
**Alcance:** reunir las tres huellas de evaluación con identificadores explícitos de código y entorno.

## 1. Contrato

`build_evaluation_artifact(result, ...)` crea un sobre de procedencia que referencia:

- `dataset_fingerprint`: serie normalizada evaluada;
- `evaluation_fingerprint`: configuración/metodología aplicada;
- `result_fingerprint`: resultado y métricas generadas;
- `source_revision`: commit Git proporcionado explícitamente;
- `dependency_lock_sha256`: SHA-256 del archivo de dependencias bloqueadas;
- `runtime_python`: versión Python observada y proporcionada por el caller;
- `container_image_digest`: digest inmutable de la imagen ejecutada.

Los cuatro últimos identificadores son entradas explícitas. El módulo no consulta Git, el sistema operativo, el registro de contenedores ni el filesystem para inferirlos.

## 2. Desconocidos y completitud

Los valores omitidos se conservan como `unknown`. El sobre marca:

- `partial`: uno o más identificadores de ejecución desconocidos;
- `complete`: los cuatro identificadores fueron proporcionados y pasaron validación de formato.

`complete` significa únicamente que el contrato recibió identificadores con formato válido; no demuestra que sean auténticos, que correspondan al proceso real o que hayan sido verificados de forma independiente. El campo `identifier_trust` deja explícita esa limitación.

## 3. Huella del artefacto

El SHA-256 del artefacto cubre el schema, las tres huellas de evaluación, los cuatro identificadores de ejecución, el estado de completitud, los campos faltantes y la clasificación de confianza. Usa JSON UTF-8, claves ordenadas y separadores compactos. La propia huella queda fuera del payload que resume.

El sobre no almacena el dataset original ni el código/paquetes. Tampoco es una firma digital, un certificado de procedencia, un SBOM, una attestación de build ni una garantía de reproducibilidad bit a bit.

## 4. Situación actual del repositorio

- `requirements.txt` contiene versiones directas fijadas, pero no identifica el árbol completo de dependencias transitivas.
- No se declara un `dependency_lock_sha256` hasta generar y revisar un lockfile reproducible.
- El Dockerfile usa `python:3.14.10-slim` como etiqueta base, no un digest inmutable; por eso el digest de imagen debe permanecer `unknown` hasta que el proceso de build lo publique.
- El commit debe inyectarse desde el pipeline de build/deploy; el módulo no adivina la revisión activa.
- La versión Python solo se registra cuando el caller la proporciona desde el entorno de ejecución.

## 5. Uso futuro y límites de confianza

El contrato prepara un registro persistible, pero todavía no persiste artefactos en Supabase ni cambia el dashboard. Antes de persistirlo deben definirse tenant ownership, branch scope, RLS, permisos de lectura, retención, auditoría e idempotencia.

La autenticidad POS/ERP, cobertura histórica, evidencia de disponibilidad física, evaluación del modelo y aprobación operativa siguen siendo controles independientes. Este sobre no habilita pronósticos comerciales ni recomendaciones de compra/reposición.

## 6. Pruebas

Se cubren estado parcial con desconocidos, contrato completo, estabilidad de la huella, sensibilidad a la revisión, referencias a las tres huellas previas y rechazo de identificadores mal formados.
