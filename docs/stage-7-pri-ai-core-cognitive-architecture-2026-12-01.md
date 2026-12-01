# PRI AI Core — Núcleo Cognitivo de Panama Retail Intelligence

**Fecha:** 1 de diciembre de 2026  
**Estado:** arquitectura oficial adoptada y primera formalización del punto de entrada. No representa todavía integración de todos los motores especializados.

## 1. Decisión de arquitectura

PRI AI Core es el **Núcleo Cognitivo de PRI**. Coordina el ciclo de una solicitud conversacional: valida la identidad, construye el contexto autorizado, selecciona un proveedor de lenguaje registrado, publica herramientas permitidas, coordina sus llamadas y devuelve una respuesta.

El proveedor LLM (Gemini inicialmente) es un adaptador sustituible. No es propietario de las reglas comerciales, los datos, la autorización, la lógica analítica ni el conocimiento de PRI.

**PRI Intelligence no es el cerebro de PRI AI Core.** Es el motor analítico especializado de la plataforma. PRI Decision Support es la capa que convertirá resultados analíticos y reglas comerciales verificadas en opciones y recomendaciones explicables.

## 2. Mapa de componentes

| Componente | Responsabilidad | Estado actual |
|---|---|---|
| **PRI AI Core** | Orquestar solicitudes y coordinar motores | Implementado parcialmente: flujo conversacional y punto de entrada canónico |
| **Language Provider Adapter** | Traducir contratos internos al SDK del proveedor | Contrato y registro implementados; Gemini es el único adaptador registrado |
| **Security Engine** | Identidad, roles, permisos y alcance tenant | Implementado para el flujo actual; revalida al ejecutar herramientas |
| **Context Engine** | Preparar contexto de identidad, organizaciones, sucursales y permisos | Implementado |
| **Tools Engine** | Ejecutar herramientas explícitas y allowlisted | Implementado; herramientas actuales de metadatos y consultas de solo lectura |
| **PRI Intelligence** | Calidad de datos, análisis, pronósticos, detección de anomalías y modelos | Prototipo baseline de pronóstico independiente; aún no conectado al Core |
| **PRI Decision Support** | Evaluar opciones y formular recomendaciones con evidencia y reglas | Diseñado como capacidad futura; no implementado |
| **PRI Knowledge** | Mantener conocimiento de producto, métricas, definiciones y procedimientos | Concepto futuro; no existe aún una base de conocimiento centralizada |
| **Usage & Billing** | Medir consumo generativo, aplicar cuotas y conciliar costos | Arquitectura documentada; sin cuotas ni cobros implementados |

## 3. Flujo cognitivo objetivo

1. **Receive:** recibir la solicitud desde Workspace.
2. **Authenticate:** obtener la identidad desde Supabase Auth; nunca confiar en session_state, prompt o IDs del LLM como autorización.
3. **Authorize:** derivar roles, organizaciones, sucursales y permisos efectivos mediante Security Engine y RLS.
4. **Understand:** preparar el contexto conversacional y determinar qué información falta.
5. **Plan:** decidir si la solicitud requiere respuesta conversacional, herramienta de consulta o motor especializado.
6. **Execute:** invocar únicamente capacidades registradas. Cada herramienta vuelve a autenticar y validar permisos.
7. **Validate:** revisar que los resultados tengan alcance, período, procedencia y formato válidos.
8. **Explain:** usar el proveedor de lenguaje para redactar una respuesta fiel a los resultados.
9. **Observe:** registrar latencia, proveedor/modelo, errores y, cuando se implemente Usage & Billing, uso y costo reportados.

El proveedor de lenguaje puede proponer una llamada a herramienta, pero no ejecuta SQL, no concede permisos y no llama directamente a motores con acceso libre a datos.

## 4. Contrato de responsabilidad

### PRI AI Core es responsable de
- Coordinar el ciclo de la solicitud.
- Construir y transportar contexto verificado.
- Mantener límites de rondas y llamadas.
- Invocar proveedores registrados mediante contratos neutrales.
- Ejecutar herramientas de una lista cerrada.
- Manejar errores, fallback configurado y telemetría.
- Exigir que los resultados sean explicables y trazables.

### PRI AI Core no debe
- Contener la lógica matemática de los pronósticos.
- Permitir que Gemini calcule métricas comerciales a partir de texto inventado.
- Aceptar SQL, Python o nombres de tablas arbitrarios del modelo.
- Convertir IDs del prompt en permisos.
- Leer datos de otra organización o sucursal.
- Ejecutar acciones de escritura sin un flujo futuro explícito, autorizado y auditado.
- Entrenar modelos automáticamente a partir de conversaciones o transacciones.

## 5. Integración de los motores especializados

### PRI Intelligence
El Core podrá solicitar capacidades analíticas mediante contratos tipados, por ejemplo:
- forecast_product_demand
- analyze_sales_trend
- detect_sales_anomaly
- assess_data_quality

Estos nombres son ejemplos de capacidades futuras, no herramientas disponibles hoy. Cada contrato deberá especificar alcance, período, unidad, versión de modelo, cobertura, métricas y advertencias. El motor recibirá un contexto tenant validado por backend; no confiará en organization_id o branch_id elegidos por el LLM.

El primer prototipo de pronóstico permanece como módulo Python independiente. Antes de conectarlo se requieren datos reales autorizados en un entorno aislado, evaluación temporal y pruebas negativas de aislamiento.

### PRI Decision Support
Recibirá resultados validados de PRI Intelligence, reglas operativas y restricciones del negocio. Devolverá opciones con:
- evidencia y datos de respaldo;
- impacto esperado y supuestos;
- nivel de confianza o incertidumbre cuando exista método válido;
- riesgos y condiciones;
- explicación de por qué se recomienda una opción.

No realizará compras, cambios de inventario o precios automáticamente en la primera versión.

### PRI Knowledge
Será la fuente gobernada de definiciones de KPIs, diccionario de datos, reglas comerciales, documentación de capacidades y procedimientos. Las fuentes deberán versionarse y respetar permisos; no debe confundirse el conocimiento de PRI con datos privados de clientes.

## 6. Aprendizaje híbrido

Se mantiene la decisión adoptada para PRI Intelligence:
- modelo global solo con datos cuya contribución haya sido autorizada expresamente;
- especialización local con datos de la propia organización;
- organizaciones que no consientan contribución global siguen funcionando con baseline general y especialización local cuando haya datos suficientes;
- pipeline controlado: ingesta, validación, preparación, entrenamiento, evaluación, aprobación, publicación y monitoreo;
- Gemini no se entrena con datos comerciales de clientes ni se convierte en el motor de pronóstico.

La revocación de contribuciones ya incorporadas a un modelo requiere una política y un procedimiento técnico específicos; no se promete olvido instantáneo sin un mecanismo validado.

## 7. Seguridad y aislamiento

- La identidad procede de Supabase Auth y el alcance se deriva en backend.
- RLS permanece como defensa de base de datos; el Core no la sustituye.
- Cada ejecución de herramienta reautentica y revalida permisos.
- Los motores especializados no aceptan un tenant arbitrario enviado por el modelo.
- Cachés, datasets, métricas y artefactos se aíslan por organización y sucursal.
- El proveedor LLM recibe solo el contexto mínimo necesario y resultados permitidos.
- Secretos del proveedor solo viven en configuración segura del servidor.
- Las pruebas de integración se ejecutan offline o en entornos aislados, nunca contra Supabase Principal.

## 8. Primera formalización implementada en esta entrega

- Se declara run_cognitive_turn como punto de entrada canónico del PRI AI Core.
- orchestrate_turn se conserva como alias retrocompatible para no romper consumidores existentes.
- El Workspace de PRI AI pasa a invocar el punto de entrada canónico.
- El Core sigue utilizando el registro de proveedores y los contratos neutrales existentes.
- No cambia el comportamiento funcional del chat, las herramientas, los permisos, el proveedor activo ni la configuración de Gemini.

## 9. Estado real y límites

A la fecha de este documento:
- Gemini es el único proveedor LLM registrado.
- El Core aún usa configuración y manejo de errores específicos de Gemini en partes del flujo.
- PRI Intelligence todavía no está conectado al Core.
- PRI Decision Support y PRI Knowledge no están implementados.
- No existe todavía un router de motores especializado, registro de capacidades analíticas, ejecución en background ni modelo de conocimiento centralizado.
- No hay entrenamiento ML/DL de producción, consentimiento global implementado, ni registry de modelos.
- Usage & Billing sigue siendo diseño; no hay cuotas, cobros ni ledger activo.

Esta separación es intencional: se formaliza primero el límite de arquitectura y después se implementan integraciones pequeñas, verificables y tenant-safe.

## 10. Próximos hitos

1. **Core contracts:** definir interfaces de motor especializado, resultado analítico, procedencia y errores normalizados.
2. **Capability registry:** crear un registro code-owned de capacidades con esquemas de entrada/salida y permisos; no permitir imports dinámicos desde el LLM.
3. **Intelligence adapter:** conectar primero un caso de lectura de pronóstico con datos autorizados y entorno aislado.
4. **Evidence validation:** validar fechas, unidades, alcance, versión, cobertura y métricas antes de que el LLM redacte.
5. **Decision Support:** introducir recomendaciones basadas en evidencia y reglas explícitas, sin acciones de escritura.
6. **Knowledge governance:** incorporar diccionario de métricas y documentación versionada.
7. **Provider neutrality:** completar configuración, credenciales, errores, telemetría y fallback neutrales para que cambiar Gemini no requiera reescribir la lógica de PRI.
8. **Usage & Billing:** integrar medición de todas las llamadas y rondas cuando el contrato de uso esté implementado.

## 11. Criterios para considerar el Core integrado

- El Core puede responder sin proveedor LLM cuando una capacidad determinista autorizada pueda resolver la solicitud.
- Un proveedor LLM no puede acceder directamente a bases de datos ni motores internos.
- Cada capacidad se valida en backend con identidad y permisos actuales.
- No hay lecturas cross-tenant ni filtración de artefactos.
- Las respuestas numéricas corresponden exactamente a resultados de motores y muestran período/unidad/procedencia.
- Las recomendaciones separan hechos, inferencias, supuestos y acciones propuestas.
- Los errores de un motor no se presentan como resultados exitosos.
- Los tests offline cubren límites, autorización, datos inválidos, fallbacks y aislamiento.
- El cambio de proveedor se prueba sin alterar reglas comerciales o analíticas.

---
**Principio rector:** el proveedor aporta lenguaje; PRI aporta contexto empresarial, seguridad, conocimiento, analítica y lógica de decisión.
