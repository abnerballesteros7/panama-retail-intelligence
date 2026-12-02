# Stage 7.25 — Persistencia de artefactos de evaluación

Fecha de diseño e implementación: 2026-12-02

## Estado actual verificado

**La estructura de persistencia está desplegada en el proyecto Supabase conectado; la integración con el pipeline de evaluación y el dashboard sigue pendiente.**

- PR [#84](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/84) fusionada.
- Historial remoto de Supabase: migración `intelligence_evaluation_artifact_persistence`, versión `20261202001231`.
- `public.intelligence_evaluation_artifacts` existe con 20 columnas.
- RLS está habilitado; propietario actual: `postgres`.
- Los clientes `authenticated` tienen lectura autorizada y no tienen escritura directa.
- `service_role` es el único rol de aplicación con privilegios de escritura.
- El trigger de inmutabilidad rechaza UPDATE y DELETE.
- No se ha conectado todavía un proceso servidor seguro que inserte resultados de evaluación. La tabla no contiene artefactos operativos de evaluación en este momento.

La descripción original de PR #84 indicaba que la migración se proponía para CI y no se aplicaba al proyecto alojado. El historial remoto posterior confirma que sí fue aplicada después de fusionar el PR; este documento registra el estado actual verificado, no el alcance histórico del texto de la PR.

## Objetivo

Conservar artefactos experimentales de evaluación de pronósticos con identidad reproducible y aislamiento por organización/sucursal, sin confundir huellas de integridad con autenticidad de fuente ni precisión comercial.

## Modelo

La tabla `public.intelligence_evaluation_artifacts` conserva:
- Organización y sucursal propietarias.
- Huellas SHA-256 del dataset, configuración de evaluación, resultado y artefacto.
- Modelo seleccionado, horizonte y métricas JSONB.
- Sobre JSONB completo del artefacto.
- Estado de procedencia y confianza declarada de los identificadores.
- Revisión de código, hash del lockfile, versión de Python y digest de imagen cuando fueron declarados.
- Actor opcional y fecha de creación.

Las restricciones validan el formato de huellas y la coherencia entre columnas y el sobre JSONB. La FK compuesta exige que la sucursal pertenezca a la organización indicada.

## Seguridad

- RLS habilitado.
- Lectura autenticada exige acceso a la sucursal y `intelligence.evaluations.read`.
- Owner, Manager y Analyst reciben lectura; Employee no recibe permiso por defecto.
- El permiso se agrega a roles de sistema existentes y a roles de sistema futuros.
- Solo `service_role` recibe escritura. Los clientes autenticados son de solo lectura.
- Trigger append-only rechaza UPDATE y DELETE.
- No se expone un RPC de escritura a clientes ni se incorpora una clave `service_role` al dashboard.

## Límites de confianza

La persistencia no autentica POS/ERP, no verifica de forma independiente los identificadores suministrados, no certifica precisión ni garantiza reconstrucción bit a bit. SHA-256 detecta cambios del contenido canonicalizado; no demuestra quién originó los datos. Los gates de autenticidad de fuente, cobertura histórica, disponibilidad física, evaluación del modelo y aprobación operativa siguen separados.

## Trabajo pendiente

1. Implementar un escritor servidor seguro para insertar artefactos con `service_role` sin exponer esa clave a Streamlit ni al navegador.
2. Conectar el pipeline de evaluación al escritor, con autorización tenant/branch validada antes de persistir.
3. Añadir pruebas de integración de inserción, lectura por roles, aislamiento entre tenants e inmutabilidad usando datos de prueba.
4. Mostrar artefactos y métricas en una interfaz de PRI Intelligence con etiquetas experimentales.
5. Definir retención, límites de tamaño del JSONB y limpieza operativa sin permitir mutaciones de los artefactos históricos.

La tabla desplegada no significa que exista ya una evaluación productiva ni habilita pronósticos comerciales. La autenticidad POS/ERP, cobertura histórica, evidencia de disponibilidad física, evaluación del modelo y aprobación operativa siguen siendo controles independientes.
