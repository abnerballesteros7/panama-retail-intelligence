# Stage 7.18 — Arquitectura de confianza y autenticidad de fuentes POS/ERP

**Fecha:** 2 de diciembre de 2026  
**Estado:** diseño técnico para revisión; no implementa autenticación de fuentes ni habilita pronósticos.  
**Dependencias:** trazabilidad de importaciones (7.10–7.11), evidencia operativa aprobada (7.7), disponibilidad por producto (7.12–7.17).

## 1. Objetivo y decisión principal

Definir qué tendría que demostrar PRI antes de afirmar que un archivo o flujo de ventas/disponibilidad proviene de un POS/ERP autorizado.

La decisión central es separar cuatro propiedades que hoy no deben confundirse:

1. **Identidad del actor:** quién inició la carga en PRI.
2. **Integridad del artefacto:** si los bytes revisados son los mismos que se recibieron.
3. **Autenticidad del origen:** si una identidad de sistema POS/ERP previamente verificada emitió o firmó ese artefacto.
4. **Completitud y veracidad operacional:** si el origen incluyó todo el período, sucursales, productos y eventos esperados, y si los datos representan correctamente la operación.

La autenticación criptográfica puede respaldar la tercera propiedad. No demuestra por sí sola la cuarta. Ningún archivo debe pasar a ser confiable únicamente porque un usuario lo cargó, declaró un período, aprobó una revisión o proporcionó un SHA-256.

**Decisión de seguridad:** mantener `source_authenticity_verified = false` y `forecast_eligible = false` para todas las importaciones manuales actuales. No inferir confianza desde `csv_imports`, `daily_sales_import_observations`, el digest actual ni la aprobación de evidencia operacional.

## 2. Estado actual comprobado y límites

El flujo actual de ventas diarias:

- recibe un CSV en la interfaz Streamlit;
- calcula SHA-256 sobre los bytes recibidos para detectar duplicados;
- pide al usuario un período de cobertura declarado;
- valida las filas y registra la importación;
- persiste cada observación aceptada junto con la fila de origen mediante una RPC transaccional;
- conserva trazabilidad de actor, sucursal, período declarado y filas procesadas.

Los archivos se procesan en memoria y no se conservan como artefactos originales. La tabla de snapshots conserva observaciones aceptadas, no necesariamente todos los bytes, encabezados, filas rechazadas ni metadatos originales del export.

Por tanto, el estado actual permite reconstruir qué filas aceptó PRI de una carga y detectar identidad de bytes durante el flujo de importación, pero no demuestra que:

- el archivo fue generado por un POS/ERP determinado;
- el usuario no modificó el archivo antes de cargarlo;
- el export contiene todas las transacciones del período;
- los totales coinciden con cierres de caja o reportes de control del sistema fuente;
- el sistema fuente no omitió productos, anulaciones, devoluciones o sucursales.

El mismo límite aplica a evidencia de disponibilidad: aprobación interna, revisión por dos usuarios y digest verifican el proceso y la integridad declarada, no la identidad real del sistema que originó la observación.

## 3. Niveles de confianza

PRI debe exponer estados explícitos, nunca un booleano que oculte la calidad de la prueba.

| Nivel | Nombre | Evidencia mínima | Uso permitido |
|---|---|---|---|
| 0 | `user_declared` | Archivo y declaraciones del usuario | Trazabilidad; no afirmar autenticidad |
| 1 | `operator_reviewed` | Revisión interna, alcance y controles estructurales | Diagnóstico de integridad/completitud estructural; no autenticar POS/ERP |
| 2 | `source_signed` | Firma válida de una identidad de origen previamente verificada sobre un manifiesto canónico y digest del artefacto | Afirmar que la identidad de clave registrada firmó esos bytes y metadatos |
| 3 | `source_connected` | Conector autenticado directamente al sistema fuente, con credencial/identidad administrada y respuesta verificable | Afirmar que PRI obtuvo la respuesta mediante esa integración autenticada |

Reglas:

- Los niveles no se asignan por selección del usuario ni por una columna del CSV.
- Nivel 2 o 3 requiere una identidad de origen registrada, aprobada y vigente.
- Nivel 2 acredita la firma de una clave; la asociación entre esa clave y el POS/ERP depende de un proceso de verificación fuera de banda.
- Nivel 3 acredita el canal/identidad de integración; no certifica que el sistema fuente esté libre de errores.
- Un nivel alto de autenticidad no convierte una importación incompleta en completa.
- Revocación, expiración, rotación o conflicto degradan la evidencia a no verificada y bloquean nuevas evaluaciones que dependan de ella.

## 4. Opción A — Export firmado por POS/ERP

Para proveedores que puedan generar exportaciones firmadas, el artefacto deberá acompañarse de un manifiesto firmado.

### 4.1 Manifiesto canónico mínimo

El manifiesto debe contener, como mínimo:

- versión del esquema y algoritmo de firma;
- identificador único del export y nonce o identificador anti-replay;
- identificador estable del sistema fuente y su instancia;
- identificador externo de la organización y sucursal;
- tipo de dataset: ventas diarias, tickets POS o disponibilidad;
- inicio y fin del período, zona horaria y semántica de fecha comercial;
- nombre lógico y versión del reporte/export;
- SHA-256 del artefacto original exacto;
- número de filas y, cuando el sistema lo permita, conteos/totales de control;
- timestamp de generación UTC;
- identificador/fingerprint de la clave firmante.

La serialización debe ser determinista y estar versionada. La firma debe cubrir todos los campos del manifiesto, incluido el digest. No se debe firmar una representación ambigua que permita cambiar período, sucursal o dataset sin invalidar la firma.

### 4.2 Verificación

El verificador del servidor debe:

1. recuperar la identidad de origen registrada para el tenant y dataset;
2. validar que la clave está activa y autorizada para esa sucursal y tipo de datos;
3. verificar la firma con una implementación criptográfica mantenida y un algoritmo aprobado;
4. recalcular el digest sobre los bytes exactos recibidos y compararlo con el manifiesto;
5. validar período, zona horaria, sucursal, dataset, esquema, límites y timestamp;
6. rechazar export IDs o nonces repetidos y exports fuera de vigencia;
7. conservar el resultado de verificación, versión del verificador y fingerprint de clave;
8. devolver un estado no verificado ante cualquier error, clave desconocida, firma inválida, artefacto ausente o ambigüedad.

El CSV y el manifiesto deben permanecer vinculados de forma inmutable. Si PRI no conserva los bytes originales, no puede volver a verificar el digest ni demostrar qué artefacto exacto fue firmado. La retención del original en almacenamiento privado, con permisos tenant-safe, política de retención y digest de objeto, es por tanto un requisito de diseño para esta opción; todavía no está implementada.

## 5. Opción B — Conector autenticado

Para proveedores con API o integración directa:

- preferir OAuth de máquina, mTLS o credenciales de integración de alcance mínimo, según soporte real del proveedor;
- emitir una identidad de integración distinta de los usuarios humanos;
- limitar cada credencial a una organización, sucursal, dataset y operaciones de lectura necesarias;
- mantener secretos en un gestor de secretos, nunca en tablas legibles por clientes, CSV, logs o código;
- usar TLS, validación de certificados, rotación, expiración, revocación y alertas de uso;
- registrar endpoint/proveedor, identidad autenticada, request/export ID, período, hora de consulta, paginación y controles devueltos;
- aplicar idempotencia y protección contra replay;
- guardar la respuesta original o una referencia inmutable a ella, su digest y el resultado de validación;
- no aceptar URLs, hostnames, certificados o credenciales proporcionados libremente por el LLM o por una petición de usuario sin validación contra una configuración aprobada.

No se debe construir un conector genérico hasta seleccionar un proveedor POS/ERP real y verificar su documentación, mecanismos de autenticación, límites, modelo de sucursales y disponibilidad de reportes de control.

## 6. Registro y ciclo de vida de identidades de origen

Una identidad de origen debe estar vinculada a:

- organización PRI;
- proveedor y producto POS/ERP;
- instancia o cuenta de origen;
- sucursales externas autorizadas y su mapeo a sucursales PRI;
- datasets permitidos;
- método de confianza (firma o conector);
- fingerprint/identificador de clave o principal autenticado;
- fechas de vigencia, estado y versión de configuración;
- actor y evidencia del proceso de verificación;
- última rotación, revocación y motivo.

### Alta

El Owner puede solicitar la vinculación y aportar información, pero no puede convertir por sí solo una clave, dominio o archivo en una fuente autenticada. PRI debe verificar la asociación mediante un canal independiente del mismo archivo que se está evaluando. El procedimiento operativo, responsables y evidencia aceptable deben aprobarse antes de construir la UI.

### Rotación y revocación

- La rotación crea una nueva versión; no sobrescribe la clave histórica.
- Debe existir período de transición explícito si ambas claves pueden coexistir.
- La revocación bloquea nuevas verificaciones inmediatamente.
- Los resultados históricos conservan la clave y versión que se verificaron en su momento, sin presentar una clave revocada como vigente.
- Una clave comprometida invalida la confianza de los artefactos firmados durante el intervalo afectado hasta completar una revisión.
- La restauración requiere una nueva verificación fuera de banda y aprobación auditada.

## 7. Completitud independiente de autenticidad

Aunque la firma o conexión sean válidas, PRI debe verificar por separado:

- período declarado frente al período firmado/consultado;
- cobertura de todas las fechas operativas esperadas;
- sucursales y productos incluidos frente al alcance aprobado;
- conteos de filas y totales de control frente a los reportados por el POS/ERP;
- paginación completa, cursores y ausencia de páginas omitidas;
- tickets anulados, devoluciones, descuentos, ajustes y cierres de caja según semántica del proveedor;
- duplicados, huecos, correcciones y reexportaciones;
- conciliación con una fuente independiente cuando exista.

Los totales de control solo sirven si su definición y procedencia están documentadas. La coincidencia de un total no demuestra que todas las líneas sean correctas. Una firma válida sobre un export incompleto sigue siendo un export incompleto.

No se deben mezclar `daily_sales` y `sales`/`sale_items` para completar huecos hasta tener reglas de conciliación y deduplicación demostradas.

## 8. Modelo de resultado y gates

La evaluación de cada lote debe devolver propiedades separadas:

- `artifact_integrity_verified`
- `source_identity_verified`
- `source_authenticity_level`
- `source_identity_id` y versión de configuración;
- `source_signature_verified` o `connector_authentication_verified`, según el método;
- `source_completeness_verified`
- `structural_completeness_verified`
- `business_reconciliation_verified`
- `availability_evidence_complete`
- `sales_coverage_complete`
- `model_evaluation_approved`
- `forecast_eligible`

La elegibilidad es una conjunción de gates independientes, no una puntuación promedio. Ningún estado parcial se convierte automáticamente en aprobación.

En la etapa actual, los nuevos campos de autenticidad deben permanecer falsos/no verificados. La implementación futura debe preservar explícitamente `forecast_eligible = false` hasta que también exista evaluación de modelo aprobada y aceptación del entorno aislado.

El pipeline experimental de Stage 7.27 conserva una ruta de evaluación en memoria para contratos `caller_supplied_not_verified`. Su persistencia ahora requiere el opt-in explícito `allow_unverified_experimental_persistence=True`; por defecto no escribe artefactos. Este opt-in no cambia el estado de autenticidad ni habilita pronósticos operativos.

## 9. Seguridad, aislamiento y auditoría

- Todas las identidades, claves públicas, configuraciones, artefactos y resultados deben estar vinculados a `organization_id` mediante claves foráneas y RLS.
- Una organización no puede consultar fingerprints, metadatos, archivos, errores detallados ni configuraciones de otra.
- Los usuarios no pueden insertar o editar directamente resultados de verificación.
- Las operaciones de alta, aprobación, rotación, revocación y verificación generan eventos auditables append-only.
- Los procesos de verificación no deben usar `service_role` para operaciones ordinarias de clientes ni saltarse RLS.
- Las credenciales privadas nunca se devuelven al navegador ni se almacenan en claro en Postgres.
- Los errores visibles al cliente deben ser útiles sin revelar secretos, material criptográfico o detalles de otros tenants.
- Los fixtures y pruebas se ejecutan exclusivamente en CI/entorno aislado; nunca contra Supabase Principal.

## 10. Secuencia recomendada

1. **Selección de proveedor:** elegir un POS/ERP piloto real y confirmar qué evidencia firma o API puede ofrecer. Sin proveedor seleccionado no se implementa un verificador genérico.
2. **Prueba de confianza:** validar con el proveedor un export real de prueba, manifiesto, firma/canal, rotación y revocación.
3. **Retención del artefacto:** diseñar almacenamiento privado, inmutable y tenant-safe del original, digest y política de retención.
4. **Registro de fuentes:** definir responsables, proceso fuera de banda, permisos, esquema, auditoría y ciclo de vida.
5. **Verificador:** implementar el método específico, pruebas positivas/negativas, replay, claves desconocidas, expiración, alteración de bytes y mismatch de scope.
6. **Completitud y conciliación:** contrastar conteos y totales del origen con las observaciones aceptadas y el calendario/surtido aprobado.
7. **Piloto aislado:** usar datos autorizados y un tenant de prueba; medir fallos, operación y recuperación.
8. **Aprobación independiente:** solo después evaluar si los resultados pueden alimentar el gate de evaluación del modelo.

## 11. Decisiones todavía abiertas

- Primer proveedor POS/ERP y versión concreta.
- Export firmado frente a API/conector autenticado.
- Quién ejecuta y documenta la verificación fuera de banda.
- Si la gestión de identidades de origen será operada por Super Admin, por un proceso de soporte auditado o por una función delegada futura.
- Almacenamiento privado de originales, retención, costos y borrado legal.
- Totales de control disponibles y reglas de conciliación por proveedor.
- Tratamiento de exportaciones corregidas y períodos reabiertos.
- Algoritmo de firma y política criptográfica compatibles con el proveedor seleccionado.

Estas decisiones no deben resolverse inventando capacidades del proveedor ni añadiendo columnas/migraciones prematuramente.

## 12. No objetivos y restricciones

Este documento no:

- afirma que PRI autentique hoy POS/ERP alguno;
- define una integración con un proveedor no seleccionado;
- crea tablas, buckets, secretos, claves ni endpoints;
- aplica migraciones ni modifica datos de Supabase;
- modifica el importador actual ni conserva nuevos archivos;
- habilita pronósticos, recomendaciones, cobros o acciones operativas;
- certifica precisión, completitud comercial ni preparación para producción.

**Criterio de salida del diseño:** un proveedor piloto y un método verificable de autenticación elegidos, proceso de registro de identidad aprobado, retención de artefactos definida y controles de completitud separados de autenticidad. Hasta entonces, la autenticidad del origen y la elegibilidad predictiva permanecen bloqueadas.
