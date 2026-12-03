# Ejemplos CSV sintéticos

Todos los registros de esta carpeta son ficticios y se incluyen únicamente para capacitación y pruebas controladas. No representan ventas, inventario, precios, clientes ni operaciones de ningún supermercado real.

## Archivos

- `products.csv`: crea los SKU `DEMO-001` y `DEMO-002`.
- `inventory.csv`: existencias iniciales para esos SKU.
- `daily_sales.csv`: observaciones agregadas del 30-NOV-2026 al 01-DIC-2026. Incluye una fila con cero ventas; al importarla, declara exactamente ese período completo.
- `individual_sales.csv`: tickets sintéticos con varias líneas agrupadas por `external_id`.
- `prices.csv`: dos observaciones de precio sintéticas.

## Consistencia de ventas

Los datos de `daily_sales.csv` y `individual_sales.csv` son dos representaciones alternativas del mismo conjunto ficticio para el 01-DIC-2026. Ambos reflejan 4 unidades y USD 6.00 en total:

- DEMO-001: 3 unidades, USD 4.50.
- DEMO-002: 1 unidad, USD 1.50.

El 30-NOV-2026, `daily_sales.csv` incluye una observación explícita de cero ventas para DEMO-002. No hay tickets de esa fecha en el ejemplo de ventas individuales. No sumes ambos archivos como fuentes independientes ni los importes entre sí: selecciona un único formato como fuente principal en una importación.

## Orden sugerido para un entorno de prueba aislado

1. Productos.
2. Inventario.
3. Ventas diarias o tickets individuales, según el flujo que se quiera probar.
4. Historial de precios.

No importes estos archivos en una sucursal con datos reales. Si necesitas probar el flujo completo, utiliza una organización/sucursal de ensayo autorizada y confirma que los SKU DEMO no existen previamente.
