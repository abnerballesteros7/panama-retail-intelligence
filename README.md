<!-- PRI-CURRENT-STATUS-START -->

## Estado actual de PRI — 18 de diciembre de 2026

**Panama Retail Intelligence (PRI)** está evolucionando hacia una plataforma SaaS de inteligencia comercial para el retail panameño.

### Plataforma actual
- **Frontend:** React 19, TypeScript y Vite.
- **Aplicación:** Cloudflare Workers (`pri-web-app`).
- **Backend y datos:** Supabase, PostgreSQL, Auth y Row Level Security (RLS).
- **Protección de acceso:** Cloudflare Turnstile.
- **Aplicación publicada:** https://pri-web-app.abnerballesteros7.workers.dev

### PRI Intelligence y PRI AI
- PRI Intelligence presenta indicadores basados en los registros disponibles y autorizados.
- PRI AI utiliza actualmente Qwen 3.8 27B mediante Cloudflare Workers AI.
- Las respuestas deben utilizar datos reales y respetar los permisos de acceso.
- Neural Core es la dirección arquitectónica para evolucionar hacia una inteligencia propia y agnóstica del proveedor; no representa un modelo propio ya entrenado.

### Integraciones y datos
- Integration Hub dispone de componentes de interfaz y backend para conexiones e integración.
- Las conexiones externas y sincronizaciones reales todavía requieren validación operativa.
- La sincronización permanece deshabilitada mientras no se complete la configuración de seguridad, incluida la lista de hosts permitidos.
- Retail Core y FoodTrace forman parte de la arquitectura funcional de PRI y deben mantener un catálogo de productos coherente.

### Operación y administración
- POS: validado y cerrado como módulo implementado.
- Autenticación, perfiles, organizaciones, sucursales y permisos deben conservar el aislamiento mediante Supabase RLS.
- La importación de datos debe alimentar las fuentes utilizadas por los módulos de inteligencia.

### Desarrollo y despliegue
El proyecto utiliza Vite para compilar la aplicación y Wrangler para desplegar el Worker en Cloudflare. Un resultado de compilación satisfactorio no implica por sí solo que la última versión haya sido publicada.

**Nota:** Las secciones históricas de este README se conservan como registro de decisiones, etapas anteriores y evolución técnica. En caso de diferencias, esta sección describe el estado más reciente documentado.

<!-- PRI-CURRENT-STATUS-END -->

<div align="center">

# 🇵🇦 Panama Retail Intelligence

### Inteligencia comercial para el retail panameño

**PRI** es una plataforma SaaS multiempresa en desarrollo para centralizar, analizar y convertir datos comerciales en información útil para la toma de decisiones.

[![Python](https://img.shields.io/badge/Python-3.14.10-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.67.0-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Supabase](https://img.shields.io/badge/Supabase-Backend-3FCF8E?logo=supabase&logoColor=white)](https://supabase.com/)
[![Docker](https://img.shields.io/badge/Docker-Portable-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![License](https://img.shields.io/badge/Estado-En%20desarrollo-orange)](#estado-del-proyecto)

</div>

---

## 📌 Sobre PRI

Panama Retail Intelligence nace con el objetivo de ofrecer a supermercados y empresas del sector retail en Panamá una plataforma para gestionar información operativa y comprender mejor el comportamiento de sus negocios.

PRI se construye como un servicio **multiempresa (multi-tenant)**: distintas organizaciones trabajan en una misma plataforma manteniendo separados sus datos y accesos mediante controles de aplicación y PostgreSQL Row Level Security (RLS).

## 🎯 Objetivos

- Centralizar información de organizaciones, sucursales y operaciones.
- Facilitar el análisis de ventas, productos e inventario.
- Proporcionar indicadores para apoyar decisiones comerciales.
- Administrar usuarios, roles y permisos de forma controlada.
- Proteger la información de cada organización.
- Incorporar analítica avanzada e inteligencia artificial de manera controlada.

## 🧩 Módulos y capacidades

### Centro de Control PRI

Área administrativa global reservada al **Super Admin** de la plataforma:

- Panel general de administración.
- Gestión de organizaciones.
- Gestión de supermercados y sucursales.
- Gestión centralizada de cuentas de usuario.
- Consulta y asignación de roles organizacionales.
- Administración de capacidades centrales de PRI.

> La creación de cuentas Auth y la aprobación final de acceso permanecen reservadas al Super Admin. Los Owners autorizados pueden enviar solicitudes de acceso para colaboradores de su propia organización; no pueden crear cuentas Auth ni asignar membresías directamente.

### Acceso y autenticación

- Inicio de sesión mediante Supabase Auth.
- Verificación de seguridad con Cloudflare Turnstile.
- Invitaciones de usuarios por correo electrónico.
- Configuración de contraseña al aceptar una invitación.
- Recuperación de contraseña mediante correo y código.
- Validación del perfil, estado activo y membresía antes de permitir el acceso.

**Flujo de alta:** un Owner autorizado puede solicitar acceso para un colaborador de su organización, con rol y sucursal propuestos. El Super Admin revisa y aprueba la solicitud; la creación de la cuenta Auth, el perfil, la membresía y la invitación se ejecutan desde el flujo administrativo. Supabase envía el correo y la persona establece su contraseña mediante el enlace recibido. La URL de retorno debe estar autorizada en Supabase Auth.

### Organizaciones, sucursales y permisos

La arquitectura contempla organizaciones con una o varias sucursales y miembros con roles organizacionales.

| Rol | Alcance general |
|---|---|
| Owner | Propietario de la organización |
| Manager | Administración operativa |
| Analyst | Análisis de información |
| Employee | Operaciones asignadas |

Los permisos efectivos se determinan en el backend y en PostgreSQL RLS. Los Owners con `organization.manage` pueden actualizar la configuración de su propia organización; con `branches.manage` pueden crear y actualizar sus sucursales. No pueden administrar organizaciones o sucursales de otros clientes. La eliminación física de sucursales y la administración de cuentas de usuario permanecen reservadas al Super Admin. Ocultar una opción en la interfaz no sustituye un control de autorización.

### Inteligencia comercial

La plataforma contempla capacidades para:

- Análisis de ventas e ingresos.
- Rendimiento por producto y departamento.
- Seguimiento de inventario.
- Historial de precios.
- Comparaciones entre períodos.
- Reportes e indicadores empresariales.

La disponibilidad de cada función depende de su estado de implementación y validación.

### PRI AI — inteligencia interna

**PRI AI** es el componente de inteligencia artificial interno de la plataforma. Está separado de las funciones de inteligencia empresarial que PRI pueda ofrecer a las organizaciones clientes.

La implementación actual incluye:

- Orquestación de conversaciones y contexto autorizado.
- Integración de PRI Intelligence con Qwen mediante un adaptador compatible con OpenAI.
- Selección central del modelo por el Super Admin.
- Herramientas de consulta con lista permitida y validación de permisos.
- Consultas de solo lectura sobre información autorizada.
- Cobertura de ventas por producto y sucursal, condicionada por calendario y surtido aprobados.
- Resúmenes de ventas con paginación y límites explícitos de volumen.
- Detección estadística de anomalías basada en días históricos observados, con validación de datos no finitos y lectura histórica acotada.
- Asistente flotante con dictado y lectura por voz del navegador, sujeto a compatibilidad y permisos del dispositivo.
- Límites de mensajes, historial y ejecución de herramientas.

PRI AI no debe ejecutar SQL arbitrario, código Python arbitrario ni operaciones de escritura. Cada herramienta vuelve a comprobar la identidad y los permisos antes de consultar datos. Su comportamiento y controles siguen sujetos a pruebas de seguridad y validación operativa.

## 🏗️ Arquitectura tecnológica

| Componente | Tecnología | Responsabilidad |
|---|---|---|
| Aplicación web | Python + Streamlit | Interfaz y experiencia de usuario |
| Base de datos | PostgreSQL (Supabase) | Datos operativos y relacionales |
| Autenticación | Supabase Auth | Identidad, sesiones e invitaciones |
| Autorización | PostgreSQL RLS + lógica de aplicación | Separación de datos y permisos |
| Verificación anti-bots | Cloudflare Turnstile | Protección del inicio de sesión |
| Inteligencia artificial | Cloudflare Workers AI (Qwen) | Proveedor único de PRI Intelligence |
| Contenedores | Docker | Empaquetado portable de la aplicación |
| Repositorio | GitHub | Código fuente y control de versiones |
| Despliegue actual | Streamlit Community Cloud | Publicación actual de la aplicación |
| Despliegue futuro | Plataforma de contenedores en la nube | Pendiente de selección y validación |

### Enfoque multi-tenant y seguridad

PRI utiliza una arquitectura de base de datos compartida con separación lógica por organización y sucursal. El diseño contempla:

- Relaciones entre usuarios, organizaciones y sucursales.
- Roles y permisos organizacionales.
- Row Level Security (RLS) en PostgreSQL.
- Validación de acceso en el backend.
- Credenciales administrativas reservadas para operaciones privilegiadas del servidor.
- Registros de auditoría para operaciones contempladas por el sistema.

RLS está habilitado en las tablas del esquema `public` verificadas en la revisión de seguridad, y `anon` no tiene privilegios de lectura ni escritura sobre ellas. La migración `20261130031007_move_pri_rls_helpers_to_private_schema` centralizó los helpers de autorización en `private`; `20261130040333_owner_org_branch_permissions` alineó las políticas de organizaciones y sucursales con RBAC; y `20261130041005_rls_policy_performance` optimizó políticas e índices. Se probaron transaccionalmente dos Owners de organizaciones distintas: cada uno pudo actualizar su propia organización y sucursal (1 fila) y no pudo actualizar las del otro tenant (0 filas). También se verificó aislamiento de lectura y actualización en siete tablas comerciales (`products`, `sales`, `sale_items`, `daily_sales`, `inventory`, `price_history` y `csv_imports`), además de rechazos de INSERT cross-tenant. Todas las pruebas usaron fixtures y `ROLLBACK`, sin dejar cambios persistentes. La revisión de seguridad y rendimiento está documentada en [security-performance-review-2026-11-30.md](supabase/documentation/security-performance-review-2026-11-30.md). El 2-DIC-2026 se amplió la aceptación alojada con una matriz transaccional RLS/RBAC para Manager, Analyst y Employee: se verificaron lecturas autorizadas, límites de escritura y aislamiento cross-tenant, siempre con `ROLLBACK` y sin crear cuentas Auth. La evidencia y sus límites están en [hosted-e2e-acceptance-2026-12-02.md](docs/hosted-e2e-acceptance-2026-12-02.md). Posteriormente, el usuario creó y utilizó cuatro cuentas Auth independientes de laboratorio (Owner, Manager, Analyst y Employee) en la organización 7/sucursal 12. Esto cierra la creación y primer uso de esas cuentas, pero no sustituye el registro detallado de cada acción E2E, las pruebas de importación CSV ni la aceptación comercial. En diciembre de 2026 se aplicaron migraciones adicionales de endurecimiento, evidencia operativa y persistencia de evaluaciones. Hay una limitación pendiente: el ejecutor de migraciones alojado no pudo modificar los privilegios por defecto pertenecientes al rol `supabase_admin`; las migraciones aplicadas endurecieron los valores por defecto del rol `postgres`, pero no se debe asumir que los valores por defecto de `supabase_admin` quedaron modificados.

## 📁 Estructura principal del repositorio

```text
panama-retail-intelligence/
├── .github/
├── data/
│   ├── raw/
│   └── processed/
├── docker/
│   └── entrypoint.py
├── migrations/
├── src/
│   ├── pri_ai_core/
│   │   ├── providers/
│   │   ├── context.py
│   │   ├── orchestrator.py
│   │   ├── security.py
│   │   ├── settings.py
│   │   └── tools.py
│   ├── auth.py
│   ├── login_view.py
│   ├── pri_ai.py
│   ├── super_admin.py
│   ├── workspace.py
│   ├── supabase_client.py
│   └── turnstile.py
├── tests/
├── Dockerfile
├── dashboard.py
├── main.py
└── requirements.txt
```

Los archivos CSV de data/raw/ y data/processed/ incluyen datos de demostración utilizados por la aplicación. Se conservan en el repositorio y en la imagen Docker mientras formen parte del comportamiento actual de PRI.

## ⚙️ Ejecución local con Python

### 1. Requisitos

- Python 3.13.
- Git.
- Un proyecto de Supabase configurado.
- Claves de Cloudflare Turnstile para habilitar el inicio de sesión.
- Un API Token de Cloudflare con Workers AI Read y Edit, y el Account ID de la cuenta.

### 2. Clonar el repositorio

```bash
git clone https://github.com/abnerballesteros7/panama-retail-intelligence.git
cd panama-retail-intelligence
```

### 3. Crear y activar un entorno virtual

Windows:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

Linux / macOS:

```bash
python3.13 -m venv .venv
source .venv/bin/activate
```

### 4. Instalar dependencias

```bash
python -m pip install -r requirements.txt
```

Dependencias fijadas actualmente:

- streamlit==1.67.0
- pandas==3.1.1
- supabase==2.34.1
- httpx==0.28.1

### 5. Configurar secretos locales

Crear .streamlit/secrets.toml. No subir este archivo al repositorio.

```toml
SUPABASE_URL = "https://TU-PROYECTO.supabase.co"
SUPABASE_KEY = "TU_CLAVE_PUBLICA_O_ANON"
SUPABASE_SERVICE_ROLE_KEY = "TU_SERVICE_ROLE_KEY"

APP_URL = "http://localhost:8501/"
TURNSTILE_SITE_KEY = "TU_TURNSTILE_SITE_KEY"

QWEN_API_KEY = "TU_CLOUDFLARE_API_TOKEN"
QWEN_BASE_URL = "https://api.cloudflare.com/client/v4/accounts/TU_ACCOUNT_ID/ai/v1"


```

SUPABASE_SERVICE_ROLE_KEY es una credencial altamente privilegiada. Debe permanecer exclusivamente en el entorno servidor. Nunca debe enviarse al navegador, incluirse en el repositorio ni compartirse en mensajes.

QWEN_API_KEY y QWEN_BASE_URL habilitan PRI Intelligence. QWEN_API_KEY es el API Token de Cloudflare y QWEN_BASE_URL contiene el Account ID de 32 caracteres de tu cuenta. PRI utiliza el modelo @cf/qwen/qwen3.8-27b mediante el endpoint OpenAI-compatible de Workers AI. Sin clave o endpoint válidos, PRI AI permanece pausado y no envía contexto comercial al proveedor. En Workers Free hay una asignación total de 10,000 Neurons diarios; al agotarla, las solicitudes se detienen y se requiere pasar a Workers Paid para continuar. En Workers Paid, el exceso sobre la asignación gratuita se cobra según el consumo. PRI debe permanecer dentro del plan Free mientras no exista presupuesto; revisa el panel de Neurons y no habilites un plan de pago. Verifica además las condiciones de tratamiento de datos antes de habilitar datos reales.

### 6. Ejecutar Streamlit

```bash
python -m streamlit run dashboard.py
```

La aplicación estará disponible normalmente en http://localhost:8501.

## 🐳 Ejecución con Docker

La imagen Docker es independiente del proveedor de nube. Puede ejecutarse localmente y servir como base para un despliegue posterior en cualquier plataforma compatible con contenedores.

### Requisitos

- Docker Engine o Docker Desktop.
- Variables de entorno de Supabase.
- Claves de servicios opcionales según las funciones que se quieran habilitar.

### 1. Crear el archivo de variables

Crear un archivo local llamado .env.docker en la raíz del proyecto. Este archivo está excluido de Git y del contexto de construcción Docker.

```dotenv
SUPABASE_URL=https://TU-PROYECTO.supabase.co
SUPABASE_KEY=TU_CLAVE_PUBLICA_O_ANON
SUPABASE_SERVICE_ROLE_KEY=TU_SERVICE_ROLE_KEY

APP_URL=http://localhost:8501/
TURNSTILE_SITE_KEY=TU_TURNSTILE_SITE_KEY

QWEN_API_KEY=TU_CLOUDFLARE_API_TOKEN
QWEN_BASE_URL=https://api.cloudflare.com/client/v4/accounts/TU_ACCOUNT_ID/ai/v1

```

Las variables de Turnstile y Qwen son opcionales para el arranque. PRI Intelligence permanecerá pausado hasta que QWEN_API_KEY y QWEN_BASE_URL estén configurados correctamente.

No uses credenciales reales en ejemplos, imágenes, registros compartidos ni comandos guardados en el historial de la terminal.

### 2. Construir la imagen

```bash
docker build -t pri:local .
```

### 3. Iniciar el contenedor

```bash
docker run -d \
  --name pri-app \
  --env-file .env.docker \
  -p 8501:8501 \
  pri:local
```

Abrir http://localhost:8501.

### 4. Verificar el estado y los registros

```bash
docker ps
docker logs pri-app
docker inspect --format='{{.State.Health.Status}}' pri-app
```

La imagen incluye una comprobación de salud HTTP contra el endpoint de salud de Streamlit. El proceso se ejecuta como usuario no-root pri (UID 10001).

### 5. Detener y eliminar el contenedor

```bash
docker rm -f pri-app
```

La imagen local permanece disponible hasta eliminarla explícitamente con docker rmi pri:local.

### Secretos y despliegue

El punto de entrada crea .streamlit/secrets.toml al iniciar el contenedor, a partir de las variables inyectadas en tiempo de ejecución. El archivo se crea con permisos restrictivos y no se incorpora a la imagen durante la construcción.

En una plataforma de contenedores, configura las variables mediante el gestor de secretos o la configuración segura del servicio. No copies .env.docker a la imagen ni lo subas a GitHub.

## ☁️ Despliegue actual y futuro

La aplicación publicada actualmente utiliza Streamlit Community Cloud:

**Aplicación:** https://panama-retail-intelligence.streamlit.app/

Docker se está preparando como formato portable de despliegue. La infraestructura de nube futura todavía no está desplegada ni debe considerarse operativa. La selección de proveedor, registro de imágenes, redes, dominios y monitoreo se abordará después de completar las validaciones técnicas y de seguridad. El procedimiento de respaldo y recuperación está documentado en [runbook de backup y restore](docs/operations/backup-restore-runbook.md). El 6-DIC-2026 se completó un ensayo local de restauración desde un respaldo cifrado AES-256: se verificaron hashes, restauración de esquema y datos, paridad de conteos de las 28 tablas públicas y controles de integridad/permisos. La evidencia y sus límites están en [backup-and-restore-validation-2026-12-06.md](docs/backup-and-restore-validation-2026-12-06.md). Este ensayo no demuestra recuperación en un proveedor externo ni establece RPO/RTO comerciales.

## 🔐 Consideraciones de seguridad

- No guardar contraseñas ni claves privadas en GitHub.
- No compartir la clave service_role de Supabase.
- Mantener RLS habilitado y revisar las políticas de cada tabla con datos de clientes.
- Validar en el servidor las operaciones privilegiadas y los permisos de cada usuario.
- Probar explícitamente que un usuario de una organización no pueda consultar ni modificar datos de otra.
- Revisar los registros de auditoría y los procedimientos de recuperación antes de operaciones sensibles.
- Usar datos de prueba mientras se completan las validaciones.
- No considerar una prueba unitaria como sustituto de una prueba real de autorización y aislamiento multiempresa.
- No enviar datos comerciales a ningún proveedor hasta verificar sus condiciones de tratamiento, retención y cuota. PRI Intelligence permanecerá pausado mientras falten las credenciales Qwen.

## 🧪 Pruebas automatizadas

Las pruebas se encuentran en tests/. Se pueden ejecutar en un entorno con las dependencias del proyecto y pytest instalados:

```bash
python -m pip install pytest
python -m pytest -q
```

Las pruebas automatizadas cubren contratos y comportamientos de la aplicación, incluidos componentes de PRI AI y validación de configuración Docker. Las pruebas locales no certifican conectividad de producción, políticas RLS remotas ni el flujo real de correo de Supabase.

## 📥 Importaciones CSV — integridad y aceptación operativa (5-DIC-2026)

PRI admite cinco tipos de importación: productos, ventas diarias, inventario, tickets POS (individual_sales) e historial de precios. La implementación incluye validación de encabezados y alias, límites de tamaño/filas, escritura transaccional, ledger por fila, resultados durables rejected/unknown, idempotencia y controles de procedencia/recuperación. Las operaciones de recuperación no deben habilitarse para usuarios finales hasta completar su aceptación con datos auténticos.

**Estado de código y base de datos:** las correcciones de recuperación están integradas en main; las migraciones remotas y los archivos SQL del repositorio están reconciliados tras aplicar la migración `20261206084641_enforce_branch_product_barcode_uniqueness` (38 migraciones registradas en Supabase). La auditoría alojada confirmó 28/28 tablas públicas con RLS habilitado, 76 políticas públicas y cero privilegios de tabla para anon. La regla de unicidad normalizada de código de barras por sucursal está activa; la comprobación posterior confirmó cero grupos duplicados. No se ejecutó replay automático ni se deben realizar importaciones/replays en producción sin autorización específica.

**Aceptación pendiente — issue [#250](https://github.com/abnerballesteros7/panama-retail-intelligence/issues/250):** todavía hacen falta exportaciones reales y representativas de los cinco tipos. Deben validarse encabezados, codificación, separadores, fechas, filas inválidas, conteos, ledger, idempotencia, resultados terminales y ausencia de duplicados. Los fixtures sintéticos y la CI prueban contratos técnicos, pero no demuestran compatibilidad con un POS/ERP concreto. El sistema POS/ERP de referencia reportado para el entorno piloto es ICG FrontRetail 2022 junto con CSP Conectividad. Esta identificación no equivale a una integración validada: todavía faltan exportaciones auténticas autorizadas, mapeo de campos, conciliación de totales y pruebas de los cinco tipos de importación. PRI no declara compatibilidad con ICG ni con CSP hasta completar esas verificaciones.

Ventas diarias y tickets POS son representaciones alternativas de ventas para un mismo período: no deben importarse ni sumarse como totales independientes. Las filas ausentes no se interpretan como días con cero ventas. En inventario, la recuperación requiere evidencia fiable de secuencia/watermark para evitar repetir movimientos.

**CI de código:** el commit 52b89ccebd0967592b7aaa49a0df49e4a536bda6 completó la suite con 756 pruebas aprobadas, 2 omitidas y 132 subpruebas aprobadas. El commit documental posterior 56777b392c469565ed32e7729f0ab267f18da248 pasó PRI Branch Guard. Estos resultados no sustituyen la aceptación con exportaciones reales.

## 🧠 PRI Intelligence + PRI AI — Etapa 7

La Etapa 7 construye la capa de inteligencia analítica y conversacional de PRI. Separa el motor que calcula y valida resultados del componente de IA que interpreta solicitudes y presenta respuestas.

**Estado oficial: CERRADA EN SU ALCANCE DE IMPLEMENTACIÓN TÉCNICA (2-DIC-2026).** El código, las pruebas automatizadas, los controles de seguridad de PRI AI/PRI Intelligence y la documentación de los bloques 7.1–7.31 están integrados en `main`. Este cierre no declara pronósticos comercialmente validados ni aceptación E2E/producción: siguen pendientes la evidencia detallada de recorridos por rol, la confirmación del despliegue y datos POS/ERP auténticos. Consulta [cierre técnico de Stage 6 y Stage 7](docs/stage-7-closure-2026-12-02.md).

### Componentes

- **PRI Intelligence:** contratos analíticos, análisis consolidado de ventas por sucursal y motor experimental de pronósticos.
- **PRI AI Core:** orquestación de conversaciones, registro controlado de capacidades, validación de argumentos y comprobaciones de identidad, permisos y alcance.
- **Cobertura de datos:** distingue ventas observadas, ceros confirmados, observaciones faltantes, productos fuera de surtido y posibles quiebres de inventario. Una fila ausente nunca se interpreta automáticamente como venta cero.
- **Calendario y surtido histórico:** contratos explícitos para días de operación y períodos en que un producto estuvo disponible en una sucursal. No se infieren a partir del estado actual del producto, del primer registro de venta ni de calendarios genéricos.
- **PRI Decision Support:** capa de recomendaciones explicables prevista en la arquitectura; todavía no debe considerarse una función comercial terminada.

### Estado de pronósticos

El motor actual es experimental y utiliza modelos base (último valor, promedio móvil, estacional ingenuo y tendencia lineal), con validación temporal, métricas MAE/WAPE y restricciones de cobertura e historial. La integración con calendario y surtido bloquea pronósticos cuando la evidencia está incompleta o es desconocida.

**Limitaciones conocidas:** no hay evidencia suficiente para afirmar precisión comercial; no se han incorporado de forma completa promociones, precios, devoluciones, quiebres históricos ni conciliación entre ventas diarias y transacciones POS. Los resultados dependen de evidencia autorizada, completa y trazable.

### Evidencia operativa, evaluación reproducible y seguridad

El diseño de fuentes confiables define procedencia, versiones, correcciones auditables, fechas efectivas, revisión de integridad y autorización por tenant. La estructura de persistencia para evidencia operativa ya fue desplegada en Supabase: lotes de evidencia, calendario operativo, surtido, disponibilidad de productos y observaciones de importación de ventas. Su conexión con fuentes POS/ERP reales y su validación operativa siguen pendientes; desplegar el esquema no significa que ya existan integraciones productivas.

PRI AI no recibe autoridad de los identificadores proporcionados por el modelo: la organización y las sucursales autorizadas deben derivarse del principal autenticado en el backend. Las capacidades deben validar permisos al ejecutarse. La IA no debe ejecutar SQL arbitrario ni código arbitrario.

### Persistencia de artefactos de evaluación

La migración `intelligence_evaluation_artifact_persistence` fue aplicada en Supabase después de fusionar el PR [#84](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/84). Crea `public.intelligence_evaluation_artifacts` para conservar artefactos de evaluación de pronósticos con alcance por sucursal y organización.

- RLS habilitado y política de lectura para usuarios autenticados con permiso `intelligence.evaluations.read`.
- Los usuarios autenticados tienen acceso de lectura según `intelligence.evaluations.read`; no tienen INSERT, UPDATE ni DELETE directo sobre la tabla.
- Un trigger de inmutabilidad impide modificar o eliminar artefactos existentes, incluso mediante `service_role`.
- Stage 7.26 prepara una RPC pública `SECURITY INVOKER` que delega en una función privada `SECURITY DEFINER` para escribir con el usuario autenticado. La base de datos deriva `organization_id` desde la sucursal y `created_by` desde `auth.uid()`; no acepta esos valores del cliente.
- La escritura requiere `intelligence.evaluations.write` y acceso activo a la sucursal. El permiso se asigna a Owner, Manager y Analyst; Employee queda excluido. Super Admin no utiliza el escritor de datos de clientes.
- La RPC valida producto-sucursal, modelo, horizonte, huellas, procedencia y métricas. El artefacto conserva una FK explícita al producto y a su sucursal; una huella repetida en la misma sucursal es idempotente y un contenido distinto con la misma huella se rechaza.
- La implementación Python usa el cliente Supabase autenticado y nunca crea un cliente `service_role`.
- Stage 7.26: la migración `20261202035100_intelligence_evaluation_artifact_write_rpc` está aplicada y sincronizada en Supabase. PR [#104](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/104) fusionado; CI #536, #537 y #538 verdes. Las pruebas alojadas transaccionales verificaron escritura Owner/Manager/Analyst, denegación Employee y Super Admin, aislamiento entre sucursales, idempotencia y rollback. La tabla permanece vacía: no se generaron artefactos de producción. El adaptador Python autenticado quedó conectado al punto de entrada del pipeline en Stage 7.27.
- Stage 7.27 (integración de código completada): PR [#106](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/106) fusionado en `main` (commit `45a9fc8f398b42f16195786bbc7ac81cc3908ad2`). CI #541 y #542 verdes: 458 pruebas Python + 46 subpruebas, construcción de las imágenes de producción y PostgreSQL 17, y pgTAP aprobados. El pipeline de calendario/surtido persiste una evaluación elegible mediante el cliente Supabase autenticado; si la cobertura no permite pronosticar, no realiza ninguna escritura. PRI AI Core registra y expone a Gemini una capacidad de solo lectura para consultar artefactos de una sucursal, validando `intelligence.evaluations.read` y RLS. No se habilitan escrituras desde Gemini ni se usa `service_role`. La interfaz de historial se incorpora en Stage 7.28. No hay evaluaciones de producción.
- Stage 7.28 (integración de interfaz completada): PR [#107](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/107) fusionado en `main` (commit `14279ff4081e747f3602c930db47190b042a9a99`). CI #547 y ejecución posterior a la fusión #548 completadas con `success`; la suite incluyó 469 pruebas Python + 46 subpruebas, construcción de imagen de producción y PostgreSQL 17, y pgTAP. La página **Inteligencia** presenta el historial por sucursal, métricas, procedencia y exportación CSV. Reutiliza la capacidad de solo lectura y RLS; no ejecuta pronósticos ni escribe datos. La aceptación visual/manual y la verificación del despliegue Streamlit siguen pendientes. Consulta alojada de solo lectura al 2-DIC-2026: 0 evaluaciones y 0 filas en las tablas de ventas diarias, snapshots de importación y evidencia operativa necesarias para producir evaluaciones reales.

La migración de Stage 7.25 está registrada en el historial de Supabase como `intelligence_evaluation_artifact_persistence`. El despliegue de la tabla no activa pronósticos comerciales ni certifica su precisión.

Documentación técnica relacionada:

- [Arquitectura cognitiva de PRI AI Core](docs/stage-7-pri-ai-core-cognitive-architecture-2026-12-01.md)
- [Arquitectura de aprendizaje híbrido](docs/stage-7-hybrid-learning-architecture-2026-12-01.md)
- [Auditoría de preparación de datos](docs/stage-7-1-data-readiness-audit-2026-12-01.md)
- [Semántica de cobertura diaria](docs/stage-7-3-data-coverage-semantics-2026-12-01.md)
- [Pipeline de pronóstico condicionado por cobertura](docs/stage-7-4-coverage-gated-forecast-pipeline-2026-12-01.md)
- [Análisis consolidado multi-sucursal](docs/stage-7-6-consolidated-multi-branch-sales-analysis-2026-12-01.md)
- [Contratos de calendario y surtido](docs/stage-7-7-calendar-assortment-evidence-contracts-2026-12-01.md)
- [Integración de pronósticos con calendario y surtido](docs/stage-7-7-calendar-assortment-forecast-integration-2026-12-01.md)
- [Stage 7.27 — pipeline y PRI AI Core](docs/stage-7-27-evaluation-pipeline-ai-core-2026-12-02.md)
- [Stage 7.28 — historial de evaluaciones en el workspace](docs/stage-7-28-forecast-evaluations-dashboard-2026-12-02.md)
- [Stage 7.29 — medición de uso de PRI AI](docs/stage-7-29-pri-ai-usage-metering-2026-12-02.md)
- [Stage 7.30 — política de datos de PRI AI](docs/stage-7-30-pri-ai-customer-data-policy-gate-2026-12-02.md)
- [Paquete de preparación para piloto comercial](docs/pilot-readiness-2026-12-02.md)
- [Stage 7.31 — opt-in de persistencia experimental](docs/stage-7-31-unverified-forecast-persistence-guard-2026-12-02.md)
- [Guía de incorporación de datos de supermercados](docs/data-onboarding-guide-2026-12-02.md)
- [Diseño de fuentes de evidencia operativa confiables](docs/stage-7-7-trusted-operational-evidence-design-2026-12-01.md)

## 🗺️ Estado del proyecto

**Estado general: implementación técnica de Stage 6 y Stage 7 cerrada; preparación comercial/piloto todavía abierta.** PRI no está declarado listo para producción. La CI y el runtime de contenedor están alineados con Python 3.14.10; el entorno local Python 3.13 sigue siendo válido para desarrollo. El cierre técnico y sus límites están registrados en [Stage 7 closure](docs/stage-7-closure-2026-12-02.md).

### Etapas completadas y verificadas

- **Base técnica y Docker:** imagen local `pri:local-test` construida y verificada; suite de pruebas de la etapa base completada.
- **Identidad y autenticación:** etapa 2 cerrada. La suite de GitHub Actions ejecutó 78 pruebas correctamente. El flujo de invitaciones, configuración de contraseña, inicio y cierre de sesión también fue probado manualmente.
- **Corrección de permisos de organizaciones y sucursales:** PR [#15](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/15) fusionada. La migración de RLS está aplicada en Supabase y se validó el aislamiento de dos Owners mediante transacciones con `ROLLBACK`.
- **Etapa 6 — preparación y seguridad automatizada de base de datos: CERRADA EN SU ALCANCE TÉCNICO.** PR [#45](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/45) fusionada; pruebas Python, Docker, PostgreSQL 17, diagnósticos de esquema y pgTAP integrados en CI. La reconciliación de migraciones y las validaciones alojadas transaccionales quedaron documentadas. No se creó una rama staging de pago. La aceptación E2E con sesiones reales sigue siendo una puerta de salida comercial, no una tarea pendiente de automatización de Stage 6.
- **PRI AI + PRI Intelligence — Stage 7: CERRADA EN SU ALCANCE DE IMPLEMENTACIÓN TÉCNICA.** Los bloques 7.1–7.31 están integrados y cubiertos por pruebas/documentación. Los pronósticos siguen siendo experimentales y bloqueados para uso comercial hasta validar fuentes auténticas, cobertura y precisión con un piloto.
- **Workspace operativo:** la navegación por rol conecta módulos de ventas, productos, inventario, precios, importaciones CSV, reportes, evidencia operativa y configuración de organización/sucursales. El 2-DIC-2026 se validaron en Supabase, como Owner autenticado y dentro de transacciones revertidas, operaciones CRUD de productos, ventas POS, líneas de venta, ventas diarias y precios; creación/actualización de importaciones; movimientos de inventario con ledger atómico y rechazo de stock negativo; y aislamiento de dos Owners entre organizaciones. La evidencia detallada está en [aceptación transaccional alojada](docs/hosted-e2e-acceptance-2026-12-02.md). Esto valida la capa PostgreSQL/RLS, no la interfaz Streamlit completa. Se añadieron pruebas Streamlit AppTest para la navegación visible de Owner, Manager, Analyst y Employee, usando principales simulados y datos sintéticos (PR #155, fusionada con CI verde). Estas pruebas verifican la interfaz renderizada bajo permisos simulados; no sustituyen recorridos E2E completos en navegador. Después, el usuario confirmó que creó y utilizó las cuatro cuentas Auth independientes de laboratorio (Owner, Manager, Analyst y Employee), por lo que la creación y primer uso ya no están pendientes. Sigue pendiente consolidar evidencia detallada de permisos/acciones por rol, además del flujo de invitaciones de producción y datos operativos representativos.

### Actualización de cierre — 3-DIC-2026

- **PR #164** ([RBAC Owner](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/164)) fue fusionada en el commit `a9dbebe`. La migración `20261203004213` se aplicó en Supabase: los roles Owner de las organizaciones existentes conservan 24 permisos y no reciben `users.manage`. La creación de cuentas Auth, invitaciones, aprobaciones y asignación de membresías permanece bajo el Super Admin.
- **PR #165** ([reconciliación de fixtures sintéticos](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/165)) fue fusionada en `ca00d73`. La CI de la PR terminó correctamente. Los ejemplos de ventas diarias y tickets representan el mismo conjunto sintético y no deben importarse ni sumarse como fuentes independientes.
- **PR #166** ([cierre documental](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/166)) fue fusionada en `0a5c7c7`; su CI de PR terminó correctamente. La fusión actualizó el estado de cierre técnico y dependencias del piloto.
- **HEAD de `main` verificado:** `0a5c7c778f76647d963feea64059c3701e28b819`. Esto confirma el estado del repositorio, no el commit que está sirviendo Streamlit Community Cloud.
- El usuario realizó una comprobación manual de la aplicación publicada y reportó que funcionaba correctamente (“10/10”). También confirmó que creó y utilizó las cuatro cuentas independientes de laboratorio: `pri.owner.test@proton.me`, `pri.manager.test@proton.me`, `pri.analyst.test@proton.me` y `pri.employee.test@proton.me`, en organización 7/sucursal 12. La evidencia se registra en [preparación para piloto](docs/pilot-readiness-2026-12-02.md) y [aceptación E2E alojada](docs/hosted-e2e-acceptance-2026-12-02.md). No se inventan resultados detallados por acción y el SHA desplegado sigue sin confirmarse.
- **Supabase Security Advisor:** la protección contra contraseñas filtradas continúa desactivada. Supabase documenta esta función como disponible en Pro y superiores; la organización actual usa el plan Free. No se puede cerrar en el plan actual sin cambiar de plan.
- **PRI Intelligence:** permanece pausado hasta configurar QWEN_API_KEY y QWEN_BASE_URL, y verificar las condiciones de tratamiento de datos de Cloudflare Workers AI.
- **Backups y recuperación:** el 6-DIC-2026 se creó un archivo cifrado AES-256, se verificó su integridad y se restauró localmente el esquema y los datos. Los conteos de las 28 tablas públicas coincidieron con producción y se revisaron RLS, políticas, FKs, triggers, secuencias y privilegios. La evidencia está en [backup-and-restore-validation-2026-12-06.md](docs/backup-and-restore-validation-2026-12-06.md). Esto valida una restauración local, no una recuperación externa completa; Auth/Storage y otros componentes de plataforma tienen límites documentados. RPO/RTO, calendario recurrente y prueba en host independiente siguen pendientes.

### Puertas pendientes antes de piloto/producción — estado verificado 6-DIC-2026

- **Base de datos y RLS:** auditoría alojada de solo lectura: 28/28 tablas públicas con RLS habilitado, 76 políticas públicas y cero grants de tabla para anon. Al 6-DIC-2026, Supabase registra la migración `20261206084641_enforce_branch_product_barcode_uniqueness`, correspondiente a PR #255 (`5b8e4294`). Se aplicó con autorización específica. El índice `products_branch_barcode_normalized_uidx` está presente y la verificación posterior confirmó cero grupos de códigos duplicados normalizados. La verificación estática no equivale a probar todas las combinaciones CRUD ni todos los flujos de la aplicación.
- **Security Advisor:** permanece la advertencia auth_leaked_password_protection porque la protección contra contraseñas filtradas está desactivada. No se cambió la configuración de Auth. La organización está en el plan Free y Supabase reserva esta protección para Pro o superior; no se puede habilitar en el plan actual. No se debe actualizar el plan ni generar costos sin decisión expresa.
- **Performance Advisor:** reportó 37 índices no usados. No se elimina ninguno basándose solo en esta métrica: la carga real todavía no es representativa.
- **Logs revisados:** no se encontraron errores de Auth, Edge Functions o PostgREST en la ventana inspeccionada. Los errores PostgreSQL observados correspondieron a consultas de auditoría inválidas y denegaciones esperadas de pruebas RLS/aislamiento, no a incidentes confirmados.
- **Aceptación E2E de navegador:** existen cuatro cuentas Auth de laboratorio independientes (Owner, Manager, Analyst y Employee) y el usuario confirmó su creación y primer uso en organización 7/sucursal 12. Falta conservar evidencia detallada de recorridos completos por rol y de las acciones operativas en la aplicación publicada. Las pruebas AppTest y las transacciones RLS no sustituyen esa aceptación.
- **Despliegue:** la aplicación pública es [Streamlit Community Cloud](https://panama-retail-intelligence.streamlit.app/). El usuario reportó que carga correctamente, pero no se ha confirmado el SHA exacto que sirve el despliegue. La infraestructura alternativa con Docker no está desplegada.
- **Correo:** el remitente actual de Resend sigue en modo de prueba/sandbox; la entrega de invitaciones y recuperación a destinatarios reales requiere dominio remitente verificado y pruebas de entregabilidad.
- **Backups y recuperación:** el 6-DIC-2026 se verificó un respaldo cifrado AES-256 y se restauraron localmente esquema y datos. La paridad de conteos de 28 tablas públicas y los controles de integridad/permisos quedaron comprobados. Sigue pendiente una recuperación en host independiente, la cobertura completa de componentes de plataforma y la definición de RPO/RTO. Supabase Free no ofrece backups automáticos diarios.
- **PRI Intelligence:** permanece pausado hasta configurar QWEN_API_KEY y QWEN_BASE_URL, y verificar las condiciones de tratamiento de datos de Cloudflare Workers AI.
- **Pronósticos:** siguen siendo experimentales y no están aprobados para decisiones comerciales. Requieren datos POS/ERP auténticos, cobertura histórica verificable, calendario/surtido/disponibilidad aprobados y evaluación temporal reproducible.
- **Importaciones CSV:** issue [#250](https://github.com/abnerballesteros7/panama-retail-intelligence/issues/250) permanece abierto hasta validar exportaciones auténticas de productos, ventas diarias, inventario, tickets POS y precios. El POS/ERP reportado para el entorno piloto es ICG FrontRetail 2022 junto con CSP Conectividad; su integración todavía no está validada y no se declara compatibilidad.
- **Infraestructura y costos:** no se ha desplegado una plataforma de contenedores alternativa ni se asume un proveedor de pago. La selección y financiación de infraestructura comercial se pospone hasta que exista presupuesto y se completen las puertas técnicas.

Este README describe el estado conocido y las validaciones realizadas; no constituye una certificación de que todas las funciones estén terminadas o listas para producción.

## 🌎 Visión

Construir desde Panamá una plataforma tecnológica competitiva que ayude al sector retail a aprovechar sus datos, fortalecer sus operaciones y tomar mejores decisiones.

---

<div align="center">

**Panama Retail Intelligence**

*Turning Retail Data Into Intelligence.*

Desarrollado en Panamá 🇵🇦

</div>


### Corrección de estado — cuentas de laboratorio, 3-DIC-2026

Las cuatro cuentas independientes de Owner, Manager, Analyst y Employee ya fueron creadas y utilizadas por el usuario en **Supermercados El Istmeño Test (organización 7, sucursal 12)**. Por tanto, no se debe volver a registrar la creación ni el primer login como pendientes. Las actualizaciones documentales quedaron fusionadas mediante [PR #181](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/181) y [PR #182](https://github.com/abnerballesteros7/panama-retail-intelligence/pull/182). Continúan pendientes la evidencia detallada de cada acción, las importaciones E2E, la confirmación del SHA desplegado y la validación con datos POS/ERP auténticos.
