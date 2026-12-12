# PRI — Captura móvil de productos y sistema de códigos de barras

**Fecha:** 12 de diciembre de 2026  
**Estado:** requisito funcional y diseño; pendiente de implementación y pruebas.  
**Alcance:** global para todas las organizaciones PRI, sucursales y sectores, sujeto a permisos.

## 1. Objetivo

Permitir que un usuario autorizado use la cámara de su teléfono para escanear el código de barras de un producto y que PRI lo identifique. Si el producto ya existe en el catálogo de la organización, abrir su ficha inmediatamente. Si no existe, iniciar un alta rápida prellenada con la información confiable disponible y guardar el producto en el catálogo solo después de que el usuario confirme los datos obligatorios.

El flujo debe funcionar también con lectores físicos USB/Bluetooth que actúan como teclado en computadoras y terminales de caja.

## 2. Experiencia móvil: escanear y agregar

1. El usuario abre **Productos > Escanear** desde un teléfono.
2. PRI solicita permiso de cámara y muestra un lector dentro de la aplicación web.
3. El lector reconoce simbologías comerciales y logísticas admitidas.
4. PRI valida formato y dígito de control cuando corresponda, normaliza el código y consulta el catálogo de la organización activa.
5. **Si existe:** muestra producto, presentación, código, precio vigente, unidad y estado de inventario, de acuerdo con los permisos.
6. **Si no existe:** abre un formulario de alta rápida con el código ya capturado.
7. PRI intenta enriquecer el formulario con fuentes autorizadas: catálogo propio, catálogo de proveedor autorizado o servicio externo configurado. Cada dato debe indicar su procedencia y nivel de confianza.
8. El usuario revisa y confirma nombre, marca, presentación, categoría, unidad y precio de venta. Los campos no confirmados no se inventan.
9. Al guardar, PRI crea el producto y sus códigos alternativos en una sola operación validada, con control de duplicados y auditoría.
10. La ficha recién creada queda disponible inmediatamente en la tabla de productos y en las funciones autorizadas de inventario/venta.

## 3. Precio y datos del producto: regla crítica

Un código EAN/UPC/GTIN identifica una referencia comercial, pero normalmente **no contiene el precio de venta del comercio**. El precio depende de la organización, sucursal, moneda, impuestos, promociones y vigencia.

Por tanto:
- El precio se obtiene del catálogo/lista de precios del propio comercio o de una fuente de precios autorizada.
- Si no hay precio disponible, mostrar **Precio pendiente** y pedir al usuario que lo introduzca o importe; nunca inventar un precio.
- No confundir precio sugerido del fabricante, precio de otro comercio, costo de compra y precio de venta.
- Nombre, marca, descripción, imagen y presentación obtenidos de un catálogo externo se marcan con fuente; el usuario puede corregirlos antes de crear.
- El dato externo nunca sobrescribe silenciosamente un precio o ficha ya mantenidos por la organización.
- Mantener historial de cambios de precio y permisos de edición existentes.

## 4. Simbologías y formatos

Diseñar el lector y el modelo para:
- EAN-13 y EAN-8.
- UPC-A y UPC-E.
- GTIN-14 / ITF-14 para cajas y embalajes.
- Code 128 y Code 39 para códigos internos/logísticos.
- QR para flujos internos o datos estructurados.

El soporte real depende de la biblioteca de lectura, cámara, navegador y calidad de impresión. Mostrar errores de lectura y permitir entrada manual del código.

## 5. Códigos múltiples y empaques

Un producto puede tener varios identificadores:
- Unidad individual.
- Paquete o multipack.
- Caja/master case.
- Código interno del comercio.
- Códigos de proveedor.

Guardar relación entre código, producto, presentación, unidad de medida y factor de conversión. No asumir que una caja equivale a una unidad. El GTIN de una caja puede identificar una presentación distinta y debe mapearse explícitamente.

## 6. Prevención de duplicados y catálogo global

- Aplicar unicidad del código normalizado dentro del alcance de catálogo definido por PRI y reglas de propiedad del código.
- Detectar conflictos antes de guardar: código ya asignado a otro producto, presentación o tenant.
- No bloquear códigos internos legítimamente reutilizados por organizaciones distintas cuando el alcance sea local; mantener aislamiento entre tenants.
- Permitir revisión y resolución por Owner/rol autorizado, con auditoría.
- No fusionar productos automáticamente solo porque coincidan nombre, marca o descripción.

## 7. Escaneo para operaciones

El mismo lector puede servir para:
- Consultar ficha y existencia.
- Alta rápida de producto.
- Conteo físico e inventario.
- Recepción de compras/mercancía.
- Transferencias y ajustes autorizados.
- Picking y preparación de pedidos.
- Venta en caja cuando exista un flujo POS habilitado.

Cada operación debe tener contexto explícito. Escanear en pantalla de alta no debe registrar una venta; escanear en recepción no debe hacer un ajuste de inventario sin confirmación.

En ventas, el escaneo añade el artículo a una transacción abierta; el precio se resuelve desde la lista vigente de la sucursal y las reglas comerciales. El descuento de stock se realiza únicamente al confirmar la venta mediante operación transaccional/idempotente y reglas de inventario. No descontar al mero acto de escanear ni duplicar el descuento cuando llegue la confirmación POS externa.

## 8. UX y compatibilidad técnica

- Interfaz responsive, usable en Android/iOS y navegadores compatibles.
- Solicitar cámara solo dentro de una acción iniciada por el usuario y explicar permisos.
- Preferir cámara trasera; permitir cambiar cámara, linterna si el dispositivo la soporta, enfoque y captura manual.
- Mostrar estado de lectura, vibración/sonido opcional y confirmación visual accesible.
- Soportar HTTPS, manejo de permisos denegados y alternativa de lector USB/Bluetooth o entrada manual.
- Detener la cámara al salir de la pantalla o al completar la operación.
- No enviar imágenes del producto a terceros por defecto; OCR/enriquecimiento externo requiere configuración y aviso.
- Si la conexión se interrumpe, no mostrar guardado exitoso; conservar un borrador local seguro solo si se implementa explícitamente sincronización offline con resolución de conflictos.

## 9. Seguridad, permisos y auditoría

- Usar sesión autenticada de PRI y organización/sucursal activa.
- Respetar permisos de productos, precios, inventario, compras y ventas por separado.
- El usuario solo crea o modifica productos en organizaciones y sucursales a las que pertenece.
- Aplicar RLS y validación de servidor; no confiar en el identificador de organización enviado por el navegador.
- Registrar usuario, organización, sucursal, fecha, código escaneado, fuente de datos y cambios confirmados.
- No almacenar video ni imágenes de cámara si no son necesarias.
- No exponer catálogos de otros tenants ni datos privados de otros comercios.

## 10. Criterios de aceptación

1. Un usuario autorizado escanea con teléfono un EAN/UPC válido y PRI encuentra el producto existente.
2. Si el código no existe, se abre alta rápida con el código prellenado.
3. Nombre y atributos se enriquecen solo desde fuentes disponibles y quedan revisables.
4. Precio se obtiene de la lista propia autorizada o queda pendiente; nunca se inventa.
5. Al confirmar, el producto aparece en la tabla del catálogo de la organización correcta.
6. El mismo código no crea duplicados por doble lectura o reintento.
7. Se pueden asociar códigos de unidad, paquete y caja con factores de conversión explícitos.
8. Un usuario sin permiso puede consultar/escaneo solo dentro de las funciones que tiene autorizadas y no puede crear ni cambiar precio.
9. El lector físico USB/Bluetooth y la cámara móvil utilizan el mismo catálogo y reglas.
10. Escanear para consultar/crear no modifica stock ni registra ventas.
11. La venta confirmada actualiza inventario una sola vez según la fuente y transacción válida.
12. La función es reutilizable en todas las organizaciones y sectores, sin personalización exclusiva para un cliente.

## 11. Límites de esta especificación

Este documento incorpora el requisito al diseño del producto, pero no significa que el lector móvil, el enriquecimiento externo, la generación/impresión de etiquetas o el alta automática ya estén implementados. Cada función debe desarrollarse, probarse en dispositivos reales y verificarse con el esquema, permisos y flujos operativos actuales de PRI.
