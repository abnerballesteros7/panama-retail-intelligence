# PRI Intelligence — evidencia de completitud de importaciones diarias

**Etapa 7.11 · 1 de diciembre de 2026**

## Objetivo

Conectar la trazabilidad inmutable creada por la importación CSV con el evaluador fail-closed de completitud. El adaptador permite verificar si una importación de ventas diarias contiene exactamente las observaciones esperadas para la sucursal, según el calendario operativo y el surtido histórico aprobados.

## Implementación

- `src/pri_intelligence/import_provenance.py` carga la importación exacta de `csv_imports` y sus snapshots inmutables en `daily_sales_import_observations`.
- Todas las lecturas usan el cliente Supabase autenticado; se mantienen RLS y los permisos `imports.read`, `sales.read` y `operational_evidence.read`.
- La importación debe pertenecer a la sucursal indicada, ser de tipo `daily_sales`, estar `completed`, tener período declarado válido y contadores consistentes.
- El número de snapshots debe coincidir con `rows_processed`; cada snapshot debe conservar el mismo import_id, sucursal y usuario cargador, y su número de fila de origen debe ser único y válido.
- Se requiere exactamente un lote aprobado, no ambiguo y con cobertura suficiente para calendario de sucursal y surtido de productos.
- Se verifican versión del contrato, SHA-256, aprobación independiente, evento de revisión coincidente, sucursal y organización.
- El alcance esperado se construye para todos los productos incluidos en el lote de surtido, combinando días de operación con intervalos en que cada producto estuvo surtido. Días de sucursal cerrada y días fuera de surtido no se esperan.
- El evaluador compara claves exactas `(product_id, sale_date)`; filas faltantes nunca se convierten en cero.

## Límites y comportamiento seguro

- La importación con filas rechazadas queda incompleta, aunque esté marcada como completada.
- Ausencia de lote, ambigüedad, errores RLS, datos contradictorios, filas malformadas, duplicados, período inválido o contadores inconsistentes producen `unavailable` sin fallback.
- El adaptador es de solo lectura; no crea, corrige ni modifica hechos ni snapshots.
- El SHA-256 identifica el archivo recibido, pero no autentica el ERP ni demuestra que la exportación incluya todos los datos de origen.
- No se evalúa disponibilidad histórica ni quiebre de stock.
- `forecast_eligible` permanece siempre `false`, incluso cuando `completeness_verified` es `true`.

## Pruebas

La suite unitaria cubre importación completa, observaciones ausentes, filas rechazadas, estados incompletos, discrepancia de contadores, permisos faltantes, tipo/sucursal incorrectos, identidad del cargador, claves duplicadas, evidencia aprobada ausente y bloqueo permanente de pronósticos.

## Fuera de alcance

No se ejecutan migraciones en Supabase Principal, no se leen datos de clientes reales, no se despliega la aplicación y no se habilitan pronósticos. La verificación de integración real requiere un entorno aislado con fixtures controlados y RLS configurado.
