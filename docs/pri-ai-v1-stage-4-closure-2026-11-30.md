# PRI AI v1 — cierre de la Etapa 4

**Fecha de corte:** 30 de noviembre de 2026  
**Proyecto:** Panama Retail Intelligence (PRI)  
**Estado:** alcance v1 documentado; cierre sujeto a CI de esta documentación.

## 1. Decisión de producto

PRI AI v1 estará disponible para **todos los roles de PRI**: Super Admin, Owner, Manager, Analyst y Employee.

El acceso a datos no es global para los roles de organización. Cada sesión se construye a partir de la identidad autenticada y del Security Engine. Las consultas y herramientas deben respetar las organizaciones, sucursales y permisos efectivos del usuario. El Super Admin conserva la configuración global del modelo.

PRI AI v1 es un asistente compartido, con capacidades de consulta de solo lectura. No es un agente autónomo con autoridad para administrar la plataforma.

## 2. Alcance incluido en v1

- Interfaz conversacional integrada en el Workspace.
- Orquestador desacoplado del proveedor, con contrato y registro de proveedores.
- Adaptador de proveedor Gemini implementado y registrado.
- Selección de modelo global gestionada por el Super Admin y persistida en la configuración de PRI.
- Modelo alternativo/fallback y manejo de errores de proveedor, incluyendo límites de cuota 429 y protección temporal compartida.
- Contexto de sesión derivado del usuario autenticado: rol, organizaciones, sucursales y permisos.
- Herramientas explícitas de consulta en allowlist; sin SQL arbitrario, ejecución arbitraria de Python ni invocación libre de funciones.
- Herramientas de lectura para consultar organizaciones, sucursales, permisos, resumen de acceso, permisos por rol y resumen de ventas.
- Revalidación del principal y de la autorización al ejecutar herramientas.
- Consultas de ventas limitadas por sucursales autorizadas, permiso `sales.read`, rango máximo de 366 días y límite de 5.000 filas.
- Pruebas automatizadas de contratos, registro, configuración, seguridad, herramientas, adaptador Gemini, ciclo de herramientas, orquestación, matriz de roles y fallback.

## 3. Modelo de acceso por rol

| Rol | Acceso a PRI AI | Alcance |
|---|---|---|
| Super Admin | Sí | Contexto global autorizado; puede cambiar el modelo global |
| Owner | Sí | Organizaciones y sucursales visibles para su membresía y permisos |
| Manager | Sí | Sucursales asignadas y permisos efectivos |
| Analyst | Sí | Lectura conforme a sus permisos efectivos |
| Employee | Sí | Alcance operativo asignado y permisos efectivos |

La interfaz compartida muestra el alcance y los permisos resueltos para la sesión. Las herramientas no deben confiar en el texto del prompt ni en datos de identidad suministrados por el modelo para conceder acceso. RLS y el Security Engine son los controles de autorización; la interfaz no sustituye esos controles.

La administración de cuentas de usuario continúa reservada al Super Admin. El acceso a PRI AI no concede a Owner ni a otros roles facultades para invitar o administrar usuarios.

## 4. Herramientas y límites de seguridad

Inventario revisado en `src/pri_ai_core/tools.py`:

- `list_accessible_organizations`
- `list_accessible_branches`
- `get_my_permissions`
- `get_access_summary`
- `get_branch_permissions`
- `get_role_permissions`
- `get_sales_summary`

Estado observado en el código revisado: siete herramientas registradas, dos herramientas de lectura directa de datos comerciales, cero herramientas de escritura y SQL arbitrario deshabilitado.

Las herramientas de ventas consultan `daily_sales`; por ello, una respuesta de cero registros significa que no se encontraron filas dentro del alcance y período consultados. No prueba por sí sola la exactitud de agregaciones con datos positivos.

## 5. Validación completada al corte

### Automatizada

- Las pruebas offline de la rama principal incluyeron 138 tests en la ejecución verificada del 30 de noviembre de 2026.
- La suite cubre el contrato y registro de proveedores, configuración, seguridad, autorización de herramientas, adaptador Gemini, ciclo de herramientas, integración de orquestación, matriz de roles y fallback.
- La PR #26 añadió cobertura para fallback ante fallo transitorio 503, preservación de 429 del modelo alternativo y no activar fallback ante error no transitorio 401. Fue fusionada en `main`; su CI y el workflow posterior de `main` finalizaron correctamente.

### Validación manual observada en la interfaz

- La conversación con el proveedor Gemini respondió desde la aplicación desplegada.
- Una consulta de organizaciones y sucursales devolvió cuatro organizaciones y dos sucursales, con IDs y relación de organización.
- Consultas de ventas para las sucursales 11 y 10, en los períodos probados, devolvieron cero registros.
- Una comprobación directa de solo lectura en Supabase encontró cero filas en `daily_sales`, `sales` y `sale_items`. Esto explica los resultados sin registros.
- En una respuesta se mostró el indicador “Generada con modelo alternativo”.

### Lo que estas pruebas no demuestran

- No se ha demostrado todavía la precisión de los cálculos de ventas con filas reales positivas.
- No se ha completado una prueba manual end-to-end con sesiones reales separadas para Owner, Manager, Analyst y Employee.
- La consulta de organizaciones/sucursales fue observada desde una sesión Super Admin; no debe presentarse como evidencia de aislamiento probado para todos los roles.
- El indicador de modelo alternativo apareció, pero no se determinó todavía la causa exacta de su activación en esa solicitud.
- Una respuesta del chat, por sí sola, no expone una traza verificable de cada llamada de herramienta.

## 6. Limitaciones aceptadas de v1

- Gemini es el único adaptador real implementado. El diseño admite otros proveedores, pero no hay adaptadores OpenAI o Anthropic implementados en este corte.
- Las herramientas son de solo lectura. No se crean, actualizan ni eliminan datos mediante PRI AI.
- La consulta comercial disponible se basa en `daily_sales`; las tablas transaccionales `sales` y `sale_items` no son la fuente de `get_sales_summary`.
- La base comercial de Supabase estaba vacía al momento de la prueba, por lo que no se pudo validar el análisis con ventas positivas.
- La experiencia depende de la disponibilidad, cuota y configuración del proveedor Gemini.
- PRI AI puede generar respuestas incorrectas; los resultados importantes deben verificarse en las pantallas y fuentes operativas de PRI.

## 7. Pendientes posteriores al cierre v1

Estos puntos quedan registrados como mejoras y validaciones posteriores, no como capacidades entregadas en v1:

1. Cargar datos comerciales válidos en un entorno de prueba controlado y verificar agregaciones de ventas con resultados positivos.
2. Ejecutar pruebas manuales end-to-end con cuentas dedicadas de los cinco roles y comprobar denegaciones cross-tenant en las herramientas.
3. Investigar y mejorar la observabilidad de la selección del modelo alternativo, incluyendo causa y modelo usado sin exponer secretos.
4. Añadir adaptadores de otros proveedores cuando exista una decisión de producto y configuración segura.
5. Diseñar cualquier futura herramienta de escritura como una capacidad separada, con autorización explícita, confirmación humana, auditoría y pruebas específicas; no forma parte de v1.
6. Ampliar la trazabilidad operativa y la supervisión de errores de proveedor y de herramientas.

## 8. Criterio de cierre de la Etapa 4

La Etapa 4 se considera cerrada como **PRI AI v1: asistente conversacional multirol con consultas autorizadas de solo lectura y Gemini como proveedor inicial**, una vez que esta documentación esté fusionada en `main` y los checks requeridos de GitHub Actions pasen.

Este cierre no equivale a certificar PRI AI para producción sin reservas, ni a afirmar que las validaciones manuales de todos los roles y de ventas con datos positivos ya se completaron. Los límites y pendientes anteriores forman parte explícita de la definición de v1.

## 9. Referencias de implementación

- `src/pri_ai.py`
- `src/pri_ai_core/providers/base.py`
- `src/pri_ai_core/providers/gemini.py`
- `src/pri_ai_core/providers/registry.py`
- `src/pri_ai_core/orchestrator.py`
- `src/pri_ai_core/security.py`
- `src/pri_ai_core/settings.py`
- `src/pri_ai_core/tools.py`
- `src/workspace.py`
- `tests/test_pri_ai_provider_contract.py`
- `tests/test_pri_ai_provider_registry.py`
- `tests/test_pri_ai_settings.py`
- `tests/test_pri_ai_security_engine.py`
- `tests/test_pri_ai_tools_security.py`
- `tests/test_pri_ai_gemini_provider.py`
- `tests/test_pri_ai_gemini_tool_cycle.py`
- `tests/test_pri_ai_orchestration_integration.py`
- `tests/test_pri_ai_role_matrix.py`
