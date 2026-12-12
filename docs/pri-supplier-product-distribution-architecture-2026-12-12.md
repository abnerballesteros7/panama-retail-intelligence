# PRI — Visibilidad de productos distribuidos en clientes

**Fecha:** 12 de diciembre de 2026  
**Estado:** arquitectura funcional inicial; pendiente de revisión de esquema, permisos y pruebas.  
**Alcance:** capacidad transversal para proveedores y distribuidores, integrada en los perfiles empresariales existentes. No crea un módulo principal nuevo.

## 1. Objetivo

Permitir que una organización proveedora consulte, desde su propio perfil de PRI, el desempeño y la disponibilidad de sus productos en establecimientos pertenecientes a organizaciones clientes independientes.

Ejemplo: Lácteos Rafa consulta el queso Rafa vendido y disponible en Super Carnes — Albrook Mall. Super Carnes conserva el control de su organización, sus sucursales y su información comercial privada.

La misma capacidad debe servir para cualquier proveedor, distribuidor, fabricante o marca, sin lógica especial para Rafa.

## 2. Ubicación en la experiencia existente

- No añadir una opción al menú lateral.
- Integrar una sección contextual dentro de **Productos** (y resúmenes compactos en **Inicio** si el rol tiene acceso).
- En el perfil del proveedor, mostrar una vista de sus productos distribuidos: establecimiento, sucursal, stock reportado, unidades vendidas en el período, última sincronización y estado de reposición.
- Mantener la administración del catálogo propio en el flujo actual de Productos.
- Los detalles operativos de cada establecimiento siguen disponibles únicamente para los usuarios autorizados de la organización minorista.

La vista del proveedor es de consulta. No permite modificar el inventario, los precios, las ventas ni el catálogo del cliente.

## 3. Modelo de negocio: relación explícita entre organizaciones

El modelo actual de PRI organiza `products`, `inventory`, `daily_sales`, `sales` y `sale_items` por `supermarket_id`, que representa una sucursal dentro de una organización. Ese alcance funciona para sucursales propias, pero no representa por sí solo una relación proveedor–cliente entre dos organizaciones independientes.

Antes de exponer información entre organizaciones se requiere una relación de distribución explícita:

1. El proveedor solicita vincularse con una organización cliente.
2. Un Owner autorizado de la organización cliente acepta y define qué sucursales y qué productos pueden compartirse.
3. Se crea el mapeo entre el producto del proveedor y el producto que existe en el catálogo del minorista. Priorizar GTIN/EAN/UPC; permitir SKU externo como alternativa, con confirmación cuando no sea inequívoco.
4. El minorista puede suspender o revocar el acceso. La revocación debe cortar nuevas lecturas inmediatamente sin borrar el historial de auditoría.
5. El proveedor solo ve las combinaciones de producto y sucursal aprobadas.

No inferir una relación comercial por coincidencia de nombres, marcas, códigos o por la mera existencia de una venta.

## 4. Datos visibles para el proveedor

Por cada producto y punto de venta autorizado:

- Nombre y código del producto del proveedor.
- Establecimiento y sucursal autorizados.
- Existencia actual reportada por el sistema fuente.
- Unidades vendidas en rangos diarios, semanales y mensuales.
- Fecha/hora de la última sincronización y antigüedad del dato.
- Estado: disponible, bajo mínimo, agotado o dato desactualizado.
- Umbral de reposición y alerta, según configuración autorizada.
- Historial resumido de ventas y cambios de existencia.

No exponer al proveedor, salvo autorización específica y justificada: tickets completos, clientes finales, datos personales, cajeros, medios de pago, márgenes, precios de compra, ventas de otros productos, inventario total de la tienda ni indicadores globales del minorista.

Las métricas de ventas para el proveedor deben ser agregadas por producto, sucursal y período. La información no autorizada no debe llegar al navegador para luego ocultarse en la interfaz.

## 5. Inventario: fuente de verdad y semántica

Una venta individual no siempre basta para conocer el stock actual. Para mostrar una existencia fiable, PRI necesita una de estas fuentes:

- **Snapshot de inventario POS/ERP:** cantidad disponible reportada por el sistema fuente, con timestamp y sucursal.
- **Libro completo de movimientos:** saldo inicial más ventas, devoluciones, recepciones, transferencias y ajustes, todos con identificadores idempotentes y orden temporal verificable.

No calcular ni afirmar stock actual restando únicamente las ventas si no se conocen saldo inicial, devoluciones, recepciones, mermas, ajustes y transferencias.

El estado debe distinguir:
- `current`: dato dentro de la ventana de frescura acordada.
- `stale`: existe un dato, pero superó la ventana de frescura.
- `unknown`: no existe una observación suficiente.
- `out_of_stock`: el sistema fuente reporta cero, con timestamp y procedencia.

Una ausencia de filas no equivale a cero. Un dato antiguo no debe mostrarse como stock actual.

### Importante: comportamiento actual comprobado

La importación de tickets POS actual registra `sales` y `sale_items` de forma atómica e idempotente por ticket y sucursal. Ese flujo no demuestra por sí solo que la tabla `inventory` se haya descontado automáticamente por cada ticket. La implementación futura debe definir y probar una ruta transaccional de actualización de stock o consumir snapshots/movimientos completos del POS/ERP; no se debe anunciar el descuento automático hasta que esté implementado y validado.

La evidencia histórica de disponibilidad (`branch_product_availability_evidence`) tampoco debe confundirse con un saldo de inventario en vivo: documenta observaciones de disponibilidad y tiene su propio ciclo de revisión.

## 6. Ventas, devoluciones y consistencia

- Ingerir tickets/líneas con identificador externo estable y clave de idempotencia por sistema fuente, sucursal y ticket.
- Soportar anulaciones, devoluciones y notas de crédito como eventos compensatorios; no borrar ni sobrescribir ventas históricas.
- Evitar doble conteo entre ventas individuales POS y ventas diarias agregadas. Mantener las fuentes separadas hasta tener reglas de conciliación.
- Registrar fuente, hora de origen, hora de recepción, sucursal, mapeo de producto y estado de validación.
- Señalar períodos incompletos y errores de sincronización; nunca convertir datos faltantes en cero.

## 7. Seguridad y privacidad entre tenants

- La organización minorista es propietaria y autorizadora de los datos de inventario y ventas de sus sucursales.
- La autorización debe ser explícita, revocable, limitada por sucursal, producto y tipo de dato.
- RLS debe aplicar la relación activa y el alcance compartido en el servidor. No confiar en filtros enviados por Streamlit ni en ocultar columnas en UI.
- El proveedor consulta únicamente vistas/RPC de lectura limitada, con su cliente Supabase autenticado. No usar service-role en el workspace.
- Separación de funciones: el minorista administra concesiones; el proveedor administra su catálogo y sus umbrales de alerta dentro del alcance permitido.
- Registrar quién autorizó, qué alcance aprobó, cambios, revocaciones y accesos relevantes.
- Probar expresamente lecturas cruzadas no autorizadas, revocación, mapeos a otra sucursal y acceso a productos no compartidos.

No se debe crear una política RLS que permita a un proveedor leer directamente las tablas completas del minorista.

## 8. Alertas de reposición

La alerta se calcula por producto y sucursal compartidos:
- agotado: stock reportado = 0;
- reposición: stock reportado > 0 y <= mínimo acordado;
- disponible: stock reportado > mínimo;
- dato desactualizado/desconocido: no emitir un falso agotamiento; mostrar alerta de sincronización.

El mínimo puede configurarse por el minorista o acordarse con el proveedor, pero el proveedor no puede modificar el stock ni forzar el umbral del minorista sin permiso.

## 9. Integración con sistemas externos

El Centro de Integración de Datos existente puede ser el punto de configuración para conectar POS/ERP y recibir archivos, API o webhooks. El catálogo actual de conectores es orientativo; no significa que exista una conexión activa.

Cada conexión requiere:
- identidad y credenciales gestionadas en servidor;
- autorización del minorista y sucursales permitidas;
- mapeo de productos;
- contrato versionado para inventario, ventas y devoluciones;
- idempotencia, reintentos, control de secuencia y trazabilidad;
- validación con datos reales y conciliación contra el POS/ERP.

Los archivos manuales pueden servir como primera vía de incorporación, pero deben conservar su nivel de confianza declarado y no presentarse como fuente POS autenticada.

## 10. Fases de implementación propuestas

### Fase A — Contrato y modelo
- Auditar esquema real, claves, constraints, RLS, permisos y funciones existentes.
- Definir tablas/relaciones aditivas para invitación/consentimiento de distribución, mapeo producto–sucursal, snapshots o eventos de stock y estado de sincronización.
- Definir permisos mínimos y RPC/vistas de lectura agregada.
- No aplicar migraciones ni escribir en producción durante esta fase.

### Fase B — Seguridad y persistencia
- Implementar migraciones aditivas y funciones transaccionales.
- Probar en PostgreSQL 17/RLS con dos organizaciones independientes.
- Verificar aislamiento, revocación, idempotencia y corrección de stock.

### Fase C — Interfaz dentro del perfil
- Añadir la sección de distribución en el módulo existente Productos.
- Mostrar solo productos y sucursales compartidos.
- Añadir alertas y frescura de datos sin crear una nueva opción de navegación.

### Fase D — Conectores y piloto
- Conectar primero un POS/ERP o formato real de un establecimiento piloto.
- Conciliar ventas, devoluciones y stock contra reportes del sistema fuente.
- No habilitar alertas operativas ni prometer tiempo real hasta aprobar las pruebas de completitud y frescura.

## 11. Criterios de aceptación

1. Un Owner de Super Carnes puede autorizar a Lácteos Rafa únicamente para productos y sucursales seleccionados.
2. Rafa puede ver el queso autorizado en Albrook Mall, pero no el catálogo, ventas ni stock de otros productos de Super Carnes.
3. Una venta validada aparece en el resumen del producto, sin duplicarse al reintentar la sincronización.
4. El stock visible procede de un snapshot o libro completo de movimientos; no se estima desde ventas parciales.
5. Una devolución o anulación corrige los agregados y el saldo según el contrato de origen.
6. Un dato vencido se marca como desactualizado; no se presenta como actual.
7. Al revocar el permiso, Rafa pierde acceso a nuevas lecturas inmediatamente.
8. No se añaden opciones al menú principal.
9. No se realizan escrituras ni migraciones de producción sin autorización específica.
10. La función es reutilizable para otros proveedores y sectores.
