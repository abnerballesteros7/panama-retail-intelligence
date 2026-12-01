# Stage 7.15 — Persistencia de evidencia de disponibilidad por producto

**Estado:** implementación propuesta en PR; pendiente de CI y revisión.  
**Alcance:** migración aditiva y pruebas pgTAP. No se ha aplicado a Supabase Principal ni a ningún entorno alojado.

## Qué incorpora

- Amplía operational_evidence_batches.evidence_kind con product_availability, sin cambiar la RPC existente para calendario y surtido.
- Crea branch_product_availability_evidence, vinculada al lote, organización, sucursal y producto mediante claves foráneas compuestas.
- Conserva observaciones puntuales (point) e intervalos semiabiertos ([starts_at, ends_at)).
- Admite los estados confirmed_stockout, possible_stockout y confirmed_available.
- Crea submit_product_availability_evidence_batch como SECURITY INVOKER; lote y eventos se insertan en una sola transacción.
- Exige timestamps con Z u offset explícito y los valida contra la cobertura en America/Panama.
- Mantiene el lote en pending; el remitente no puede aprobarlo y el flujo de revisión existente registra aprobación/rechazo/revocación.
- Aplica RLS por sucursal y permisos existentes operational_evidence.read y operational_evidence.submit.
- Niega UPDATE y DELETE directos y limita grants al rol authenticated.
- Añade validación por trigger para impedir que un INSERT directo omita las reglas de lote pendiente, pertenencia del producto y cobertura.

## Categorías de origen aceptadas

- pos_availability_export
- erp_availability_export
- physical_availability_audit
- other_documented_source

El SHA-256 identifica los bytes declarados; no prueba por sí solo que el contenido provenga realmente del ERP/POS. La identidad del origen y su integridad requieren controles adicionales fuera de esta migración.

## Pruebas añadidas

tests/database/33_product_availability_evidence_persistence.sql verifica:
- envío atómico de una observación puntual y un intervalo;
- creación de lote pendiente y evento de envío;
- rechazo de timestamps sin zona, intervalos invertidos, estados desconocidos, digest inválido y productos de otra sucursal;
- aprobación por un Owner distinto del remitente;
- rechazo de envío por Employee sin permiso;
- aislamiento de lectura entre tenants;
- RLS activo y ausencia de permisos de modificación/eliminación.

## Límites deliberados

Esta etapa persiste eventos; todavía no implementa el importador CSV, el adapter de lectura autenticado, la paginación, ni la composición con calendario/surtido/ventas. Tampoco habilita pronósticos, estima demanda perdida, autentica criptográficamente el ERP/POS, ni cambia datos históricos existentes.

La migración queda pendiente de ejecución por el propietario de Supabase después de revisar y aprobar el PR y su CI. forecast_eligible permanece desactivado.
