# Stage 7.29 — diagnóstico de cobertura de ventas por producto desde PRI AI

**Estado:** implementado en una rama de trabajo; pendiente de CI, revisión e integración.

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

## Pendiente

CI completo, revisión del diff y eventual integración mediante el flujo normal de pull request. No se ejecutaron consultas ni escrituras en Supabase y no se modificó producción.
