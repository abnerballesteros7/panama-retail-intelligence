# PRI Intelligence — evolución del núcleo cognitivo

**Fecha:** 4 de diciembre de 2026  
**Estado:** plan técnico basado en auditoría estática del código de `main`; no certifica precisión comercial ni disponibilidad de datos vivos.

## 1. Objetivo de producto

Evolucionar PRI desde un asistente conversacional con consultas acotadas hacia un asistente empresarial capaz de comprender solicitudes, planificar consultas, usar herramientas seguras, analizar resultados, explicar evidencia y reconocer incertidumbre.

PRI no debe ser una copia genérica de ChatGPT ni depender de un único proveedor. El modelo de lenguaje aporta comprensión y razonamiento general; PRI conserva el control de identidad, permisos, datos, reglas comerciales, cálculos y procedencia.

## 2. Hallazgos verificados en el código

La revisión estática del código actual identifica:

- `src/pri_ai_core/orchestrator.py`: flujo conversacional con historial limitado a ocho mensajes, hasta tres rondas del modelo y un máximo de cinco llamadas a herramientas por turno.
- `src/pri_ai_core/tools.py`: registro cerrado de herramientas, ejecución tras reautenticar al usuario y consultas de negocio de solo lectura.
- `src/pri_ai_core/capabilities.py`: registro de capacidades confiables, validación estricta de argumentos y autorización por alcance. Actualmente registra la lectura de artefactos de evaluación de pronósticos; no hay un conjunto amplio de capacidades analíticas conectado al chat.
- `src/pri_intelligence/forecasting.py`: motor determinista experimental con selección temporal, backtesting y holdout; no depende del LLM.
- `src/pri_intelligence/sales_evidence.py`: lectura autenticada y acotada de `daily_sales`; informa cobertura y bloquea el pronóstico cuando faltan evidencia de disponibilidad histórica o acreditación de completitud de la fuente.
- `src/pri_intelligence/pipeline.py`: pipeline condicionado por cobertura, calendario y surtido; la entrada requiere que el caller proporcione una serie autorizada.
- La arquitectura de PRI AI Core contempla Decision Support y Knowledge, pero la documentación de arquitectura indica que todavía no están implementados como motores completos.

## 3. Brechas prioritarias

1. **Capacidades analíticas conectadas al chat:** PRI AI puede consultar ventas y leer artefactos de evaluación, pero el motor de pronóstico no está disponible como capacidad interactiva end-to-end.
2. **Cobertura de dominio:** faltan herramientas analíticas tipadas para productos, inventario, precios, tendencias, anomalías y calidad de datos.
3. **Planificación y síntesis:** el orquestador tiene límites seguros, pero aún no ofrece un plan explícito de varios pasos con verificación de resultados y explicación de evidencia.
4. **Conocimiento del negocio:** falta un catálogo central de definiciones KPI, unidades, reglas de fechas comerciales, semántica de inventario y políticas de comparación.
5. **Continuidad conversacional:** el historial actual está acotado por turno; falta una política explícita de memoria empresarial persistente, con consentimiento, retención y aislamiento por organización.
6. **Evaluación de calidad:** hacen falta pruebas de respuestas basadas en evidencia, abstención cuando faltan datos, robustez ante instrucciones maliciosas y consistencia entre modelos.
7. **Datos operativos reales:** la documentación Stage 7.1/7.28 registra que no se había confirmado una serie histórica comercial apta ni artefactos reales en el corte auditado. El estado debe volver a medirse antes de habilitar predicciones comerciales.

## 4. Arquitectura objetivo

### A. PRI AI Core — orquestación

- Comprensión de intención y extracción de parámetros.
- Plan de trabajo limitado a herramientas registradas.
- Ejecución con límites de tiempo, filas, llamadas y presupuesto.
- Verificación de resultados antes de redactar.
- Respuesta con fuentes internas, período, sucursal, unidad, advertencias y nivel de evidencia.
- Adaptadores de proveedores sustituibles.

### B. PRI Knowledge — conocimiento del producto

- Diccionario de métricas y fórmulas aprobadas.
- Catálogo de tablas y significado comercial de sus campos.
- Calendario comercial de Panamá y reglas de zona horaria.
- Definiciones de inventario, disponibilidad, surtido, ventas y precios.
- Versionado y aprobación por Super Admin; nunca permitir que el LLM cambie las definiciones.

### C. PRI Intelligence — motores especializados

- Calidad y cobertura de datos.
- Análisis descriptivo y comparativo.
- Tendencias y detección de anomalías.
- Pronóstico de demanda con backtesting y abstención.
- Análisis de precios e inventario cuando la cobertura lo permita.

Los cálculos deben ser deterministas o estadísticamente evaluables. El LLM explica los resultados, no inventa las cifras ni sustituye los modelos analíticos.

### D. PRI Decision Support — recomendaciones

- Convertir hallazgos en opciones accionables.
- Mostrar evidencia, impacto estimado, supuestos, riesgos y confianza.
- Diferenciar hechos, inferencias y recomendaciones.
- En primera versión, solo asesorar; no modificar inventario, precios, pedidos ni ventas.

### E. Memoria empresarial

- Separar historial conversacional de conocimiento persistente.
- Almacenar únicamente preferencias de trabajo y contexto empresarial autorizado.
- Aislamiento tenant estricto, retención configurable y controles de lectura/escritura.
- No reutilizar datos de una organización para otra ni entrenar modelos compartidos con datos de clientes sin autorización explícita.

### F. PRI Neural Engine — aprendizaje especializado

PRI Neural Engine será la capa de aprendizaje automático de PRI Intelligence. No reemplazará al LLM conversacional ni intentará entrenar un modelo fundacional desde cero. Su responsabilidad será entrenar, evaluar, versionar y servir modelos especializados para problemas concretos del retail.

**Familias de modelos previstas:**

- Modelos base estadísticos y de machine learning para establecer referencias medibles antes de usar redes neuronales.
- Modelos de series temporales y pronóstico de demanda por producto y sucursal.
- Detección de anomalías en ventas, precios, inventario y comportamiento de productos.
- Segmentación y clasificación de productos, patrones de compra y comportamiento comercial cuando existan datos adecuados.
- Modelos de deep learning con PyTorch cuando una evaluación demuestre una ventaja real frente a métodos más simples.

**Herramientas y recursos oficiales:**

- [PyTorch](https://pytorch.org/) y [tutoriales oficiales](https://pytorch.org/tutorials/): entrenamiento de redes neuronales, tensores, datasets, evaluación y guardado de modelos.
- [Hugging Face](https://huggingface.co/) y [Transformers](https://huggingface.co/docs/transformers): reutilización y ajuste controlado de modelos preentrenados; no asumir que todo modelo descargado sirve para datos tabulares o pronóstico.
- [Google Colab](https://colab.research.google.com/) y [preguntas frecuentes](https://research.google.com/colaboratory/faq.html): notebooks para experimentación inicial con recursos gratuitos sujetos a límites y disponibilidad; no se considera infraestructura productiva garantizada.
- [scikit-learn](https://scikit-learn.org/stable/): modelos clásicos, preprocesamiento, validación y métricas de referencia.

**Flujo de trabajo propuesto:**

1. Preparar datasets de entrenamiento reproducibles a partir de datos autorizados y contratos de evidencia aprobados.
2. Crear baselines sencillos y métricas de referencia; evitar deep learning si no mejora los resultados.
3. Entrenar y experimentar fuera del runtime de Streamlit, inicialmente mediante notebooks locales o Colab.
4. Evaluar con separación temporal, backtesting, holdout y métricas adecuadas al caso; impedir fugas de información entre entrenamiento y evaluación.
5. Registrar cada experimento: versión de datos, features, código, parámetros, modelo, métricas y limitaciones.
6. Exportar artefactos versionados y validar su carga e inferencia en un entorno controlado antes de integrarlos.
7. Integrar inferencia mediante interfaces internas estables; el LLM podrá solicitar análisis autorizados, pero no entrenar ni alterar modelos por instrucciones de chat.

**Arquitectura de ejecución y costes:**

- Mantener las dependencias pesadas de entrenamiento (por ejemplo PyTorch) fuera de las dependencias obligatorias de la aplicación Streamlit mientras no sean necesarias para inferencia.
- Separar entrenamiento offline de inferencia online; no ejecutar entrenamientos dentro de una sesión web de un cliente.
- Empezar con herramientas gratuitas y datasets pequeños autorizados. Colab gratuito tiene límites variables y no debe prometerse disponibilidad continua de GPU.
- No contratar GPU, hosting adicional ni servicios de pago hasta que exista una necesidad demostrada y autorización presupuestaria.
- Versionar artefactos y metadatos; no guardar pesos de modelos grandes en Git si su tamaño o licencia lo hacen inadecuado.

**Privacidad y gobierno del aprendizaje:**

- No mezclar datos de supermercados distintos para entrenar un modelo compartido sin consentimiento explícito y una política aprobada.
- No enviar datos de clientes a notebooks o servicios externos sin revisar primero las condiciones de tratamiento y autorización aplicables.
- Preferir modelos por organización o entrenamiento agregado únicamente bajo un mecanismo explícito, documentado y aprobado.
- Los datos sintéticos sirven para probar código y pipelines, nunca para afirmar precisión comercial.
- Un modelo solo podrá recomendarse para producción después de superar criterios de evaluación, revisión de sesgos, reproducibilidad y monitoreo de deriva.

**Criterios de aceptación del Neural Engine:**

- Experimentos reproducibles desde un conjunto de datos y una configuración versionados.
- Comparación contra baselines simples mediante validación temporal.
- Métricas y limitaciones registradas; sin resultados no verificables ni claims de precisión inventados.
- Artefactos identificados por versión y cargados desde ubicaciones controladas.
- Inferencia sin privilegios de escritura sobre datos comerciales y respetando el alcance de tenant.
- Dependencias opcionales: la aplicación principal debe seguir funcionando si el entorno de entrenamiento no está instalado.

## 5. Plan de implementación y criterios de aceptación

### Fase 1 — Contratos de evidencia y pruebas del Core

- Definir un sobre uniforme para resultados de herramientas: estado, alcance autorizado, período, unidad, fuente, observaciones, advertencias y límites.
- Añadir pruebas de abstención: datos vacíos, fechas incompletas, sucursal no autorizada, resultados fuera de alcance, fuente ambigua y métricas no finitas.
- Añadir un conjunto de evaluación conversacional sin datos reales ni secretos.
- Criterio de salida: el Core no afirma haber consultado datos sin una ejecución real y no transforma ausencia de datos en cero.

### Fase 2 — Capacidades analíticas conectadas

- Registrar capacidades de lectura para resumen de productos, ventas por producto, tendencias y calidad/cobertura.
- Reutilizar consultas y lógica existentes; no duplicar SQL ni saltarse RLS.
- Derivar organización y sucursal desde el principal autenticado; nunca aceptar IDs como autorización.
- Criterio de salida: pruebas positivas y negativas por tenant, sucursal y permiso; resultados reproducibles y trazables.

### Fase 3 — Pronóstico conectado de forma segura

- Integrar la lectura autenticada de evidencia con el pipeline condicionado existente.
- No habilitar predicción cuando falten calendario, surtido, completitud de origen o evidencia de disponibilidad exigida.
- Presentar backtesting, MAE/WAPE, horizonte, versión y advertencias.
- Criterio de salida: evaluación temporal independiente y evidencia suficiente en un entorno autorizado; si no hay datos aptos, mostrar estado no disponible.

### Fase 4 — PRI Knowledge y Decision Support

- Incorporar definiciones KPI versionadas y reglas comerciales aprobadas.
- Construir recomendaciones explicables que distingan hechos de inferencias.
- Criterio de salida: cada recomendación cita métricas y evidencia que la originan y declara supuestos y límites.

### Fase 5 — Memoria, evaluación y optimización

- Definir memoria conversacional/empresarial por tenant, retención y consentimiento.
- Medir calidad, latencia, coste, tasa de abstención, errores de herramientas y fidelidad factual.
- Comparar proveedores/modelos mediante el mismo conjunto de evaluación.
- Criterio de salida: calidad medible, controles de privacidad aprobados y fallback sin pérdida de seguridad.

### Fase 6 — Neural Engine y ciclo de modelos

- Crear el paquete de entrenamiento offline, separado de la aplicación principal.
- Implementar primero un baseline reproducible para pronóstico o anomalías con datos de prueba.
- Incorporar PyTorch solo para casos donde los experimentos demuestren una ventaja medible.
- Definir registro de experimentos, versionado de artefactos, evaluación temporal y contrato de inferencia.
- Criterio de salida: entrenamiento reproducible, comparación documentada contra baseline, artefacto versionado y pruebas de inferencia; sin activar modelos con datos comerciales insuficientes.

## 6. Reglas no negociables

- No SQL arbitrario, Python arbitrario ni herramientas dinámicas desde prompts.
- No service_role para consultas ordinarias de usuarios.
- No escrituras autónomas en datos comerciales.
- No cruzar organizaciones, sucursales ni cachés entre tenants.
- No inventar cifras, cobertura, precisión ni fuentes.
- No convertir datos sintéticos en evidencia comercial.
- No habilitar procesamiento de datos de clientes con un proveedor hasta verificar las condiciones contractuales y de tratamiento aplicables.
- No ejecutar migraciones ni cambios destructivos en Supabase Principal sin autorización explícita.
- No declarar un modelo predictivo comercialmente validado sin backtesting y datos reales adecuados.
- No instalar dependencias de entrenamiento pesadas en el runtime de producción por conveniencia.
- No entrenar modelos compartidos con datos de clientes sin consentimiento explícito y gobierno aprobado.

## 7. Decisión de producto

La meta no es entrenar desde cero un modelo fundacional del tamaño de ChatGPT. La ruta sostenible es combinar un LLM avanzado sustituible con conocimiento propio de PRI, herramientas seguras, motores analíticos especializados, memoria controlada y evaluación continua. Esto permite ofrecer una experiencia conversacional potente sin ceder al proveedor el control de los datos ni de las reglas comerciales.

**Resultado esperado:** el usuario pregunta en lenguaje natural; PRI entiende la intención, determina qué datos autorizados necesita, ejecuta análisis reproducibles, comprueba cobertura, explica lo encontrado y recomienda solo cuando la evidencia lo permite.
