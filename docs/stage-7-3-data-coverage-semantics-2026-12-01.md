# Stage 7.3 — Semántica de cobertura diaria para PRI Intelligence

**Fecha:** 1 de diciembre de 2026  
**Estado:** contrato offline implementado; no conectado a Supabase ni al flujo de importación.

## Objetivo

Evitar que PRI convierta ausencia de datos en demanda cero o pronósticos engañosos.

## Estados diarios

| Estado | Significado | ¿Cuenta como observación? |
|---|---|---:|
| observed_sales | Fila explícita con unidades mayores que cero | Sí |
| confirmed_zero | Fila explícita con cero unidades | Sí |
| missing_observation | Día esperado y producto activo, pero sin fila | No |
| not_assorted | Producto no activo/listado ese día | No |
| possible_stockout | Evidencia de quiebre; la demanda puede estar censurada | No |

El calendario esperado de la sucursal y las fechas de surtido activo deben ser evidencia explícita del llamador. No se infieren a partir de que haya ventas.

## Reglas

1. Una fila diaria con cero unidades es cero confirmado.
2. La ausencia de fila es dato faltante, nunca cero.
3. Una fecha fuera del surtido activo se excluye, no se interpreta como cero demanda.
4. Con evidencia de quiebre de stock, el día se marca possible_stockout incluso si hay fila de cero o ventas. Se conservan las unidades como evidencia, pero el día no cuenta como observación completa de demanda.
5. Duplicados, ventas fuera del calendario o ventas cuando el producto no estaba activo se rechazan.
6. Historia insuficiente y cobertura incompleta son estados distintos.
7. La elegibilidad técnica no demuestra precisión comercial ni reemplaza autorización/aislamiento tenant.

## Elegibilidad inicial

El contrato exige por defecto 42 observaciones utilizables, alineadas con el mínimo del prototipo actual. Para ready_for_baseline se requieren al menos 42 días utilizables y ninguna fecha esperada/activa faltante o censurada por quiebre. Con menos de 42: insufficient_history. Con 42 o más pero faltantes/quiebres: incomplete_coverage. Los días not_assorted no cuentan como observaciones ni como faltantes.

## Relación con el esquema actual

- daily_sales tiene una fila diaria por sucursal/producto/fecha, permite cantidades cero y aplica restricciones no negativas. Una fila explícita en cero es evidencia; una fila ausente no lo es.
- products.is_active representa el estado actual del catálogo, no un historial temporal de surtido.
- inventory es una fotografía actual y no reconstruye disponibilidad histórica.
- inventory_movements registra movimientos desde que se habilitó el ledger, pero no demuestra disponibilidad durante todo el día.
- csv_imports registra lotes, pero un archivo completado no certifica cobertura completa para cada producto y fecha.

Por eso el contrato requiere calendario y surtido explícitos y recibe evidencia de stockout separadamente. No infiere disponibilidad histórica desde el inventario actual.

## Límites

- Python puro, sin base de datos, red, LLM ni escrituras.
- No modifica importaciones, RLS, tablas o migraciones.
- No genera calendario ni surtido histórico automáticamente.
- No prueba que un CSV represente un día completo o incluya todos los productos.
- No está integrado todavía al motor de forecasting.

## Próximo paso

Diseñar una fuente verificable para calendario comercial y surtido histórico por producto/sucursal, y decidir cómo las importaciones acreditarán que un cero es explícito y que un período está completo. No usar Supabase Principal. La integración real requiere un entorno aislado autorizado.
