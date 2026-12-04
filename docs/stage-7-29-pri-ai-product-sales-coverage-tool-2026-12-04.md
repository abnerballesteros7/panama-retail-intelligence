# Stage 7.29 — diagnóstico de cobertura de ventas por producto desde PRI AI

**Estado:** integrado en `main` mediante PR #204 (commit `3418804f4f4a23a254b80ce1979d5a6dca4be095`); CI aprobada.

## Objetivo

Permitir que PRI AI consulte evidencia diaria de un producto en una sucursal concreta, usando el adaptador de evidencia existente y las mismas barreras de autorización. Esta capacidad es un diagnóstico de cobertura, no un pronóstico.

## Contrato

Se añade la herramienta de solo lectura `get_product_sales_coverage` con cuatro argumentos obligatorios: `branch_id`, `product_id`, `start_date` y `end_date`.

- El backend vuelve a autenticar la sesión antes de ejecutar cualquier herramienta.
- La sucursal debe estar activa y pertenecer al alcance verificado del usuario.
- El adaptador exige `sales.read` para esa sucursal y consulta exclusivamente `daily_sales` para el producto y período indicados.
- El adaptador de evidencia existente requiere calendario y surtido operativos aprobados antes de reportar cobertura.
- Los días sin fila siguen siendo desconocidos; no se convierten en cero.
- La capacidad no combina `daily_sales` con tablas POS `sales/sale_items`.
- La herramienta no llama a `forecast_product_demand`, no persiste artefactos y no realiza escrituras.

## Disponibilidad por rol

La definición se publica únicamente cuando el principal tiene `sales.read` en al menos una sucursal visible. En la ejecución, el permiso vuelve a validarse contra la sucursal exacta. Super Admin no recibe esta herramienta de datos de clientes, manteniendo la política de alcance tenant.

## Respuesta y límites

El resultado puede indicar evidencia no disponible, observaciones, días explícitos en cero, faltantes de observación, surtido y razones que bloquean el pronóstico. `forecast_eligible` permanece en falso en este flujo de diagnóstico.

La herramienta no demuestra autenticidad del POS/ERP ni integridad total de una exportación. Tampoco autoriza decisiones de compra, reposición o predicción comercial.

## Pruebas añadidas

- Publicación condicionada a `sales.read`.
- Reautenticación y delegación al adaptador de evidencia.
- Rechazo de sucursales fuera del alcance.
- Validación de fechas y rechazo de argumentos adicionales (incluido SQL arbitrario).

## Validación e integración

- PR #204: integrada en `main`; CI de seguridad y base de datos aprobada.
- La herramienta permanece en modo de solo lectura, con autorización `sales.read` y alcance de sucursal exacto.
- No se ejecutaron consultas ni escrituras en Supabase durante la implementación; no se modificó producción.
- PR #205 añadió paginación acotada al resumen de ventas: páginas de 1,000 filas, máximo de 5,000 y fallo cerrado al superar el límite.
- PR #206 añadió `get_sales_anomalies`, que compara cada fecha con hasta 14 días históricos observados usando mediana/MAD; exige al menos 7 días de referencia y combina umbrales relativos y absolutos.
- PR #207 endureció la validación de valores no finitos y asegura que el historial de referencia se obtenga antes del período solicitado.
- PR #208 optimizó el recorrido histórico: consulta páginas de 250 filas y se detiene tras reunir 15 fechas distintas, para conservar completas las 14 fechas de referencia más recientes. Si el límite de 5,000 filas impide garantizar integridad, falla de forma segura.

## Limitaciones

Las anomalías son señales estadísticas, no explicaciones causales. No ajustan automáticamente por promociones, feriados, precios, cierres o quiebres de stock. Los días sin observaciones no se rellenan con cero. La detección no sustituye conciliación POS/ERP ni validación comercial.
