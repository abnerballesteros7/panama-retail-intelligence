# Stage 7.27 — pipeline de evaluación y capacidad de PRI AI Core

**Estado:** integración de código completada y fusionada el 2026-12-02 mediante PR #106 (`45a9fc8f398b42f16195786bbc7ac81cc3908ad2`). CI #541 y #542 finalizaron correctamente: 458 pruebas Python + 46 subpruebas, build de imagen de producción, build PostgreSQL 17 y suite pgTAP aprobados. Esta etapa conecta el adaptador de persistencia creado en 7.26 con el pipeline de pronóstico y habilita una capacidad de consulta de solo lectura en PRI AI Core.

## 1. Integración con el pipeline

Se incorpora `run_and_persist_calendar_assortment_forecast(...)` como punto de entrada explícito para ejecutar el pipeline condicionado por calendario, surtido y cobertura y, únicamente cuando devuelve `experimental_forecast`, guardar la evaluación mediante `persist_evaluation_artifact`.

- Reutiliza `run_calendar_assortment_forecast`; no duplica la lógica analítica.
- Recibe el cliente Supabase autenticado del usuario que invoca el flujo.
- No recibe ni permite sobrescribir `organization_id` o `created_by`; PostgreSQL deriva ambos valores.
- Reenvía identificadores de procedencia solo cuando el caller los proporciona. Los campos desconocidos permanecen como `unknown`.
- Devuelve el ID del artefacto persistido y la huella del resultado.
- Si el calendario, surtido o cobertura no habilitan el pronóstico, devuelve `evaluation_artifact.status = skipped` y no llama a Supabase.
- Toda persistencia de artefactos experimentales exige `allow_experimental_persistence=True`; por defecto se omite la escritura para cualquier clasificación de evidencia. Este opt-in solo permite una evaluación experimental, no una aprobación operativa.
- Si la escritura falla, la excepción de persistencia se propaga; no se informa falsamente que el artefacto fue guardado.

Este punto de entrada no descarga ni inventa datos. El caller sigue siendo responsable de obtener y autorizar la serie diaria y de aportar evidencia operativa válida.

## 2. Capacidad de PRI AI Core

Se registra `read_forecast_evaluation_artifacts` en el `CAPABILITY_REGISTRY` de código confiable.

Contrato:
- Alcance: `branch`.
- Permiso: `intelligence.evaluations.read`.
- Argumento obligatorio: `branch_id`.
- Argumentos opcionales: `product_id`, `limit` (1–50; predeterminado 10).
- Consulta: `public.intelligence_evaluation_artifacts`, solo SELECT.
- El backend reautentica al usuario y comprueba el permiso para la sucursal exacta; RLS vuelve a aplicar el aislamiento en PostgreSQL.
- Super Admin no recibe esta capacidad de datos de clientes, coherente con la política de lectura alojada.
- La respuesta incluye métricas, huellas, procedencia y limitaciones para que PRI AI pueda explicarlas sin afirmar que los identificadores prueban la autenticidad de la fuente.

La herramienta `get_forecast_evaluation_artifacts` se añade a la lista permitida de Gemini. Solo se publica para sesiones con `intelligence.evaluations.read` en al menos una sucursal. Su ejecución delega en la capacidad registrada. No se incorpora ninguna herramienta de escritura al LLM; las escrituras solo se realizan desde el flujo de aplicación mediante el adaptador autenticado.

## 3. Pruebas añadidas

- Pipeline: persiste una evaluación elegible, omite la escritura cuando la evidencia no permite pronosticar y reenvía únicamente la procedencia explícita.
- PRI AI Core: registro de capacidad, lectura en sucursal autorizada, denegación por permiso, rechazo de argumentos desconocidos y de booleanos como IDs.
- Tools Engine: publicación de la herramienta solo para roles con permiso, delegación a la capacidad y confirmación de que el motor continúa sin herramientas de escritura.

## 4. Límites que permanecen

- La integración es un punto de entrada de aplicación; todavía no está invocada por la interfaz Streamlit ni por un job de evaluación productivo.
- No se han insertado artefactos de producción. La tabla alojada continúa sin datos de evaluación confirmados.
- No se ha integrado una fuente POS/ERP autenticada ni se ha demostrado la completitud histórica.
- Los pronósticos siguen siendo experimentales y no habilitan compras, reposición ni decisiones comerciales automáticas.
- La vista de historial del dashboard se implementa en Stage 7.28; en el cierre de Stage 7.27 todavía no estaba conectada.
- No se ha habilitado escritura de evaluaciones desde Gemini ni se ha introducido `service_role` en el cliente.

## 5. Criterios de aceptación

1. La suite Python y los checks de PostgreSQL/pgTAP permanecen verdes.
2. La capacidad solo consulta el branch autorizado y no devuelve registros de otro tenant.
3. Los roles sin `intelligence.evaluations.read` no reciben la herramienta y tampoco pueden ejecutarla.
4. El pipeline nunca intenta persistir un resultado `not_forecastable`.
5. El pipeline usa exclusivamente el cliente autenticado y la RPC existente de Stage 7.26.
6. La documentación distingue código integrado, despliegue alojado, ejecución desde UI y evaluación comercial real.

**Resultado:** los criterios de integración de código y CI quedaron satisfechos con PR #106. La aceptación de UI, la ejecución con un usuario real autorizado y la incorporación de evaluaciones basadas en datos POS/ERP auténticos permanecen pendientes y no forman parte del cierre de esta integración.

No se requiere una nueva migración Supabase para esta etapa: utiliza la tabla, RPC, RLS y permisos ya desplegados en Stage 7.25–7.26.
