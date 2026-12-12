# PRI Demo Center

## Objetivo

Ofrecer un único punto de demostración comercial de PRI desde la aplicación Streamlit existente, sin desplegar una aplicación distinta para cada prospecto.

## Acceso

La ruta pública se abre agregando `?demo=1` a la URL principal de PRI:

`https://panama-retail-intelligence.streamlit.app/?demo=1`

El acceso normal de PRI continúa utilizando su autenticación habitual.

## Aislamiento y seguridad

- La ruta pública se evalúa antes de la validación de sesión.
- La vista importa únicamente el módulo de demostración comercial.
- Los indicadores se calculan desde `data/processed/historial_ventas.csv`, incluido en el repositorio.
- La vista no crea un cliente Supabase, no consulta tablas de clientes y no realiza escrituras.
- Los datos deben identificarse siempre como sintéticos; no representan a una empresa ni resultados reales.
- No se deben incluir credenciales, datos personales ni información comercial de prospectos en los archivos de demostración.

## Alcance de esta primera versión

La primera versión publica el dashboard ejecutivo de retail ya existente: período, ingresos simulados, unidades, productos, departamentos, evolución, resumen mensual y exportación CSV.

Las demostraciones especializadas para distribución, trazabilidad alimentaria y grupos empresariales requieren escenarios y datasets sintéticos propios, y deben añadirse únicamente cuando cada pantalla pueda distinguir claramente las capacidades disponibles de las adaptaciones pendientes.

## Despliegue

No requiere una segunda aplicación ni un proyecto Supabase adicional. Al desplegarse el commit de esta funcionalidad en Streamlit Community Cloud, la ruta queda disponible en la misma URL de PRI.

## Validación manual

1. Abrir la URL con `?demo=1` en una ventana privada sin iniciar sesión.
2. Confirmar que aparece PRI Demo Center.
3. Cambiar el período y comprobar que los indicadores y gráficos responden.
4. Descargar el CSV y verificar que contiene únicamente datos sintéticos.
5. Abrir la URL normal sin el parámetro y confirmar que sigue apareciendo el inicio de sesión habitual.
