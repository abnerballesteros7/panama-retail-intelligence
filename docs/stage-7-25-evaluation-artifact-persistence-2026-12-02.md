# Stage 7.25 — Persistencia de artefactos de evaluación

Fecha: 2026-12-02

## Objetivo

Persistir artefactos experimentales de evaluación de pronósticos con identidad reproducible y aislamiento por organización/sucursal. Esta migración se propone en GitHub para revisión y CI; no se aplica a Supabase alojado.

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
- No se agrega RPC de escritura ni integración de dashboard en esta etapa.

## Límites de confianza

La persistencia no autentica POS/ERP, no verifica de forma independiente los identificadores suministrados, no certifica precisión ni garantiza reconstrucción bit a bit. SHA-256 detecta cambios del contenido canonicalizado; no demuestra quién originó los datos. Los gates de autenticidad de fuente, cobertura histórica, disponibilidad física, evaluación del modelo y aprobación operativa siguen separados.

## Validación

La suite pgTAP cubre permisos por rol, RLS, aislamiento entre tenants, privilegios de escritura, inmutabilidad y FK compuesta. La migración se incorpora al contenedor PostgreSQL aislado de CI. No se aplicó a producción.
