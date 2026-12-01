# Stage 7 — Arquitectura de aprendizaje híbrido de PRI Intelligence

**Fecha:** 1 de diciembre de 2026  
**Estado:** diseño de arquitectura para revisión. No implementa entrenamiento, no crea tablas ni modifica Supabase.  
**Decisión de producto:** aprendizaje híbrido, con aislamiento estricto por organización y contribución global voluntaria y explícita.

## 1. Resumen ejecutivo

PRI Intelligence tendrá dos niveles complementarios:

1. **Modelo general (global):** aprende patrones comerciales transferibles a partir de datos que las organizaciones hayan autorizado expresamente para ese propósito. Si no hay consentimiento válido, la organización queda fuera del conjunto de entrenamiento global.
2. **Modelos especializados (tenant-specific):** modelos o calibraciones aislados que aprenden del historial propio de cada organización y sucursal. Sus datos, parámetros y artefactos no se comparten con otros clientes.

La predicción de una organización combina, cuando sea apropiado, el modelo general aprobado con la especialización local. El sistema debe funcionar también cuando una organización no participa en el entrenamiento global: en ese caso usa el modelo general construido con datos autorizados/sintéticos/públicos y la especialización basada exclusivamente en sus propios datos.

**No significa que el modelo se actualice en cada conversación ni que Gemini aprenda automáticamente de las ventas.** El aprendizaje ocurre mediante pipelines controlados de entrenamiento, evaluación, aprobación y despliegue de versiones.

## 2. Objetivos y no objetivos

### Objetivos
- Mejorar pronósticos por producto, sucursal y horizonte.
- Capturar patrones generales autorizados sin exponer datos de un cliente a otro.
- Adaptar predicciones a estacionalidad, volumen y comportamiento local.
- Medir si cada nueva versión mejora frente a baselines y versiones previas.
- Mantener trazabilidad de datos, consentimiento, código, parámetros y artefactos.

### No objetivos iniciales
- Entrenar un LLM propio desde cero.
- Aprendizaje online automático en cada venta o chat.
- Compartir historiales, tickets, SKU, precios, inventario o datos identificables entre clientes.
- Entrenar con datos de clientes por defecto o asumir que anonimizar basta como permiso.
- Ejecutar compras, modificar inventario o precios automáticamente.
- Prometer precisión sin evaluación temporal representativa.

## 3. Capas de arquitectura

### A. Ingesta y gobierno de datos
- La fuente se identifica por organización, sucursal, producto, fecha, sistema y lote.
- El backend verifica permisos y alcance; ningún ID proporcionado por el navegador o LLM concede acceso.
- Se mantiene la distinción entre cero ventas, día cerrado, dato faltante y disponibilidad desconocida.
- Se registra procedencia, calidad, cobertura, correcciones y política de retención.
- Datos de POS y daily_sales no se mezclan hasta disponer de conciliación demostrada.
- La contribución a entrenamiento global requiere consentimiento explícito, documentado, específico y revocable según contrato/política. La participación en PRI no implica consentimiento para entrenamiento compartido.

### B. Preparación y características
- Normalización de calendario comercial, unidades, productos y sucursales.
- Validación de continuidad, duplicados, extremos, devoluciones, promociones, precios y quiebres de stock cuando existan.
- Construcción de variables temporales y comerciales con ventanas de tiempo reproducibles.
- Separación temporal de entrenamiento, validación y prueba para evitar fuga de futuro.
- Ninguna variable se incorpora si su cobertura y semántica no están demostradas.

### C. Entrenamiento global autorizado
- Solo recibe datasets aprobados para contribución global.
- Se elimina o transforma la información directa de identificación que no sea necesaria, pero esto no sustituye el consentimiento ni una revisión de riesgo de reidentificación.
- Se agregan controles de cohortes mínimas y supresión de grupos pequeños para reducir filtraciones.
- Se evalúa el riesgo de memorización, extracción de datos y pertenencia al conjunto de entrenamiento.
- Cada ejecución produce un artefacto versionado, manifiesto de datos, métricas, configuración y registro de aprobaciones.
- Los modelos globales se publican únicamente después de superar evaluación y revisión de privacidad/seguridad.

### D. Entrenamiento especializado por organización
- Un pipeline aislado procesa solo datos de la organización autorizada.
- Los artefactos, métricas, cachés y resultados quedan etiquetados por tenant y protegidos por autorización.
- La especialización puede ser un modelo local, calibración de sesgo, selección de baseline o ajuste de parámetros; no se asume que siempre convenga entrenar una red neuronal.
- Si hay poca historia, el sistema usa el modelo general o un baseline y muestra advertencias; no fuerza entrenamiento local.
- Una organización nunca puede consultar pesos, datos, métricas detalladas ni artefactos de otra.

### E. Composición de inferencia
1. Security Engine autentica al usuario y deriva organización/sucursal permitida.
2. El servicio de predicción obtiene la versión global aprobada.
3. Obtiene la versión local solo para la organización autenticada.
4. Un selector de modelos determina si existe evidencia suficiente para usar la especialización local.
5. La predicción registra modelo global/local, versión, ventana de datos, cobertura y métricas de validación.
6. PRI AI puede explicar el resultado a través de una herramienta tipada de solo lectura; el LLM no selecciona libremente modelos ni accede a artefactos o datos ajenos.

### F. Evaluación, registro y despliegue
- Backtesting temporal rolling-origin y prueba holdout cronológica.
- Métricas al menos MAE y WAPE cuando el denominador sea válido; métricas adicionales por volumen/categoría cuando estén justificadas.
- Comparación por organización, sucursal, categoría y segmento de demanda, respetando umbrales de privacidad.
- Champion/challenger: el nuevo modelo no reemplaza al actual hasta demostrar mejora o beneficio operativo definido y no degradar segmentos críticos.
- Registro de versiones, fecha, datos de entrenamiento, código, parámetros, métricas, aprobador y rollback.
- Detección de drift y degradación; drift genera evaluación/alerta, no reentrenamiento y despliegue automático sin control.

## 4. ¿Machine Learning o Deep Learning?

La arquitectura no obliga a empezar con Deep Learning. Se elige el método por evidencia, cobertura y costo.

| Nivel | Familias candidatas | Cuándo evaluarlas |
|---|---|---|
| Baselines | naive, seasonal naive, promedio móvil | Siempre como referencia mínima |
| ML tabular | LightGBM, XGBoost, CatBoost, regresión regularizada | Cuando existan variables comerciales confiables y suficientes series |
| Deep Learning | N-BEATS/N-HiTS, TFT, modelos recurrentes u otras redes temporales | Cuando el volumen, cantidad de series y evaluación demuestren ventaja |
| Especialización local | calibración, selección de modelo, ajuste local o modelo propio | Según longitud y estabilidad de datos del tenant |

El primer prototipo actual usa baselines puros de Python. No es Machine Learning entrenado ni Deep Learning. La siguiente fase es comparar familias de modelos con datos sintéticos de prueba y, posteriormente, datos reales autorizados en un entorno aislado. No se selecciona arquitectura neuronal por moda.

## 5. Política de aprendizaje y privacidad

### Por defecto
- Cada organización permanece fuera del entrenamiento global.
- Sus datos solo alimentan sus propios análisis y modelos locales.
- Ningún prompt, respuesta o conversación se convierte automáticamente en dato de entrenamiento.
- Ningún dato comercial se envía a un proveedor LLM para entrenamiento.

### Participación global opcional
Antes de aceptar datos en el conjunto global deben existir:
1. consentimiento contractual explícito del titular autorizado;
2. propósito y tipos de datos descritos;
3. opción de exclusión y procedimiento de revocación;
4. retención, eliminación y tratamiento de modelos derivados documentados;
5. análisis de privacidad y seguridad;
6. controles contra reidentificación y memorización;
7. trazabilidad del dataset y de las versiones de modelos que lo utilizaron.

La revocación no garantiza que retirar inmediatamente una contribución de un modelo ya entrenado sea trivial. PRI debe definir contractualmente el tratamiento de modelos derivados, retención, eliminación y, cuando corresponda, reentrenamiento desde un conjunto limpio. No se prometerá borrado instantáneo de influencia matemática sin un mecanismo validado.

### Opciones futuras de privacidad avanzada
Aprendizaje federado, agregación segura o privacidad diferencial podrían investigarse si existe un caso de negocio y evaluación técnica. No se asumirán como implementados ni como sustitutos automáticos de consentimiento, gobernanza o pruebas de privacidad.

## 6. Aislamiento multi-tenant

- Las consultas y entrenamiento local se filtran por organización desde backend, con RLS y permisos efectivos.
- Los trabajos de entrenamiento reciben un contexto tenant firmado/validado por el servidor; no aceptan tenant_id libre desde el usuario.
- Buckets, rutas, nombres de artefactos, cachés y claves de registro incorporan un identificador interno no enumerable y validación de autorización.
- Los procesos globales usan únicamente el repositorio de datasets aprobados para contribución global.
- Los servicios de inferencia no exponen archivos, pesos ni métricas internas de otras organizaciones.
- Las tareas de fondo utilizan credenciales de mínimo privilegio y separación de funciones; no usar service_role como atajo para operaciones ordinarias.
- Pruebas negativas verifican que un tenant no puede leer, entrenar, inferir ni enumerar artefactos de otro.

## 7. Ciclo de aprendizaje controlado

1. **Capturar:** ingesta de datos nuevos autorizados y metadatos de calidad.
2. **Detectar:** comprobar cambios de distribución, cobertura y errores.
3. **Preparar:** construir dataset versionado con ventana temporal y procedencia.
4. **Entrenar:** ejecutar pipeline global o local según consentimiento y alcance.
5. **Evaluar:** comparar con champion, baselines y segmentos.
6. **Aprobar:** revisión de calidad, privacidad, seguridad y costo.
7. **Publicar:** registrar versión y desplegar con posibilidad de rollback.
8. **Monitorear:** observar errores, drift, latencia, costos y cobertura.
9. **Revisar:** reentrenar solo cuando haya datos suficientes y evidencia de necesidad.

## 8. Fases de implementación propuestas

### H1 — Contratos y simulación
- Definir interfaces de dataset, features, model artifact, prediction, metrics y lineage.
- Crear fixtures sintéticos reproducibles con series estacionales, tendencia, intermitencia, ceros confirmados y cambios de nivel.
- Comparar baselines y primeras familias ML sin conexión a producción.
- Definir manifest de consentimiento y clasificación de datos.

### H2 — Evaluación de modelos
- Backtesting por múltiples series y segmentos.
- Comparar baselines con ML tabular y, solo si es viable, Deep Learning.
- Medir calidad, estabilidad, tiempo de entrenamiento/inferencia y recursos.
- Definir umbrales mínimos y criterio champion/challenger.

### H3 — Modelo local aislado
- Diseñar persistencia de datasets y artefactos por tenant.
- Implementar permisos, RLS, rutas privadas y ejecución de jobs.
- Probar aislamiento cross-tenant con base de pruebas aislada.
- No crear tablas ni buckets en Supabase Principal.

### H4 — Modelo global opt-in
- Definir flujo de consentimiento, revocación, elegibilidad y auditoría.
- Construir pipeline de datasets aprobados separado del almacenamiento tenant.
- Revisar privacidad, reidentificación y filtraciones de modelos.
- Entrenar y desplegar un modelo global solo después de aprobación.

### H5 — Inferencia híbrida y PRI AI
- Resolver el modelo general aprobado y la especialización local.
- Registrar versiones y métricas que respaldan cada predicción.
- Exponer resultados mediante herramientas tipadas de solo lectura.
- Añadir paneles de calidad, aprendizaje, rendimiento y uso.

### H6 — Piloto y operación
- Piloto autorizado con clientes voluntarios.
- Medir mejora frente a baselines y modelos anteriores.
- Revisar drift, costos, latencia y valor operativo.
- Documentar operación, rollback, incidentes y límites.

## 9. Criterios de aceptación

La arquitectura híbrida no se considerará lista hasta demostrar:
- tenant sin consentimiento global no contribuye al entrenamiento compartido;
- datos y artefactos locales no cruzan organizaciones;
- cada modelo puede rastrearse hasta su dataset, código, configuración y evaluación;
- la versión nueva supera los criterios de aceptación definidos frente a champion/baselines;
- el modelo fallback funciona cuando no hay datos locales suficientes;
- predicciones incluyen cobertura, horizonte, versión y advertencias;
- revocación y retención siguen la política aprobada y tienen pruebas;
- jobs, cachés y endpoints resisten pruebas negativas de aislamiento;
- costos de entrenamiento e inferencia se miden por separado de los tokens de PRI AI;
- PRI AI explica resultados reales sin fabricar métricas ni acceder a datos fuera de permiso.

## 10. Relación con PRI AI Usage & Billing

Los modelos predictivos se ejecutan en infraestructura analítica propia o controlada por PRI. Sus costos de cómputo/almacenamiento se contabilizan como costos de PRI Intelligence, no como tokens generativos.

Cuando PRI AI invoque Gemini para explicar un resultado, esa llamada sí se mide en el sistema Usage & Billing. El modelo predictivo no debe llamar a Gemini para hacer cálculos numéricos.

## 11. Estado actual y límites

A la fecha de este diseño:
- existe un prototipo baseline determinista de una serie por producto/sucursal;
- no existe pipeline de entrenamiento ML o Deep Learning;
- no existe registro de modelos ni datasets versionados;
- no existe modelo global, consentimiento de contribución ni aprendizaje federado;
- no hay integración con datos vivos ni validación comercial de precisión;
- no hay tablas, buckets o jobs de entrenamiento nuevos.

Este documento es una arquitectura objetivo, no una afirmación de funcionalidades implementadas.

## 12. Próximo paso técnico

Completar la matriz de experimentación offline con datos sintéticos reproducibles: series con estacionalidad semanal, tendencia, demanda intermitente, días de cero confirmados y cambios abruptos. Comparar baselines con modelos ML candidatos bajo backtesting temporal. Mantener los experimentos aislados y sin datos de clientes hasta disponer de un entorno y autorización adecuados.
