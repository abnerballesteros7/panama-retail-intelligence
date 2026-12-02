# Stage 7.31 — opt-in explícito para persistencia de pronósticos experimentales

**Estado:** endurecimiento implementado en rama de trabajo; pendiente de CI y revisión.  
**Fecha:** 2 de diciembre de 2026.

## Hallazgo

El pipeline de Stage 7.27 permite evaluar en memoria un contrato de calendario/surtido clasificado como `caller_supplied_not_verified`. Esa ruta es útil para pruebas y experimentación, pero el punto de entrada `run_and_persist_calendar_assortment_forecast` también podía guardar un artefacto cuando la cobertura diaria resultaba suficiente, sin que el caller expresara explícitamente que aceptaba persistir evidencia no verificada.

No existe actualmente un call site de producción en Streamlit o en un job; aun así, un futuro caller podía invocar la función exportada y guardar una evaluación experimental sin una intención explícita.

## Cambio

- Se añade `allow_unverified_experimental_persistence: bool = False`.
- Si el contrato está clasificado como `caller_supplied_not_verified`, la persistencia se omite por defecto.
- Solo el valor booleano explícito `True` permite guardar el artefacto experimental.
- Valores que no sean booleanos se rechazan.
- La ruta `database_approved_immutable` conserva su gate existente de evidencia operativa.
- La evaluación en memoria sigue siendo experimental y no habilita recomendaciones, compras ni reposición.
- La RPC y sus controles de autorización/RLS no cambian.

## Pruebas

- Contrato no verificado elegible: devuelve forecast experimental pero no persiste por defecto.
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

La persistencia de una evaluación basada en evidencia caller-supplied no verificada requiere intención explícita del caller. El comportamiento predeterminado es no escribir.
