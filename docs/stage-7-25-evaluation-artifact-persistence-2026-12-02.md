# Stage 7 — Persistencia de artefactos de evaluación

Fecha de implementación: 2026-12-02

## Objetivo

Persistir artefactos experimentales de evaluación de pronósticos con identidad reproducible y aislamiento por organización/sucursal.

## Estado de despliegue

El PR [#84](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/84) incorporó la migración, el esquema de pruebas pgTAP y la ejecución en CI. Después del merge, la migración se aplicó al proyecto Supabase alojado y quedó registrada como `20261202001231_intelligence_evaluation_artifact_persistence`.

La verificación posterior en Supabase confirmó:
- Existe `public.intelligence_evaluation_artifacts`.
- La tabla contiene 20 columnas y tiene RLS habilitado.
- La política de lectura, el permiso `intelligence.evaluations.read` y el trigger de inmutabilidad están presentes.
- La integración con dashboard/flujo de evaluación y las inserciones con datos de evaluación reales todavía no se han implementado.

La descripción del PR #84 indicaba correctamente que el PR no aplicaba por sí mismo la migración alojada. Esta documentación refleja el estado posterior al despliegue manual y no debe confundirse con el estado en el momento de crear el PR.

## Modelo

La tabla conserva:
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
- Un trigger append-only rechaza UPDATE y DELETE.
- No existe todavía una RPC autenticada de escritura ni integración con el dashboard. No se debe introducir una escritura desde el cliente usando una clave privilegiada.

## Límites de confianza

La persistencia no autentica POS/ERP, no verifica de forma independiente los identificadores suministrados, no certifica precisión ni garantiza reconstrucción bit a bit. SHA-256 detecta cambios del contenido canonicalizado; no demuestra quién originó los datos.

Los gates de autenticidad de fuente, cobertura histórica, disponibilidad física, evaluación del modelo y aprobación operativa siguen separados. El despliegue de la tabla no habilita pronósticos comerciales ni demuestra precisión.

## Validación

El PR #84 integró la migración y la prueba pgTAP en el contenedor PostgreSQL 17 de CI. La validación alojada posterior confirmó la existencia de la tabla, RLS, política, permiso y trigger. No se han insertado artefactos de evaluación de producción ni se ha integrado el flujo de escritura.
