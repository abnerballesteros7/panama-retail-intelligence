# Stage 7.4 — Pipeline de pronóstico condicionado por cobertura

**Fecha:** 1 de diciembre de 2026  
**Estado:** implementación offline en revisión; no conectada a Supabase ni a PRI AI.

## Objetivo

Componer el clasificador de cobertura diaria (Stage 7.3) con el motor baseline (Stage 7.2) para que el pronóstico solo se ejecute cuando la evidencia recibida sea suficiente y coherente.

## Implementación

Se añade `run_covered_product_forecast` en `src/pri_intelligence/pipeline.py`.

Flujo:

1. Recibe filas diarias explícitas, calendario, surtido histórico y evidencia opcional de quiebre.
2. Clasifica cada día con `classify_daily_coverage`.
3. Si hay historia insuficiente, faltantes o posibles quiebres, devuelve `not_forecastable` y no genera predicción.
4. Excluye fechas anteriores o posteriores al surtido activo.
5. Comprueba que los días activos utilizables formen un intervalo diario continuo. Un producto discontinuado y reintroducido con un hueco no se fuerza a una única serie.
6. Solo entonces llama a `forecast_product_demand` para un horizonte permitido de 7 o 14 días.

La función valida identificadores positivos y no permite reducir el mínimo de observaciones por debajo del requisito técnico del motor.

## Contrato de salida

- `experimental_forecast`: cobertura aceptada y baseline ejecutado.
- `not_forecastable`: no se produce pronóstico; `reason` explica si la cobertura es insuficiente/incompleta o si el calendario/surtido no forma una serie continua.
- `coverage`: detalle diario y conteos de la clasificación.
- `forecast`: resultado experimental o `null`.

## Seguridad y límites

- Python puro: sin Supabase, red, LLM, persistencia ni escrituras.
- El llamador debe autorizar sucursal/producto y derivar los identificadores desde el contexto autenticado; este módulo no realiza autorización tenant.
- Calendario, surtido y stockout son evidencia suministrada por el llamador; no se verifica su procedencia.
- No se infieren ceros a partir de filas ausentes.
- No resuelve conciliación entre `daily_sales` y POS.
- No se registra como capacidad invocable del chatbot y no habilita predicciones dentro de PRI AI.
- Los resultados siguen siendo experimentales y no prueban precisión comercial.

## Pruebas añadidas

- Cobertura completa y horizonte de 14 días.
- Fila faltante bloquea el pronóstico.
- Quiebre de stock bloquea el pronóstico.
- Surtido discontinuo bloquea la serie.
- Días anteriores al alta del producto no rompen el historial activo continuo.
- El mínimo de observaciones no puede configurarse por debajo del motor.

## Próximo paso

Diseñar un contrato verificable de calendario operativo, historial de surtido y disponibilidad. La integración con fuentes reales requiere un entorno aislado autorizado; no usar Supabase Principal.
