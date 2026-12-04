# PRI — cierre técnico de Stage 6 y Stage 7

**Fecha:** 2 de diciembre de 2026  
**Repositorio:** `abnerballesteros7/panama-retail-intelligence`  
**Commit de referencia al iniciar el cierre:** `47829ddc90038a82fbf6a600071567f0fa154270`  
**Decisión:** cerrar el alcance de implementación técnica de Stage 6 y Stage 7. Mantener abierta la preparación de piloto, aceptación E2E y salida comercial.

## 1. Resumen ejecutivo

PRI ha completado el trabajo técnico que razonablemente puede cerrarse desde el repositorio y CI sin comprar infraestructura, crear usuarios Auth de producción, modificar datos de clientes ni habilitar servicios pagados.

Este cierre significa que las funcionalidades y controles incluidos en el alcance están integrados en `main`, con pruebas automatizadas y documentación. **No significa que PRI esté certificado para producción, que haya sido aceptado por un supermercado ni que los pronósticos tengan precisión comercial demostrada.**

## 2. Stage 6 — preparación de base de datos y seguridad automatizada

**Estado: CERRADA EN SU ALCANCE TÉCNICO.**

Evidencia disponible:

- CI construye la imagen de producción y la imagen de pruebas PostgreSQL 17.
- CI inicializa una base de datos aislada, ejecuta diagnósticos del esquema y pgTAP.
- Las pruebas Python, Docker y PostgreSQL se ejecutan en GitHub Actions.
- Las pruebas RLS/RBAC incluyen separación entre organizaciones, permisos por rol y sucursal, y límites de operaciones.
- Las pruebas alojadas de operaciones seleccionadas se realizaron dentro de transacciones con `ROLLBACK`.
- La reconciliación de migraciones fue documentada; no se forzó la modificación de privilegios administrados por Supabase que no están disponibles al rol de aplicación.

La CI más reciente verificada durante este cierre corresponde al commit `47829ddc90038a82fbf6a600071567f0fa154270`, ejecución GitHub Actions `46983784321`, con conclusión `success`. El job completó todos sus pasos: suite Python, construcción de imagen de producción, imagen PostgreSQL 17, inicialización aislada, diagnóstico de esquema y pgTAP.

## 3. Stage 7 — PRI Intelligence y PRI AI

**Estado: CERRADA EN SU ALCANCE DE IMPLEMENTACIÓN TÉCNICA.**

Se consideran integrados los bloques documentados 7.1–7.31, incluidos:

- Contratos de calidad, procedencia y cobertura de datos.
- Evidencia de calendario operativo, surtido y disponibilidad.
- Análisis consolidado de ventas multi-sucursal.
- Pipeline de pronóstico condicionado por evidencia y cobertura.
- Evaluación temporal, huellas reproducibles y procedencia de resultados.
- Persistencia protegida de artefactos de evaluación, con cliente autenticado y permisos/RLS.
- Historial de evaluaciones en el Workspace.
- Controles de PRI AI Core, herramientas autorizadas y consultas de solo lectura.
- Medición de uso de PRI AI.
- Bloqueo fail-closed del envío de contexto comercial a Gemini cuando el nivel de tratamiento no está confirmado.
- Protección para que los pronósticos no verificados no se persistan por defecto.

### Límites explícitos

- El motor de pronósticos sigue siendo experimental. No se debe usar para compras, reposición ni decisiones comerciales hasta completar evaluación temporal con datos auténticos y representativos.
- No hay un conjunto de exportaciones POS/ERP auténticas de un supermercado piloto conciliado.
- La persistencia de evaluaciones no implica que ya existan evaluaciones productivas.
- PRI AI mantiene bloqueado el envío de contexto comercial mientras el administrador no confirme de forma independiente el nivel de tratamiento adecuado. Este documento no autoriza cambiar esa configuración ni activar facturación.

## 4. Evidencia reciente de integración

Las PR #154, #155, #156 y #157 están integradas en `main`:

- #154 añade pruebas Streamlit AppTest para la vista comercial de demostración con datos sintéticos.
- #155 añade pruebas AppTest de navegación para Owner, Manager, Analyst y Employee con principales simulados.
- #156 reconcilia documentación de onboarding, alcance de pruebas y aceptación E2E.
- #157 corrige el alcance de permisos de navegación por organización seleccionada y añade pruebas de regresión.

La ejecución posterior a la integración de #157, run `46983784321`, terminó en `success`. Al revisar el repositorio durante este cierre no había PR abiertas.

**Lo que estas pruebas no prueban:** no crean usuarios Auth, no envían invitaciones, no abren sesiones independientes de navegador, no prueban correo de producción y no demuestran qué SHA está sirviendo Streamlit Community Cloud.

## 5. Puertas externas para el piloto

Estas actividades quedan fuera del cierre de código y deben ejecutarse cuando existan autorización, datos y recursos:

1. Consolidar evidencia detallada de las acciones y permisos comprobados con las cuatro cuentas Auth independientes de laboratorio Owner, Manager, Analyst y Employee, ya creadas y utilizadas por el usuario.
2. Completar el recorrido de Workspace y los flujos operativos en navegador con cada rol, incluyendo importaciones CSV.
3. Confirmar desde Streamlit Community Cloud el commit realmente desplegado y probar esa versión.
4. Obtener autorización de un supermercado piloto y exportaciones POS/ERP auténticas, minimizadas y sin datos personales innecesarios.
5. Conciliar ventas, productos, inventario, precios, calendario y surtido contra totales de control del sistema fuente.
6. Verificar dominio remitente y SMTP para invitaciones reales.
7. Revisar las alertas de Supabase Security Advisor, incluyendo protección frente a contraseñas comprometidas, y confirmar las opciones disponibles en el plan actual.
8. Preparar monitoreo, copias de seguridad, restauración, respuesta a incidentes y soporte.
9. Elegir y financiar infraestructura de producción cuando haya presupuesto.

La guía operativa está en [paquete de preparación para piloto](pilot-readiness-2026-12-02.md), y los criterios de acceso/datos están en [guía de incorporación](data-onboarding-guide-2026-12-02.md).

## 6. Seguridad y autorización

Este cierre no autoriza:

- Crear, editar o eliminar usuarios Auth de producción.
- Cambiar perfiles, membresías o asignaciones de sucursal en producción.
- Aplicar migraciones adicionales o modificar datos del proyecto Supabase conectado.
- Activar Gemini Standard Paid Tier, contratar servicios, comprar dominios o desplegar infraestructura pagada.
- Introducir datos de clientes o usar pronósticos experimentales en decisiones operativas.

Cualquier cambio de producción, gasto o tratamiento de datos de un cliente requiere autorización explícita y el procedimiento correspondiente.

## 7. Criterio de salida

| Área | Estado al cierre |
|---|---|
| Stage 6 — automatización de base de datos/seguridad | Cerrada en alcance técnico |
| Stage 7 — PRI Intelligence/PRI AI | Cerrada en alcance de implementación técnica |
| CI de main en commit de referencia | Aprobada |
| PR abiertas | Ninguna al momento de la revisión |
| Cuatro cuentas Auth independientes creadas y utilizadas | Completado según confirmación del usuario |
| Evidencia detallada E2E por acción/rol | Pendiente de consolidación |
| E2E de navegador | Pendiente |
| SHA desplegado en Streamlit | Pendiente de confirmación |
| POS/ERP auténtico y piloto | Pendiente |
| Dominio/SMTP de producción | Pendiente |
| Seguridad operativa, backup y monitoreo | Pendiente |
| Infraestructura comercial pagada | Pendiente de presupuesto/decisión |

## 8. Conclusión

**Se cierra el trabajo técnico de Stage 6 y Stage 7 que puede validarse sin infraestructura adicional ni cambios de producción.** A partir de aquí no se deben abrir PR cosméticas ni continuar creando bloques de desarrollo sin un defecto reproducible o un requisito concreto.

El siguiente hito de PRI ya no es “más código por cerrar”: es una aceptación piloto controlada con sesiones reales, despliegue confirmado y datos POS/ERP auténticos. Hasta completar esas puertas, PRI debe describirse como técnicamente integrado y preparado para validación piloto, no como producto comercial listo para vender.


## 9. Actualización de estado — 3-DIC-2026

El usuario confirmó que las cuatro cuentas Auth independientes de laboratorio Owner, Manager, Analyst y Employee fueron creadas y utilizadas en **Supermercados El Istmeño Test (organización 7, sucursal 12)**. Por tanto, la creación y primer uso/login ya no son puertas pendientes. La evidencia detallada por acción y rol, el recorrido completo de navegador, las importaciones CSV, la confirmación del SHA desplegado y el piloto con exportaciones POS/ERP auténticas continúan abiertos. No se requiere recrear las cuentas. Esta actualización no cambia el alcance de cierre técnico de Stage 6/7 ni autoriza operaciones en Supabase producción.


## 10. Actualización de capacidades posteriores al cierre — 4-DIC-2026

El cierre técnico de Stage 6/7 se mantiene; los siguientes cambios son mejoras incrementales integradas después de la fecha de referencia y no reabren el alcance original:

- **PR #201 — Neural Engine foundation** (commit `fe791dcef7ec0f8d18c5740bbfacfec4b4834714`): harness experimental PyTorch CPU con datos sintéticos, reproducibilidad, métricas MAE/RMSE y baseline estacional. No es un pronosticador comercial ni consume ventas reales.
- **PR #203 — asistente flotante y voz** (commit `574c0a3a5ce8f78a4b32142241e56a4307d06e00`): acceso flotante conectado al PRI AI Core y voz del navegador con alternativa de texto. La voz requiere pruebas E2E reales de micrófono/TTS; no debe describirse como validada en todos los navegadores.
- **PR #204 — cobertura de ventas por producto** (commit `3418804f4f4a23a254b80ce1979d5a6dca4be095`): herramienta de diagnóstico de solo lectura, protegida por `sales.read` y alcance de sucursal.
- **PR #205 — paginación de resumen de ventas** (commit `3f2f5bb61d0d690dd41ac1a7c8ed1c1ce645f875`): páginas de 1,000 filas y límite seguro de 5,000; excederlo no devuelve resultados parciales.
- **PR #206 — detección de anomalías de ventas** (commit `19f17732f899a7ab2206983f8db8f2ceda58977f`): baseline estadístico con días observados, mediana/MAD y límites mínimos de evidencia.
- **PR #207 — endurecimiento de anomalías** (commit `3f55b7b4daa3883681c04796e6f02857ae372b16`): rechazo de valores no finitos y uso correcto de observaciones anteriores al período solicitado.
- **PR #208 — historial acotado** (commit `439462b08aaedf9aaa0c4523ca736e124b2d00bd`): limita la lectura histórica a las fechas completas necesarias para el baseline, manteniendo fallo seguro ante límites de volumen.

Todas estas PR están integradas en `main`. Las verificaciones Python, Docker, PostgreSQL 17 y pgTAP del PR #208 terminaron en `success`. Estos cambios no ejecutaron migraciones, no modificaron datos ni configuración de Supabase y no desplegaron producción.

**Límites que permanecen:** la detección de anomalías no identifica causas y no ajusta automáticamente por promociones, feriados, precios o quiebres de stock; el Neural Engine sigue experimental; la voz requiere aceptación en navegadores/dispositivos reales; y el piloto sigue dependiendo de datos POS/ERP auténticos, conciliación y evidencia E2E. El estado comercial no se eleva por integrar estas capacidades sin completar esas validaciones.
