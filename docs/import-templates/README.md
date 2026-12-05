# Plantillas CSV de importación de PRI

Los archivos de plantilla contienen únicamente encabezados. También hay [ejemplos CSV sintéticos](examples/README.md) con registros ficticios para capacitación y pruebas controladas. Copia la plantilla correspondiente, agrega datos exportados de tu POS/ERP y revisa el resultado en PRI antes de confirmar la importación. No uses los ejemplos sintéticos como datos comerciales.

## Formatos disponibles en PRI

En el módulo **Importaciones**, PRI muestra estos nombres para cada formato. La columna de archivo permite identificar el CSV técnico que corresponde a cada opción de la plataforma.

| Nombre en PRI | Archivo CSV | Para qué sirve | Columnas |
|---|---|---|---|
| **Catálogo de productos** | `products.csv` | Crear productos en el catálogo de la sucursal | `name, sku, barcode, brand, category, unit` |
| **Existencias de inventario** | `inventory.csv` | Registrar o actualizar las existencias actuales por producto | `sku, stock_quantity, minimum_stock` |
| **Ventas diarias por producto** | `daily_sales.csv` | Importar ventas agregadas por producto y día | `sku, sale_date, quantity_sold, total_amount` |
| **Individuales POS** | `individual_sales.csv` | Importar las líneas de los tickets individuales provenientes del POS | `external_id, sold_at, sku, quantity, unit_price, discount` |
| **Historial de precios** | `prices.csv` | Registrar observaciones de precios a lo largo del tiempo | `sku, price, source` |

### ¿Cuál formato debo utilizar?

- **Catálogo de productos:** cuando necesites cargar los productos y sus datos de identificación, como nombre, SKU, código de barras, marca, categoría y unidad.
- **Existencias de inventario:** cuando tengas un archivo con la cantidad disponible y, opcionalmente, el nivel mínimo de cada producto.
- **Ventas diarias por producto:** cuando tu sistema de origen entregue totales agrupados por producto y fecha. Cada fila representa un producto en un día.
- **Individuales POS:** cuando tu POS permita exportar el detalle de cada ticket, con sus productos, cantidades, precios y descuentos. Las líneas que comparten `external_id` pertenecen al mismo ticket.
- **Historial de precios:** cuando quieras registrar precios observados para un SKU. Se pueden conservar varias observaciones del mismo producto.

**Importante:** **Ventas diarias por producto** e **Individuales POS** son dos representaciones diferentes de las ventas. No importes ambas para el mismo período y luego sumes sus resultados como si fueran ventas independientes, porque podrías duplicar las cifras.

## Reglas generales

- Exporta como CSV UTF-8. PRI también intenta leer archivos Latin-1.
- Usa una fila de encabezados y una fila por registro.
- Se aceptan delimitadores comunes (coma, punto y coma o tabulación detectada).
- Límite actual: 10 MB y 10.000 filas por archivo.
- Los valores decimales usan punto, por ejemplo `12.50`; no incluyas símbolos de moneda ni separadores de miles.
- No agregues totales, subtotales, filas vacías decorativas ni fórmulas.
- Los SKU deben identificar un producto de forma consistente dentro de la sucursal.
- La importación se ejecuta en la sucursal seleccionada. Revisa la sucursal antes de confirmar.
- PRI valida y muestra una vista previa; las filas inválidas se omiten y quedan en el historial de errores.
- No vuelvas a importar el mismo archivo para la misma sucursal y tipo: PRI utiliza una huella del contenido para evitar duplicados cuando la migración de idempotencia está disponible.

## Encabezados en español reconocidos

PRI normaliza acentos, mayúsculas/minúsculas, espacios repetidos, guiones y guiones bajos. Además reconoce estas variantes frecuentes y las convierte al nombre técnico indicado:

| Encabezado de origen | Campo PRI |
|---|---|
| `Producto`, `Nombre`, `Nombre del producto`, `Nombre del artículo` | `name` |
| `Código`, `Código de producto`, `Código artículo`, `Código de barras`* | `sku` / `barcode` |
| `Marca`, `Categoría`, `Unidad` | `brand` / `category` / `unit` |
| `Fecha`, `Fecha de venta` | `sale_date` |
| `Cantidad`, `Unidades`, `Unidades vendidas` | `quantity_sold` |
| `Ventas`, `Monto`, `Importe total`, `Total` | `total_amount` |
| `Existencia`, `Existencia actual`, `Stock actual` | `stock_quantity` |
| `Stock mínimo` | `minimum_stock` |
| `Precio`, `Origen` | `price` / `source` |
| `Ticket`, `Factura`, `Número de documento`, `ID transacción` | `external_id` |
| `Fecha y hora`, `Fecha hora venta` | `sold_at` |
| `Cantidad vendida`, `Precio unitario`, `Descuento` | `quantity` / `unit_price` / `discount` |

* `Código de barras` se asigna a `barcode`; los encabezados de código de artículo/producto se asignan a `sku`. Comprueba que el archivo use el identificador que realmente corresponde al catálogo de la sucursal.

Si dos columnas terminan representando el mismo campo PRI, PRI rechaza el archivo por encabezados duplicados. Por ejemplo, no incluyas simultáneamente `Stock actual` y `Existencia actual` como dos columnas separadas: ambas se normalizan a `stock_quantity`. Esta protección evita que PRI elija silenciosamente una de las dos.

El reconocimiento de encabezados facilita formatos comunes, pero no garantiza compatibilidad con cualquier exportación POS/ERP. Revisa siempre la vista previa y conserva el archivo original.

## Ejemplos sintéticos

Los cinco archivos de ejemplo están en [`examples/`](examples/). Utilizan SKU `DEMO-001` y `DEMO-002` y fechas de noviembre/diciembre de 2026. Son datos inventados, no datos de clientes ni de comercios reales. Para probarlos, utiliza únicamente una sucursal de ensayo autorizada. El archivo `daily_sales.csv` cubre el período completo del 30-NOV-2026 al 01-DIC-2026; declara esas dos fechas en la interfaz al importarlo. Los tickets individuales y las ventas diarias son representaciones distintas y no deben sumarse entre sí.

## Reglas por tipo

### Catálogo de productos (`products.csv`)

- `name` es obligatorio; `sku` puede quedar vacío, aunque se recomienda un SKU estable y único.
- `barcode`, `brand`, `category` y `unit` son opcionales.
- No se permiten SKU repetidos dentro del archivo ni variantes que solo difieran en mayúsculas/minúsculas dentro de la sucursal.

### Ventas diarias por producto (`daily_sales.csv`)

- `sale_date` debe usar exactamente `YYYY-MM-DD`.
- `quantity_sold` y `total_amount` admiten cero o valores positivos.
- Debes declarar en la interfaz el período completo cubierto por el archivo, incluyendo días sin ventas.
- No se sobrescriben observaciones existentes. Cada fila aceptada conserva su vínculo con la importación y su evidencia de procedencia.
- El período declarado es información aportada por quien importa; no certifica por sí solo la autenticidad del POS/ERP.

### Existencias de inventario (`inventory.csv`)

- `stock_quantity` y `minimum_stock` admiten cero o valores positivos; el mínimo es opcional.
- Cada SKU debe existir en el catálogo de la sucursal.
- La actualización de existencias queda sujeta a las reglas y al historial de movimientos de inventario.

### Individuales POS (`individual_sales.csv`)

- `external_id` identifica el ticket y puede repetirse para agrupar varias líneas del mismo ticket.
- Todas las líneas de un ticket deben tener el mismo `sold_at`.
- `sold_at` debe ser ISO 8601, por ejemplo `2026-12-01T14:30:00-05:00`. Si omites la zona, PRI interpreta la hora como Panamá.
- `quantity` debe ser mayor que cero; `unit_price` admite cero o más; `discount` es opcional y por defecto es cero.
- Todos los SKU del ticket deben existir en la sucursal.
- PRI guarda cada ticket y todas sus líneas en una operación atómica: si una línea falla, el ticket completo se revierte.

### Historial de precios (`prices.csv`)

- `price` debe ser mayor que cero.
- `source` es opcional; si se omite, PRI registra `csv`.
- Varias observaciones del mismo SKU son válidas porque el historial conserva cambios en el tiempo.

## Antes de confirmar

1. Selecciona la sucursal correcta.
2. En **Importaciones**, elige el nombre del formato que corresponda al archivo CSV.
3. Comprueba la vista previa, las filas válidas y los errores.
4. Para **Ventas diarias por producto**, declara el período completo correcto.
5. Confirma solo cuando el resumen sea coherente con el archivo de origen.

**Importante:** estas plantillas describen el contrato actual del importador CSV de PRI. Un archivo exportado por un POS/ERP puede requerir una transformación previa. No cambies ni inventes datos para hacer coincidir cifras; conserva el archivo original del proveedor como evidencia.
