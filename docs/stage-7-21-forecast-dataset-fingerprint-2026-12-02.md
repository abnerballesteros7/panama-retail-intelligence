# PRI Intelligence — huella reproducible del dataset de pronóstico (etapa 7.21)

**Estado:** implementado en prototipo experimental; pendiente de CI y revisión  
**Fecha:** 2026-12-02  
**Alcance:** identificar de forma determinista la serie diaria normalizada utilizada por el motor de evaluación.

## 1. Contrato

Cada resultado de `forecast_product_demand` incluye `dataset_fingerprint` con:

- algoritmo: SHA-256;
- versión de canonicalización: `pri_forecast_daily_series_v1`;
- digest hexadecimal de 64 caracteres.

La entrada canónica contiene la versión del contrato, el identificador de sucursal, el identificador de producto y todas las observaciones diarias ordenadas. Cada unidad se representa mediante `float.hex()` para evitar diferencias de serialización decimal entre ejecuciones. El objeto se serializa como JSON UTF-8 con claves ordenadas y separadores compactos antes de calcular el digest.

## 2. Propiedades verificadas

- Reordenar las filas de entrada no cambia la huella, porque el motor normaliza y ordena la serie antes de evaluarla.
- Cambiar una unidad diaria cambia la huella.
- Cambiar sucursal o producto cambia la huella, incluso si los valores diarios coinciden.
- La versión de canonicalización permite evolucionar el formato sin confundir huellas generadas por contratos distintos.

## 3. Límites de seguridad y confianza

La huella identifica el contenido normalizado recibido por el motor. No demuestra quién produjo los datos, no verifica una firma del proveedor, no acredita que un POS/ERP sea auténtico y no prueba que los registros sean verdaderos o completos. Un actor puede calcular SHA-256 sobre datos falsos.

La autenticidad de origen, la reconciliación de cobertura histórica, la disponibilidad física, la evaluación del modelo y la aprobación operativa siguen siendo puertas independientes. La clasificación del dataset permanece `caller_supplied_not_verified`.

## 4. Alcance de esta etapa

Cambio limitado al motor experimental de Python y sus pruebas. No introduce tablas, migraciones, almacenamiento de artefactos, secretos, conectores, llamadas de red, acceso a Supabase, activación de pronósticos ni recomendaciones de compra/reposición. No modifica datos ni configuración de producción.

## 5. Pruebas

Se agregan pruebas para estabilidad ante reordenamiento, sensibilidad a cambios de contenido, separación por sucursal/producto y advertencia explícita de que SHA-256 no autentica el POS/ERP.
