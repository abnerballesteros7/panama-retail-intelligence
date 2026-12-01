# PRI AI Core — Núcleo Cognitivo de Panama Retail Intelligence

**Fecha:** 1 de diciembre de 2026  
**Estado:** arquitectura oficial adoptada; punto de entrada canónico, registro de capacidades, contratos tipados y primer adaptador experimental de PRI Intelligence implementados. No hay conexión a datos reales ni invocación desde el chat.

## 1. Decisión de arquitectura

PRI AI Core es el **Núcleo Cognitivo de PRI**. Coordina el ciclo de una solicitud: autentica, construye contexto autorizado, selecciona un proveedor de lenguaje registrado, coordina herramientas y capacidades, valida resultados y prepara una respuesta.

El proveedor LLM (Gemini inicialmente) es un adaptador sustituible. No es propietario de las reglas comerciales, los datos, la autorización, la lógica analítica ni el conocimiento de PRI.

**PRI Intelligence no es el cerebro de PRI AI Core.** Es el motor analítico especializado. PRI Decision Support convierte resultados analíticos y reglas comerciales verificadas en opciones y recomendaciones explicables.

## 2. Mapa de componentes y estado

| Componente | Responsabilidad | Estado real |
|---|---|---|
| **PRI AI Core** | Orquestar solicitudes y coordinar motores | Flujo conversacional y punto de entrada canónico implementados |
| **Provider Adapter** | Traducir contratos al SDK del proveedor | Contratos/registro implementados; Gemini único adaptador registrado |
| **Security Engine** | Identidad, roles, permisos y alcance tenant | Implementado en flujo actual; herramientas revalidan permisos |
| **Context Engine** | Contexto de identidad, organizaciones, sucursales y permisos | Implementado |
| **Tools Engine** | Herramientas allowlisted y de solo lectura | Implementado |
| **Capability Registry** | Catálogo interno code-owned, contratos, tipos y autorización | Implementado como infraestructura; registro por defecto aún vacío |
| **PRI Intelligence** | Calidad, análisis, pronósticos y anomalías | Prototipo baseline de pronóstico independiente; no conectado |
| **PRI Decision Support** | Opciones y recomendaciones explicables | Diseñado; no implementado |
| **PRI Knowledge** | Definiciones KPI, diccionario, reglas y procedimientos | Concepto; no hay base centralizada implementada |
| **Usage & Billing** | Consumo, cuotas y costos | Arquitectura documentada; sin cuotas/cobros activos |

## 3. Flujo cognitivo objetivo

1. **Receive:** Workspace recibe la solicitud.
2. **Authenticate:** identidad desde Supabase Auth; nunca confiar en session_state, prompt o IDs del LLM como autorización.
3. **Authorize:** Security Engine deriva rol, organización, sucursal y permisos; RLS protege la base.
4. **Understand:** prepara contexto y determina qué información falta.
5. **Plan:** decide entre respuesta conversacional, herramienta actual o capacidad especializada registrada.
6. **Execute:** invoca solo código y capacidades registradas por la aplicación.
7. **Validate:** verifica alcance, período, unidad, procedencia, cobertura y formato.
8. **Explain:** el proveedor LLM redacta fielmente los resultados.
9. **Observe:** registra latencia, proveedor/modelo y errores; Usage & Billing se integrará cuando exista.

El LLM puede proponer el nombre y argumentos de una capacidad disponible, pero no registrar handlers, importar módulos, ejecutar SQL/Python, conceder permisos ni elegir el tenant efectivo.

## 4. Capability Registry — implementación actual

El módulo `src/pri_ai_core/capabilities.py` introduce:
- `CapabilitySpec`: contrato inmutable con nombre, descripción, alcance, permiso, argumentos requeridos, tipos permitidos y handler interno.
- `CapabilityRegistry`: registro en memoria, propiedad del código de la aplicación; rechaza nombres duplicados y capacidades desconocidas.
- `describe()`: expone solo metadatos seguros, nunca handlers ni detalles de Python.
- `execute()`: reautentica al usuario en cada ejecución, valida argumentos estrictamente, rechaza claves adicionales y vuelve a comprobar permisos para el branch/organization exacto; las capacidades globales requieren Super Admin.
- `execute_capability()`: punto de entrada para el registro por defecto.

**Importante:** el registro global está vacío por ahora. No se registró ningún handler de PRI Intelligence y el LLM todavía no puede invocar estas capacidades desde el chat. Esta entrega construye la infraestructura y sus límites de seguridad; no simula capacidades inexistentes.

Los handlers solo pueden ser suministrados por código confiable. No existe registro dinámico desde prompts, nombres de módulos, archivos externos ni respuestas del modelo.

## 4.1 Analytical Result Contracts — implementación actual

El módulo `src/pri_ai_core/contracts.py` define un sobre común, independiente del proveedor, para que cualquier motor entregue evidencia verificable al Core:

- `AnalyticalScope`: tipo de alcance y referencias de organización, sucursal y producto.
- `AnalyticalPeriod`: fechas ISO y número de observaciones.
- `AnalyticalModel`: nombre, versión, método de evaluación y métricas.
- `DataProvenance`: fuente, clasificación de datos y referencia de autorización cuando corresponde.
- `AnalyticalResult`: estado, capacidad, alcance, período, unidad, modelo, procedencia, payload y advertencias.
- `to_dict()`: exporta una copia JSON-compatible; el payload interno queda protegido contra mutaciones posteriores.

Se rechazan fechas inválidas, períodos invertidos, alcances inconsistentes, unidades ausentes, métricas no finitas, payloads no serializables y clasificaciones de datos no reconocidas. Los estados distinguen éxito, resultado experimental y datos insuficientes; el contrato no permite etiquetar un resultado como comercialmente preciso sin evidencia.

Este contrato valida estructura y trazabilidad; **no sustituye autorización, RLS ni validación del tenant**. La capacidad debe autenticar y autorizar antes de obtener datos y el motor debe demostrar que el alcance del resultado coincide con el alcance autorizado.

### Adaptador experimental de pronóstico

El módulo `src/pri_intelligence/adapter.py` añade `build_forecast_analytical_result()`, que transforma la salida del baseline de demanda a `AnalyticalResult`, preservando sucursal/producto, organización proporcionada por el caller confiable, horizonte, unidad, modelo, métricas del holdout, procedencia y advertencias. Está exportado desde `src.pri_intelligence`.

El adaptador es una transformación pura: no consulta Supabase, no autentica, no autoriza, no registra una capacidad y no se expone al LLM. Requiere que un caller backend ya haya autorizado la serie y derive `organization_id` de contexto confiable. La clasificación permanece `caller_supplied_not_verified`; no se presenta el prototipo como resultado de datos verificados de un cliente.

## 5. Integración de motores especializados

### PRI Intelligence

Futuras capacidades podrán incluir `forecast_product_demand`, `analyze_sales_trend`, `detect_sales_anomaly` y `assess_data_quality`. Son ejemplos de diseño, no herramientas disponibles hoy.

Cada contrato deberá especificar organización/sucursal, período, unidad, versión de modelo, cobertura, métricas, incertidumbre y advertencias. El motor recibirá contexto tenant validado por backend; nunca confiará en IDs elegidos por el LLM.

El prototipo baseline permanece como módulo Python independiente. Antes de conectarlo se requieren datos reales autorizados en entorno aislado, evaluación temporal y pruebas negativas de aislamiento.

### PRI Decision Support

Recibirá resultados validados, reglas operativas y restricciones. Devolverá opciones con evidencia, supuestos, impacto estimado, incertidumbre, riesgos y explicación. No realizará compras, cambios de inventario o precios automáticamente en la primera versión.

### PRI Knowledge

Será la fuente gobernada y versionada de definiciones KPI, diccionario de datos, reglas comerciales, capacidades y procedimientos. Respetará permisos y separación de datos privados entre clientes.

## 6. Aprendizaje híbrido

- Modelo global solo con datos cuya contribución haya sido autorizada expresamente.
- Especialización local con datos de la propia organización.
- Sin consentimiento global, cada organización sigue funcionando con baseline general y especialización local cuando haya datos suficientes.
- Pipeline controlado: ingesta, validación, preparación, entrenamiento, evaluación, aprobación, publicación y monitoreo.
- Gemini no se entrena con datos comerciales de clientes ni es el motor de pronóstico.

La revocación de contribuciones ya incorporadas a un modelo requiere una política y un procedimiento técnico específicos; no se promete olvido instantáneo sin mecanismo validado.

## 7. Seguridad y aislamiento

- Identidad desde Supabase Auth; alcance derivado en backend.
- RLS sigue siendo defensa de base de datos; el Core no la sustituye.
- Cada capacidad reautentica y revalida permisos al ejecutarse.
- No se acepta tenant arbitrario enviado por el modelo como autoridad.
- Cachés, datasets, métricas y artefactos aislados por organización/sucursal.
- El proveedor recibe solo el contexto mínimo necesario y resultados permitidos.
- Secretos solo en configuración segura del servidor.
- Pruebas offline o en entornos aislados; nunca contra Supabase Principal.

## 8. Implementación de esta entrega

- `run_cognitive_turn` es el punto de entrada canónico; `orchestrate_turn` sigue como alias retrocompatible.
- Workspace invoca el punto de entrada canónico.
- Se agregó `CapabilitySpec`, `CapabilityRegistry` y `execute_capability`.
- Se agregaron pruebas de contrato, duplicados, capacidades desconocidas, argumentos extra/faltantes, tipos estrictos, reautenticación, autorización por sucursal y guard global de Super Admin.
- Se agregaron contratos analíticos tipados y pruebas de períodos, alcance, procedencia, métricas finitas, payload JSON y protección contra mutaciones.
- Se agregó un adaptador experimental que envuelve el pronóstico baseline en el contrato del Core, con pruebas para horizontes de 7/14 días y series inválidas.
- El registro por defecto permanece vacío y no se conectó al flujo LLM.
- No se cambió el proveedor activo, el comportamiento del chat, los permisos existentes ni la base de datos.

## 9. Límites actuales

- Gemini es el único proveedor LLM registrado.
- Persisten partes del flujo con configuración y manejo de errores específicos de Gemini.
- No hay capacidades analíticas registradas ni integración de PRI Intelligence.
- Decision Support y PRI Knowledge no están implementados.
- No existe entrenamiento ML/DL de producción, consentimiento global implementado ni model registry.
- Usage & Billing sigue siendo diseño; no hay cuotas, cobros ni ledger activo.

## 10. Próximos hitos

1. Añadir un handler backend que derive identidad y alcance desde contexto autorizado, sin confiar en IDs del LLM.
2. Registrar la capacidad de pronóstico solo después de implementar y probar ese handler.
3. Conectar lectura de pronóstico en entorno aislado con datos autorizados.
4. Validar evidencia: fechas, unidades, alcance, versión, cobertura y métricas.
4. Implementar Decision Support con recomendaciones basadas en evidencia, sin escrituras.
5. Gobernar conocimiento de métricas y reglas.
6. Completar neutralidad de proveedor, credenciales, errores, telemetría y fallback.
7. Integrar Usage & Billing cuando existan los contratos y el control de consumo.

## 11. Criterios de integración completa

- El Core puede resolver consultas deterministas sin LLM cuando proceda.
- El proveedor no accede directamente a DB ni motores internos.
- Cada capacidad valida identidad y permisos actuales.
- No hay lecturas cross-tenant ni filtración de artefactos.
- Los números corresponden a resultados de motores y muestran período/unidad/procedencia.
- Las recomendaciones separan hechos, inferencias, supuestos y acciones propuestas.
- Los errores nunca se presentan como resultados exitosos.
- Pruebas cubren autorización, límites, entradas inválidas, fallbacks y aislamiento.
- Cambiar de proveedor no altera reglas comerciales ni analíticas.

---
**Principio rector:** el proveedor aporta lenguaje; PRI aporta contexto empresarial, seguridad, conocimiento, analítica y lógica de decisión.
