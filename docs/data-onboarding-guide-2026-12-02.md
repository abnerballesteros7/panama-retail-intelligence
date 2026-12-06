# PRI — Guía de incorporación de datos de supermercados

**Fecha:** 2-DIC-2026  
**Alcance:** preparación de archivos para un piloto de una sucursal.  
**Importante:** esta guía documenta los contratos actuales de importación. No certifica que los archivos sean auténticos ni habilita pronósticos comerciales.

## 1. Antes de recibir archivos

Solicitar al supermercado:

1. Nombre de la organización y sucursal piloto.
2. Nombre y versión del sistema POS/ERP que genera cada exportación.
3. Responsable operativo que puede explicar los campos, fechas de negocio, devoluciones, anulaciones y cierres.
4. Período histórico disponible y frecuencia de exportación.
5. Diccionario de SKU: código estable, nombre, unidad y estado de catálogo.
6. Confirmación de moneda (PRI presenta importes en USD actualmente) y reglas de impuestos/descuentos.
7. Totales de control del POS/ERP por período: tickets, líneas, unidades, ventas brutas, descuentos, devoluciones y ventas netas, según las definiciones del proveedor.

No solicitar contraseñas del POS/ERP ni credenciales personales. Para una integración autenticada, el proveedor y el método de conexión deben aprobarse por separado.

## 2. Archivos operativos admitidos actualmente

Los importadores CSV procesan los archivos en memoria. El límite actual es **10 MB y 10,000 filas por archivo**; los encabezados españoles comunes se normalizan. Los archivos originales no se guardan en almacenamiento de objetos. PRI conserva registros de importación, conteos, detalles limitados de error y, cuando aplica, huellas SHA-256.

Estados del historial: `pending` (pendiente), `processing` (en proceso), `completed` (todas las filas procesadas sin errores), `partial` (se guardaron algunas filas y otras fueron rechazadas) y `failed` (ninguna fila pudo guardarse). Una importación parcial conserva sus contadores y errores; no se considera una importación completa para la evaluación de cobertura ni habilita pronósticos.

### A. Catálogo de productos

**Tipo en PRI:** `products`  
**Columnas:**

| Campo | Requerido | Descripción |
|---|---|---|
| `name` | Sí | Nombre del producto |
| `sku` | No | Código estable del producto; recomendado y necesario para enlazar ventas/inventario/precios |
| `barcode` | No | Código de barras |
| `brand` | No | Marca |
| `category` | No | Categoría o departamento |
| `unit` | No | Unidad de venta |

Ejemplo:

```csv
name,sku,barcode,brand,category,unit
Arroz especial 5 lb,ARR-005,745000000001,Marca Demo,Abarrotes,bolsa
Leche entera 1 L,LEC-001,745000000002,Marca Demo,Lácteos,unidad
```

Recomendación: usar el mismo SKU en todos los archivos y no reciclarlo para otro producto. PRI compara los SKU sin distinguir mayúsculas/minúsculas: `ABC-1` y `abc-1` se consideran el mismo código y no deben existir como productos distintos en una sucursal. Si el catálogo ya contiene códigos que solo difieren en mayúsculas/minúsculas, la importación se bloquea para evitar asociar ventas al producto equivocado. Sin SKU, el producto no podrá enlazarse automáticamente con ventas, inventario ni precios.

### B. Ventas diarias agregadas por producto

**Tipo en PRI:** `daily_sales`  
**Columnas obligatorias:**

| Campo | Descripción |
|---|---|
| `sku` | SKU existente en la sucursal |
| `sale_date` | Fecha de negocio `YYYY-MM-DD` |
| `quantity_sold` | Unidades vendidas, número no negativo |
| `total_amount` | Importe agregado de esas unidades, número no negativo |

Ejemplo:

```csv
sku,sale_date,quantity_sold,total_amount
ARR-005,2026-11-01,18,45.00
LEC-001,2026-11-01,12,15.60
ARR-005,2026-11-02,0,0.00
```

En la pantalla de importación se debe declarar el período completo cubierto por el archivo (máximo 366 días). Una fila con cero es una observación explícita; una fecha o producto ausente no se interpreta como cero. Se rechazan duplicados de SKU/fecha dentro del archivo y registros ya existentes no se sobrescriben. Cada fila aceptada genera un snapshot inmutable ligado a la importación.

**No mezclar** estos agregados con tickets POS en `sales`/`sale_items` para completar faltantes. Primero se necesitan reglas de conciliación y deduplicación.

### C. Inventario actual

**Tipo en PRI:** `inventory`  
**Columnas:**

| Campo | Requerido | Descripción |
|---|---|---|
| `sku` | Sí | SKU existente |
| `stock_quantity` | Sí | Existencia actual, número no negativo |
| `minimum_stock` | No | Mínimo de reposición; si falta se usa cero |

Ejemplo:

```csv
sku,stock_quantity,minimum_stock
ARR-005,42,20
LEC-001,15,8
```

Esta importación actualiza la fotografía de existencia. **No reconstruye inventario histórico ni prueba que un producto estuvo disponible durante todo un día.** Para períodos históricos se necesita evidencia de movimientos y disponibilidad con cobertura conocida.

### D. Ventas individuales (tickets POS)

**Tipo en PRI:** `individual_sales`  
**Una fila por línea de producto vendido.** Varias filas pueden compartir el mismo `external_id`.

| Campo | Requerido | Descripción |
|---|---|---|
| `external_id` | Sí | Identificador estable del ticket/factura |
| `sold_at` | Sí | Fecha y hora ISO 8601 (`YYYY-MM-DDTHH:MM:SS`); zona horaria opcional (si falta, PRI asume `America/Panama`) |
| `sku` | Sí | SKU existente en la sucursal |
| `quantity` | Sí | Cantidad mayor que cero |
| `unit_price` | Sí | Precio unitario no negativo |
| `discount` | No | Descuento de línea; por defecto cero |

Ejemplo:

```csv
external_id,sold_at,sku,quantity,unit_price,discount
T-10001,2026-11-01T10:15:00-05:00,ARR-005,1,2.50,0.00
T-10001,2026-11-01T10:15:00-05:00,LEC-001,2,1.30,0.10
T-10002,2026-11-01T10:18:00-05:00,ARR-005,2,2.50,0.00
```

Todas las líneas del mismo ticket deben tener el mismo instante de venta. PRI agrupa y persiste el ticket completo en una transacción: si una línea falla, se revierte el ticket completo. Un ticket ya registrado se omite para evitar duplicados.

### E. Historial de precios

**Tipo en PRI:** `prices`

| Campo | Requerido | Descripción |
|---|---|---|
| `sku` | Sí | SKU existente |
| `price` | Sí | Precio mayor que cero |
| `source` | No | Fuente declarada; por defecto `csv` |

Ejemplo:

```csv
sku,price,source
ARR-005,2.50,ERP price export 2026-11-01
LEC-001,1.30,ERP price export 2026-11-01
```

Cada importación agrega observaciones al historial; no modifica precios anteriores. Acordar previamente si el precio es regular, promocional, con impuesto incluido o neto.

## 3. Evidencia operativa para inteligencia

Además de ventas, el motor requiere saber cuándo operó la sucursal y qué productos estuvieron surtidos en cada período. Los archivos de evidencia se cargan desde la sección de evidencia operativa por un Owner o Manager autorizado. La validación estructural no aprueba la fuente: los lotes pasan a revisión.

### A. Calendario operativo

Archivo UTF-8, encabezados exactos y en este orden:

```csv
business_date,day_status,source_reference
2026-11-01,expected_reporting_day,POS close 001
2026-11-02,confirmed_closed,closure record 002
2026-11-03,expected_reporting_day,POS close 003
```

Se requiere una fila para cada fecha del período declarado. Estados admitidos: `expected_reporting_day` y `confirmed_closed`. No omitir fechas cerradas; un día cerrado no es un día de ventas cero.

### B. Historial de surtido por sucursal y SKU

Archivo UTF-8, encabezados exactos y en este orden:

```csv
sku,status,effective_from,effective_to,source_reference
ARR-005,assorted,2026-11-01,2026-11-30,ERP assortment export v3
LEC-001,not_assorted,2026-11-01,2026-11-04,ERP assortment export v3
LEC-001,assorted,2026-11-05,2026-11-30,ERP assortment export v3
```

Estados admitidos: `assorted` y `not_assorted`. Cada SKU del catálogo autorizado de la sucursal debe tener intervalos que cubran toda la ventana, sin huecos ni solapamientos. Los SKU se contrastan con el catálogo de la sucursal; el archivo no puede introducir productos.

Los CSV de evidencia tienen límite de 5 MB. Sus encabezados y orden deben coincidir exactamente con los indicados.

## 4. Qué demuestra y qué no demuestra una importación

Una importación aceptada demuestra qué filas recibió PRI y qué validaciones estructurales pasaron. Una huella SHA-256 identifica bytes; no autentica el POS/ERP, no prueba que el export incluya todas las transacciones y no demuestra completitud comercial. Una aprobación interna de calendario/surtido tampoco autentica el sistema de origen.

Al 2-DIC-2026 no existe un conector POS/ERP autenticado configurado para un proveedor concreto. Por tanto:

- `source_authenticity_verified` permanece falso/no verificado para las importaciones manuales.
- No convertir un CSV manual en una fuente autenticada por declarar un período o aprobar un lote.
- No habilitar pronósticos comerciales hasta resolver identidad del origen, completitud, conciliación, disponibilidad histórica, evaluación temporal y aceptación operativa.

## 5. Orden recomendado del piloto

1. Seleccionar una sucursal y un responsable operativo.
2. Exportar el catálogo maestro con SKU estable.
3. Importar y revisar el catálogo; corregir SKU faltantes antes de continuar.
4. Exportar inventario actual y precios con fecha de corte.
5. Exportar ventas diarias o tickets para un período histórico acordado. Mantener ambos formatos separados.
6. Entregar calendario operativo y surtido histórico para el mismo período.
7. Documentar cierres, devoluciones, anulaciones, descuentos, impuestos y correcciones.
8. Comparar conteos y totales contra reportes del POS/ERP y registrar diferencias.
9. Seleccionar el proveedor y acordar un mecanismo verificable de autenticación antes de declarar la fuente confiable.

## 6. Criterio de aceptación del primer lote

No marcar un piloto como listo hasta confirmar:

- Los SKU enlazan correctamente entre catálogo, ventas, inventario y precios.
- Los importes y cantidades coinciden con los totales de control definidos por el supermercado.
- Las fechas usan la zona y el calendario de negocio acordados.
- No se duplican tickets ni observaciones diarias.
- Las fechas/productos faltantes se conservan como faltantes, no como ceros inferidos.
- Calendario y surtido cubren la ventana completa y están aprobados por un revisor autorizado distinto del remitente cuando corresponda.
- Las limitaciones de autenticidad y completitud están registradas.

**Estado:** guía operativa de preparación. La ejecución del piloto requiere archivos reales autorizados y un proveedor POS/ERP identificado; no se han creado ni cargado datos ficticios en Supabase de producción.


## Actualización de origen POS/ERP — 6-DIC-2026

El sistema de referencia reportado para el entorno piloto es **ICG FrontRetail 2022 junto con CSP Conectividad**. Esta identificación no confirma que exista un conector ni que los CSV exportados sean compatibles. Antes de declarar compatibilidad se requieren archivos auténticos autorizados, diccionario de campos, reglas de negocio y totales de control para conciliar. No compartir credenciales del POS/ERP ni datos personales de compradores.
