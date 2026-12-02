# Ejemplos CSV sintéticos

Todos los registros de esta carpeta son ficticios y se incluyen únicamente para capacitación y pruebas controladas. No representan ventas, inventario, precios, clientes ni operaciones de ningún supermercado real.

## Archivos

- `products.csv`: crea los SKU `DEMO-001` y `DEMO-002`.
- `inventory.csv`: existencias iniciales para esos SKU.
- `daily_sales.csv`: observaciones agregadas del 30-NOV-2026 al 01-DIC-2026. Incluye una fila con cero ventas; al importarla, declara exactamente ese período completo.
- `individual_sales.csv`: tickets sintéticos con varias líneas agrupadas por `external_id`.
- `prices.csv`: dos observaciones de precio sintéticas.

## Orden sugerido para un entorno de prueba aislado

1. Productos.
2. Inventario.
3. Ventas diarias o tickets individuales, según el flujo que se quiera probar.
4. Historial de precios.

No importes estos archivos en una sucursal con datos reales. Si necesitas probar el flujo completo, utiliza una organización/sucursal de ensayo autorizada y confirma que los SKU DEMO no existen previamente. Las ventas diarias agregadas y los tickets individuales son dos representaciones distintas: no las sumes como si fueran fuentes independientes de venta.

