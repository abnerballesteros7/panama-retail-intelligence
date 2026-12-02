# Stage 7.31 — opt-in explícito para persistencia de pronósticos experimentales

**Estado:** endurecimiento implementado en rama de trabajo; pendiente de CI y revisión.  
**Fecha:** 2 de diciembre de 2026.

## Hallazgo

El pipeline de Stage 7.27 permite evaluar pronósticos experimentales en memoria con contratos de calendario/surtido. El punto de entrada `run_and_persist_calendar_assortment_forecast` podía guardar un artefacto cuando la cobertura diaria resultaba suficiente, sin que el caller expresara explícitamente que aceptaba persistir el resultado experimental.

No existe actualmente un call site de producción en Streamlit o en un job; aun así, un futuro caller podía invocar la función exportada y guardar una evaluación experimental sin una intención explícita. El riesgo aplicaba tanto a contratos caller-supplied como a contratos clasificados como database-approved.

## Cambio

- Se añade `allow_experimental_persistence: bool = False`.
- La persistencia de cualquier pronóstico experimental se omite por defecto, independientemente de la clasificación del contrato.
- Solo el valor booleano explícito `True` permite guardar el artefacto experimental, incluso cuando el contrato proviene de evidencia aprobada en base de datos.
- Valores que no sean booleanos se rechazan.
- La ruta `database_approved_immutable` conserva su gate de evidencia operativa, pero también requiere el opt-in explícito para persistir el artefacto experimental.
- La evaluación en memoria sigue siendo experimental y no habilita recomendaciones, compras ni reposición.
- La RPC y sus controles de autorización/RLS no cambian.

## Pruebas

- Contrato no verificado elegible: devuelve forecast experimental pero no persiste por defecto.
- Contrato aprobado por base de datos: tampoco persiste por defecto.
- Opt-in booleano explícito: permite probar la persistencia mediante cliente Supabase autenticado simulado.
- Opt-in no booleano: se rechaza y no ejecuta RPC.
- Evidencia incompleta: continúa sin ejecutar RPC.
- La procedencia explícita sigue reenviándose sin inferencias.

## Límites

- No autentica el POS/ERP.
- No cambia `source_authenticity_verified` ni `forecast_eligible` de importaciones manuales.
- No crea tablas ni migraciones.
- No se invoca desde la interfaz ni desde jobs de producción.
- No habilita pronósticos comerciales.
- El opt-in es una protección para la ruta experimental, no una autorización de producción.

## Resultado esperado

La persistencia de cualquier evaluación experimental requiere intención explícita del caller. El comportamiento predeterminado es no escribir.
