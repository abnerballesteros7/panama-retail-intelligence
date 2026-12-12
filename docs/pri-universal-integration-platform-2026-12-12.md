# PRI — Plataforma universal de integraciones

**Fecha:** 12 de diciembre de 2026  
**Estado:** especificación técnica para implementación; no representa conectores activos ni compatibilidad certificada.

## Principio de compatibilidad abierta
PRI no dependerá de una lista cerrada de marcas. La compatibilidad se construirá por capacidades y protocolos, mediante adaptadores reemplazables que convierten los datos de cada proveedor al contrato canónico de PRI.

La promesa correcta es: **PRI puede incorporar un sistema cuando exista una vía técnica y autorizada de acceso a sus datos**. No se afirmará compatibilidad directa con un producto concreto hasta completar una prueba con su versión y configuración reales. Un sistema cerrado sin exportación ni interfaz accesible no puede integrarse de forma fiable por software externo.

## Vías de conexión
- Archivos: CSV, TSV, XLSX, XLS, JSON, XML, PDF seleccionable, PDF escaneado/imágenes mediante OCR con revisión humana; SFTP/FTPS; carga manual y programada.
- Interfaces: API REST/JSON, SOAP/XML, webhooks, OAuth 2.0, API keys, certificados, firma HMAC, GraphQL y mensajería AMQP/MQTT/Kafka cuando el sistema lo soporte.
- Bases de datos: PostgreSQL, MySQL/MariaDB, SQL Server, Oracle, ODBC/JDBC; TLS, privilegios mínimos y preferencia por vistas de solo lectura.
- Sistemas locales/legados: agente o bridge autorizado, exportaciones del software y adaptadores versionados. RPA solo como último recurso y con validación.

## Sectores y familias
POS, cajas registradoras, comercio electrónico, ERP, contabilidad, facturación, WMS, CRM, compras, distribución, rutas, logística, fabricantes, mayoristas, importadores, supermercados, farmacias, ferreterías, restaurantes, comercios y sistemas propios o legados. La compatibilidad depende de producto, edición, versión, módulos, permisos e interfaces disponibles.

## Contrato canónico
Normalizar organización, sucursal, ubicación, producto, variante, SKU, GTIN/EAN/UPC, unidades y equivalencias; snapshots y movimientos de inventario; tickets y líneas; devoluciones y anulaciones; compras, órdenes, proveedores, facturas, recepciones, precios, lotes y vencimientos cuando apliquen. Cada registro conserva sistema/ID de origen, sucursal, hora del evento, recepción, versión de esquema, idempotencia y estado de validación. Los campos ausentes permanecen nulos.

## Arquitectura lógica
1. Connector Registry para sistema, versión, capacidades, tenant, estado y alcance.
2. Credential Vault del lado servidor.
3. Adaptadores con paginación, cursores incrementales, límites y traducción.
4. Ingestion Gateway con autenticación, firma, validación y rate limits.
5. Canonical Mapper para unidades, moneda, fechas e identificadores.
6. Staging/Validation para vista previa, errores y cuarentena.
7. Reconciliation Engine para comparar totales y saldos.
8. Operational Writer mediante RPC/transacciones existentes y RLS.
9. Scheduler/Retry Queue con backoff, dead-letter y recuperación.
10. Observability con historial, latencia, última sincronización y errores sin secretos.

Los conectores se ejecutan en workers/servicios del lado servidor. Streamlit es interfaz de configuración y supervisión, no un proceso de conexiones permanentes.

## Integridad y seguridad
- Idempotencia por sistema, sucursal y registro externo; reintentos seguros y orden de eventos.
- Devoluciones/anulaciones como eventos compensatorios.
- Separar snapshot de inventario y libro completo de movimientos.
- No derivar stock actual de tickets parciales; distinguir current, stale, unknown y out_of_stock.
- No convertir ausencia de datos en cero; conciliar contra reportes de origen.
- Aislamiento multiempresa, RLS, consentimiento explícito y alcance mínimo.
- Secretos en servidor, TLS, rotación/revocación, firma de webhooks, protección contra replay, auditoría y pruebas de acceso cruzado.

## Estados de conexión
Disponible para configurar; configurada; conectada (autenticación y lectura de prueba); sincronizando; activa y validada (esquema, idempotencia y conciliación aprobados); con advertencias; desconectada/revocada/fallida. El catálogo de marcas nunca equivale a conexión activa.

## Etapas
1. Núcleo de adaptadores, contrato canónico, registro y pruebas.
2. Gateway, vault, worker, API REST, webhooks y SFTP.
3. Conectores de bases de datos y agente local.
4. Adaptadores versionados para POS/ERP concretos de pilotos.
5. Certificación operacional: autenticación, mapeo, sincronización sin pérdida/duplicados, conciliación, devoluciones, recuperación, aislamiento, revocación y observabilidad.

## Estado actual
Esta especificación define el objetivo; no afirma que los conectores estén implementados, desplegados ni certificados. La rama actual permite importar CSV, XLSX, XLS y PDF con texto seleccionable. POS/ERP, bases de datos, API, webhooks, SFTP, OCR, workers, gateway, vault, scheduler y adaptadores específicos requieren implementación y pruebas. No realizar migraciones, escrituras de producción, contratar servicios, publicar endpoints ni desplegar workers sin autorización específica.
