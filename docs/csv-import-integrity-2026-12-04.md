# Integridad y recuperación de importaciones CSV — 4-DIC-2026

## Alcance revisado

Se revisó la cadena de importación para los cinco tipos soportados por PRI:

- Productos.
- Ventas diarias.
- Inventario.
- Historial de precios.
- Tickets POS con sus líneas individuales.

La revisión cubre validación de CSV en Python, escritores RPC, persistencia de procedencia por fila, idempotencia del archivo, tratamiento de errores y pruebas automatizadas. No equivale a conciliación con un POS/ERP real ni a certificación de operaciones en Supabase de producción.

## Controles implementados en el repositorio

- Cada importación tiene un registro de auditoría por sucursal y tipo.
- El ledger `public.csv_import_rows` conserva metadatos por fila, estado, tabla/registro destino y código de error sanitizado. No almacena el contenido crudo del CSV ni hashes no protegidos de filas predecibles.
- La clave única `(import_id, source_row_number)` impide registrar dos resultados para la misma fila de una importación.
- Las escrituras de productos, ventas diarias, inventario y precios se ejecutan mediante RPC transaccionales con procedencia. Para POS, un ticket completo y todas sus líneas se guardan como una unidad.
- Las funciones validan identidad autenticada, permiso de importación y permiso de negocio, estado/propietario de la importación, sucursal y pertenencia del producto.
- Usuarios autenticados tienen lectura del ledger sujeta a RLS y permisos; no tienen INSERT/UPDATE/DELETE directo. `anon` no tiene acceso.
- Inventario se importa como snapshot absoluto y se convierte en delta de movimiento bloqueado, no en un upsert directo del saldo.
- Precios generan observaciones append-only; no sobrescriben el historial.
- Un ticket POS no se importa parcialmente si una línea del mismo ticket falla validación. Si una línea inválida no permite identificar el ticket con seguridad, se bloquea el archivo completo.

## Política de duplicados y recuperación

La política es deliberadamente *fail closed*:

| Situación | Resultado | Escrituras nuevas |
|---|---|---:|
| Mismo archivo y estado anterior `completed` | `duplicate` | No |
| Mismo archivo y estado `partial` o `failed` | `recovery_required` | No |
| Mismo archivo en `processing`, `pending` o estado desconocido | `manual_intervention` | No |
| Error al guardar una fila/ticket | Se registra fallo cuando la conexión lo permite | Solo transacciones confirmadas |

No se reejecuta automáticamente un archivo parcial o fallido. Primero se debe reconciliar el ledger con los registros de negocio y corregir la fuente. Si la conexión se pierde después de un commit, la evidencia de fila permite determinar qué llegó a confirmarse; cuando la evidencia no es suficiente, se requiere intervención manual.

Para filas de producto y ventas diarias, una repetición de la misma fila en el mismo import queda bloqueada por la clave única del ledger y no crea una segunda fila de procedencia. Inventario y precios reconocen una fila ya confirmada y devuelven el resultado previo sin repetir la escritura. POS verifica el conjunto completo de líneas y el contenido del ticket antes de reconocer una repetición; un mismo ID externo con contenido diferente se rechaza.

El contador de errores expande los errores agrupados mediante `rows_failed`. Si un ticket de cuatro líneas se rechaza como unidad, el contador refleja cuatro filas, no un único mensaje de error. También se corrigió el camino de recuperación cuando el proceso se interrumpe antes de persistir el estado final.

## Pruebas disponibles

Las pruebas de aplicación se encuentran en `tests/test_imports.py` y `tests/test_import_ticket_failure_counts.py`. Las pruebas pgTAP aisladas incluyen:

- `tests/database/32_daily_sales_import_provenance.sql`
- `tests/database/40_csv_import_row_ledger.sql`
- `tests/database/41_product_import_row_provenance.sql`
- `tests/database/42_inventory_import_row_provenance.sql`
- `tests/database/43_price_import_row_provenance.sql`
- `tests/database/44_individual_sales_import_row_provenance.sql`

Estos escenarios prueban RLS, privilegios, permisos, límites de fila, sucursal/tenant, procedencia, atomicidad, duplicados y rechazo de payloads incompatibles. Las pruebas corren contra PostgreSQL 17 aislado en GitHub Actions y revierten sus fixtures.

## Contrato RPC de PostgREST

Los escritores de procedencia de productos, inventario, precios y tickets POS implementan su lógica privilegiada en el esquema no expuesto `private`. La aplicación Streamlit llama `supabase.rpc(...)` mediante el esquema público predeterminado, por lo que cada escritor necesita un adaptador público `SECURITY INVOKER` que delegue en la función privada. La importación de ventas diarias ya tenía ese patrón; la migración `20261204140000_public_csv_import_rpc_wrappers.sql` completa los cuatro adaptadores restantes sin mover la lógica privilegiada al esquema expuesto.

La prueba `tests/database/45_public_csv_import_rpc_contract.sql` verifica que los cuatro endpoints públicos existen, que `authenticated` puede ejecutarlos, que `anon` no puede y que cada llamada llega a la validación privada. GitHub Actions ejecuta esta prueba junto con el resto de pgTAP.

La interfaz también verifica, antes de habilitar el botón de procesamiento, que exista `csv_import_rows`, que estén presentes las tablas auxiliares requeridas y que el RPC público del tipo seleccionado llegue a su validación (`22023`) con un payload deliberadamente nulo. Si falta una migración, hay caché de API desactualizada o falla la comprobación, la importación queda bloqueada; la sonda no ejecuta escrituras.

## Integración en GitHub

- PR [#218](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/218): ledger de filas multi-tenant y escritores atómicos de ventas diarias/productos.
- PR [#219](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/219): snapshot de inventario con procedencia.
- PR [#220](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/220): historial de precios con procedencia.
- PR [#221](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/221): importación atómica de tickets POS.
- PR [#222](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/222): rechazo de tickets incompletos cuando falla cualquier línea.
- PR [#223](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/223): conteo correcto de filas rechazadas durante recuperación interrumpida.

Las PR #222 y #223 pasaron sus controles de CI antes de fusionarse. La CI posterior a la fusión de #223 debe verificarse sobre el SHA de `main` antes de declarar la integración totalmente cerrada.

## Límites y trabajo pendiente

1. Las migraciones de procedencia de esta etapa están versionadas en `migrations/` y se prueban en PostgreSQL aislado. **No se aplicaron a Supabase de producción**.
2. No se ha ejecutado una importación con exportaciones auténticas de un POS/ERP de cliente.
3. Falta conciliar conteos, importes, descuentos, impuestos, anulaciones, devoluciones, SKU y períodos contra el sistema fuente.
4. El comportamiento fail-closed puede requerir intervención humana en importaciones incompletas; no se ha habilitado replay automático.
5. No se ha ejecutado una restauración de backup que incluya estas tablas y evidencias.
6. La aceptación E2E de navegador y el commit realmente servido por Streamlit Cloud siguen siendo validaciones separadas.

**Conclusión:** la integridad técnica de los importadores está cubierta por código y pruebas automatizadas aisladas; no debe confundirse con aceptación de datos reales ni con autorización para desplegar migraciones en producción.
