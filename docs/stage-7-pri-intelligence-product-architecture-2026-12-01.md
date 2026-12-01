# Stage 7 — PRI Intelligence: inteligencia comercial predictiva

**Fecha:** 1 de diciembre de 2026  
**Estado:** propuesta de producto y arquitectura para revisión; no representa capacidades implementadas ni certificación de producción.

## 1. Visión

Evolucionar PRI desde una plataforma de consulta y análisis descriptivo hacia una plataforma de inteligencia comercial que ayude a supermercados panameños a anticipar la demanda, detectar riesgos operativos y tomar decisiones mejor fundamentadas.

Stage 7 no consiste en reemplazar PRI AI v1 ni en añadir un chatbot genérico. Construye capacidades analíticas medibles que PRI AI podrá explicar usando exclusivamente datos autorizados.

## 2. Punto de partida verificado

PRI AI v1 ya cuenta con:
- Interfaz conversacional integrada al Workspace.
- Orquestador desacoplado del proveedor y adaptador Gemini.
- Selección global de modelo reservada al Super Admin.
- Security Engine que deriva identidad, organizaciones, sucursales y permisos.
- Herramientas explícitas de consulta de solo lectura; sin SQL arbitrario ni ejecución arbitraria de Python.
- Herramienta de resumen de ventas basada en `daily_sales`.

Limitaciones conocidas del cierre de PRI AI v1:
- No se demostró precisión de agregaciones con ventas positivas en el entorno probado.
- No se completó la validación manual end-to-end de los cinco roles.
- La fuente comercial usada por el resumen de ventas es `daily_sales`; no debe asumirse que `sales` y `sale_items` alimentan esa herramienta.
- No hay evidencia suficiente todavía para afirmar que los datos disponibles permiten pronósticos confiables.

## 3. Objetivo de producto de Stage 7

Entregar una primera capacidad predictiva útil, evaluable y segura para un supermercado:

**Pronóstico de demanda por producto y sucursal**, con horizonte configurable (inicialmente 7 y 14 días), explicación de resultados y métricas de error frente a un conjunto de validación temporal.

El pronóstico será una herramienta de apoyo. No modificará inventario, pedidos, precios ni ventas.

## 4. Casos de uso priorizados

### P0 — Calidad y preparación de datos
1. Confirmar qué tablas y columnas representan ventas diarias válidas.
2. Verificar granularidad, zona horaria/fecha comercial, duplicados, días sin ventas y devoluciones/ajustes si existen.
3. Medir cobertura histórica por producto y sucursal, continuidad y valores atípicos.
4. Determinar si hay suficiente historia positiva para entrenar y evaluar modelos.
5. Definir un conjunto de datos de prueba sintético y reproducible, separado de producción.

### P1 — Pronóstico de demanda
1. Pronosticar unidades diarias por producto y sucursal.
2. Comparar contra baselines sencillos (último valor, promedio móvil y patrón semanal cuando los datos lo permitan).
3. Evaluar con backtesting temporal, nunca con partición aleatoria.
4. Reportar MAE y WAPE; documentar casos donde WAPE no sea interpretable por denominador cero.
5. Mostrar horizonte, fecha de generación, cobertura, modelo/versión y advertencias de calidad.

### P2 — Explicación con PRI AI
1. Exponer resultados agregados mediante herramientas tipadas y de solo lectura.
2. Permitir preguntas como “¿qué productos podrían vender más la próxima semana?”.
3. Responder con cifras, período, sucursal y advertencias trazables.
4. No permitir que el modelo invente cifras ni calcule acceso a partir del prompt.

### P3 — Recomendaciones operativas (posterior)
Recomendaciones de reposición solo cuando PRI tenga datos fiables de inventario actual, stock de seguridad, tiempos de entrega, unidades por empaque y reglas operativas por sucursal. La primera versión no generará órdenes ni cambiará stock.

## 5. Arquitectura propuesta

- **Capa de datos:** consultas agregadas desde fuentes comerciales autorizadas; validar primero si `daily_sales` es la fuente correcta y suficiente.
- **Capa analítica:** módulo Python determinista, independiente del proveedor LLM, para preparación, baselines, backtesting y pronóstico.
- **Capa de persistencia:** decidir después de medir volumen y frecuencia si los resultados se calculan bajo demanda o se guardan en tablas versionadas. No crear migraciones hasta definir retención, claves tenant-safe y RLS.
- **Capa de seguridad:** cada ejecución debe obtener el principal autenticado y permisos efectivos desde el Security Engine; filtrar por organización/sucursal permitida en servidor; no aceptar IDs como autorización; limitar rangos, filas y tiempo de ejecución.
- **Capa PRI AI:** herramienta de lectura que presenta resultados calculados; Gemini redacta explicaciones, pero no es el motor matemático del pronóstico.
- **Observabilidad:** registrar versión de algoritmo, período de datos, alcance autorizado, duración, métricas y errores; nunca secretos ni datos sensibles innecesarios.

## 6. Principios de seguridad y multi-tenant

1. Ninguna consulta predictiva puede cruzar organizaciones o sucursales no autorizadas.
2. No usar service_role para consultas ordinarias de usuario ni para saltarse RLS.
3. No confiar en IDs, filtros o permisos proporcionados por el modelo.
4. Revalidar identidad y autorización en cada herramienta.
5. Resultados, cachés y artefactos deben estar aislados por tenant y alcance autorizado.
6. Las primeras capacidades son estrictamente de solo lectura.
7. Datos de una organización no se usan para entrenar o enriquecer resultados de otra organización sin consentimiento explícito y una decisión de producto/legal independiente.
8. Pruebas y fixtures nunca se ejecutan contra Supabase Principal.

## 7. Fases de entrega

### 7.1 — Descubrimiento y auditoría de datos
- Inventariar esquema real, columnas, claves, restricciones y consultas actuales.
- Determinar calidad, cobertura y volumen por sucursal/producto.
- Confirmar si hay datos históricos positivos suficientes.
- Publicar un informe con brechas y decisión de viabilidad.

**Criterio de salida:** fuente de verdad y conjunto de evaluación reproducible identificados; brechas de datos documentadas.

### 7.2 — Motor predictivo baseline
- Implementar baselines sencillos y deterministas (último valor, promedio móvil, estacional semanal y tendencia lineal reciente).
- Crear pruebas unitarias y fixtures sintéticos.
- Seleccionar candidatos con backtesting rolling-origin exclusivamente sobre períodos anteriores.
- Reservar un holdout cronológico final independiente (actualmente siete días) para evaluar los candidatos sin usar ese período para seleccionar al ganador.
- Exigir historia suficiente para selección y holdout (actualmente 42 días consecutivos en el prototipo).
- Comparar MAE/WAPE por escenario y establecer umbrales de aceptación antes de seleccionar un modelo más complejo; no asumir que un baseline gana en todos los patrones.

**Criterio de salida:** resultados reproducibles, mejores o al menos competitivos frente al baseline acordado, sin fuga temporal.

### 7.3 — Integración segura con PRI
- Exponer resultados mediante herramienta de lectura tipada.
- Aplicar permisos y límites por tenant/sucursal.
- Añadir pruebas negativas cross-tenant y matriz de roles.
- No agregar escritura ni SQL generado por LLM.

**Criterio de salida:** las pruebas demuestran que ningún rol consulta datos fuera de su alcance y que las respuestas se basan en resultados calculados.

### 7.4 — PRI AI Usage & Billing
- Definir cuotas mensuales compartidas por organización, con consumo visible por usuario y sucursal dentro de su alcance.
- Registrar eventos de uso, llamadas a proveedores, tokens reportados, coste, créditos reservados/consumidos y estados de conciliación.
- Aplicar reservas idempotentes y liquidación segura; no inventar consumo cuando el proveedor no lo reporte.
- Mantener catálogo de precios versionado y separar coste interno del proveedor de la información visible al Owner.
- No activar cobros, pagos ni límites comerciales hasta validar precios oficiales, impuestos, moneda y política comercial.

**Criterio de salida:** diseño de medición y control de consumo revisado, tenant-safe y probado; no implica que exista facturación activa.

### 7.5 — Experiencia de usuario y piloto controlado
- Mostrar pronóstico, histórico, rango de incertidumbre si el método lo soporta, métricas y advertencias.
- Ejecutar piloto con datos autorizados y positivos en entorno aislado.
- Medir utilidad con usuarios y documentar límites.

**Criterio de salida:** validación funcional y de seguridad; no implica por sí sola autorización para producción.

## 8. Fuera del alcance inicial

- Pedidos automáticos o cambios de inventario.
- Cambios automáticos de precios.
- Agente autónomo con permisos de escritura.
- Entrenamiento con datos de múltiples clientes.
- Prometer precisión antes de medirla.
- Sustituir la validación real de Supabase aislado pendiente de Stage 6.

## 9. Riesgos y decisiones abiertas

- **Datos insuficientes:** sin historial positivo y consistente no se puede validar un pronóstico comercial.
- **Ventas no equivalen a demanda real:** quiebres de stock pueden ocultar demanda; deben identificarse cuando existan datos.
- **Estacionalidad y calendario:** feriados, quincenas, promociones y eventos pueden afectar patrones; incorporarlos solo con fuentes verificables.
- **Costo y latencia:** medir antes de programar cálculos frecuentes o invocar modelos externos.
- **Gobernanza:** definir quién ve pronósticos, retención, trazabilidad y comunicación de incertidumbre.

## 10. Definición de éxito

Stage 7 será exitoso cuando PRI pueda generar pronósticos reproducibles por producto/sucursal, demostrar su desempeño contra baselines en datos de validación, explicar sus resultados sin inventar cifras y mantener el aislamiento multiempresa probado.

La aceptación de Stage 7 no sustituye la aceptación real de Supabase aislado pendiente antes de producción comercial.

## 11. Estado técnico al 1 de diciembre de 2026

### Fase 7.1 — Auditoría de preparación de datos
- **Completada como auditoría estática de código y esquema.**
- Informe: [Auditoría de preparación de datos](stage-7-1-data-readiness-audit-2026-12-01.md).
- Identificó daily_sales como candidato para series diarias por producto/sucursal, separándolo de la ruta POS (sales/sale_items) hasta reconciliar ambas fuentes.
- No se consultaron datos vivos ni Supabase Principal. El censo real de cobertura y calidad sigue pendiente de un entorno aislado con datos autorizados.

### Fase 7.2 — Prototipo baseline
- Implementado módulo experimental puro Python con cuatro baselines: último valor, promedio móvil de 7 días, estacional semanal y tendencia lineal de hasta 28 días.
- Añadida separación entre selección por rolling-origin y evaluación final independiente de siete días; el prototipo exige 42 días consecutivos para sostener tres folds de selección más el holdout.
- Añadidas pruebas sintéticas para crecimiento, demanda intermitente, demanda cero, cambio de nivel, estacionalidad con tendencia y descenso, además de pruebas para verificar el límite temporal del holdout.
- El commit 29077d5efb914207df62ea17c3b1eb3d16e4a0da pasó CI completo. Los cambios posteriores de separación temporal y pruebas se encuentran en una nueva ejecución CI; su estado debe confirmarse antes de declarar la fase 7.2 validada.
- Los resultados son experimentos sintéticos reproducibles, no evidencia de precisión comercial ni validación con datos de supermercados.

### Próximo paso
Completar CI del protocolo de selección/holdout, revisar métricas por patrón y confirmar que no exista fuga temporal. Después se decidirá, con evidencia, si conviene probar modelos ML adicionales. No integrar aún con Supabase/PRI AI ni crear tablas predictivas.


## 12. Arquitectura de aprendizaje híbrido

La decisión de producto adoptada para PRI Intelligence es aprendizaje híbrido: un modelo general solo con datos autorizados expresamente para contribución global, combinado cuando exista evidencia suficiente con modelos o calibraciones especializados y aislados por organización. Por defecto, cada organización queda excluida del entrenamiento global. No se entrena automáticamente con conversaciones ni ventas nuevas. El ciclo de aprendizaje requiere preparación versionada, backtesting temporal, evaluación, aprobación, despliegue y rollback. La arquitectura detallada, gobierno de consentimiento, privacidad, aislamiento multi-tenant y fases se encuentra en [Stage 7 — Arquitectura de aprendizaje híbrido](stage-7-hybrid-learning-architecture-2026-12-01.md).
