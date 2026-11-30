# PRI — Libro de movimientos de inventario

## Alcance

Esta entrega incorpora un historial acumulativo de movimientos de inventario por sucursal y producto. No reemplaza el modelo actual de existencias: `inventory` conserva el saldo vigente y `inventory_movements` conserva el historial.

## Operaciones

- **Entrada:** suma unidades al saldo.
- **Salida:** resta unidades al saldo.
- **Ajuste:** aplica una variación positiva o negativa respaldada por un motivo.
- **Saldo inicial:** se genera automáticamente cuando se crea una existencia con saldo positivo.
- **Ajustes automáticos:** las importaciones y las actualizaciones directas del saldo se reflejan como ajustes en el libro.
- **Eliminación de un registro de inventario:** se conserva el historial y se registra el cierre del saldo como ajuste negativo.

Cada movimiento conserva el saldo anterior, la variación, el saldo posterior, el motivo, la referencia opcional, el usuario y la fecha. Las operaciones que cambian el libro y el saldo actual se ejecutan en la misma transacción PostgreSQL.

## Seguridad

- RLS habilitado en `inventory_movements`.
- Lectura requiere `inventory.read` y acceso a la sucursal.
- Inserción requiere `inventory.update` y acceso a la sucursal.
- Las filas deben referenciar productos de la misma sucursal mediante FK compuesta.
- No se conceden permisos de UPDATE ni DELETE sobre el libro.
- El usuario no puede establecer los saldos anterior/posterior: el trigger los calcula y bloquea movimientos que dejarían stock negativo.
- Los movimientos se auditan mediante `log_pri_audit()`.
- Las importaciones existentes siguen usando `inventory`; un trigger captura sus variaciones para no dejar cambios de stock fuera del historial.

## Interfaz

En Workspace → Inventario:
- Registrar entradas, salidas y ajustes con motivo y referencia.
- Configurar el mínimo de reposición por producto sin sobrescribir la existencia.
- Consultar existencias actuales y hasta los 100 movimientos más recientes de la sucursal.
- Los roles con lectura pueden consultar; solo usuarios cuyo rol tenga `inventory.update` pueden escribir (Owner y Manager en los roles predeterminados).

## Límites conocidos

- No hay todavía integración automática con proveedores, facturas o POS para determinar la causa de cada entrada/salida.
- En el momento de activar el libro, la tabla de existencias estaba vacía (0 registros), por lo que no hubo saldos previos que requirieran una apertura inicial retroactiva.
- Las importaciones registran el cambio neto como ajuste automático; una futura integración de compras/ventas podrá registrar su origen transaccional específico.

## Validación técnica transaccional

Se ejecutó el DDL dentro de transacciones de prueba con `ROLLBACK` antes de la activación. Después, la migración `20261130070000_inventory_movement_ledger` fue aplicada al proyecto Supabase de PRI y se verificó la existencia de la tabla, RLS, políticas, permisos, funciones y triggers. Tras la aplicación se repitieron pruebas con una sesión autenticada Owner A, siempre dentro de una transacción revertida. Se comprobó:

- Entrada y salida actualizan el saldo y conservan los saldos anterior/posterior.
- Los movimientos automáticos de INSERT, UPDATE y DELETE directos sobre `inventory` generan el historial esperado.
- Una sesión autenticada Owner A puede operar en su sucursal.
- Un intento de movimiento cross-tenant es rechazado.
- No se permite modificar ni borrar movimientos.
- Las salidas que producirían stock negativo se rechazan y no alteran el saldo.
- El trigger fuerza el usuario y la fecha reales; no acepta suplantación del actor.
- La tabla de movimientos no conserva filas de prueba; las operaciones posteriores a la migración se revirtieron.
- La suite automatizada completa y la construcción de la imagen Docker finalizaron correctamente en GitHub Actions.
- La PR #38 se fusionó a `main` con commit `3a2fa84a1ebe7527e32106931befd268df11e98c`.

La migración quedó aplicada en Supabase. No se crearon datos comerciales ficticios ni se dejaron movimientos de prueba persistentes.
