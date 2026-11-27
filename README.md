<div align="center">

# 🇵🇦 Panama Retail Intelligence

### Inteligencia comercial para el retail panameño

**PRI** es una plataforma SaaS en desarrollo para centralizar, analizar y convertir datos comerciales en información útil para la toma de decisiones.

[![Python](https://img.shields.io/badge/Python-3.x-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.67.0-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Supabase](https://img.shields.io/badge/Supabase-Backend-3FCF8E?logo=supabase&logoColor=white)](https://supabase.com/)
[![License](https://img.shields.io/badge/Estado-En%20desarrollo-orange)](#estado-del-proyecto)

</div>

---

## 📌 Sobre PRI

Panama Retail Intelligence nace con el objetivo de ofrecer a supermercados y empresas del sector retail en Panamá una plataforma para gestionar información operativa y comprender mejor el comportamiento de sus negocios.

La visión de PRI es evolucionar hacia un ecosistema de inteligencia empresarial con analítica avanzada, automatización e inteligencia artificial.

La plataforma se está construyendo como un servicio **multiempresa (multi-tenant)**: distintas organizaciones podrán trabajar en un mismo entorno manteniendo separados sus datos y accesos.

## 🎯 Objetivos

- Centralizar información de organizaciones, sucursales y operaciones.
- Facilitar el análisis de ventas, productos e inventario.
- Proporcionar indicadores para apoyar decisiones comerciales.
- Administrar usuarios, roles y permisos de forma controlada.
- Proteger la información de cada organización mediante controles de acceso.
- Incorporar progresivamente capacidades de analítica e inteligencia artificial.

## 🧩 Módulos y capacidades

### Centro de Control PRI

Área administrativa global reservada al **Super Admin** de la plataforma. Desde aquí se construyen y administran las capacidades centrales de PRI:

- Panel general de administración.
- Gestión de organizaciones.
- Gestión de supermercados y sucursales.
- Gestión centralizada de cuentas de usuario.
- Consulta y asignación de roles organizacionales.
- Bases para la administración de suscripciones, configuración e infraestructura.

> La gestión de cuentas de usuario de la plataforma corresponde exclusivamente al Super Admin. Los propietarios de organizaciones no crean, invitan ni administran cuentas de usuario desde PRI.

### Acceso y autenticación

- Inicio de sesión mediante Supabase Auth.
- Verificación de seguridad con Cloudflare Turnstile.
- Invitaciones de usuarios por correo electrónico.
- Configuración de contraseña al aceptar una invitación.
- Solicitud de enlace para restablecer una contraseña.
- Validación del perfil y del estado activo antes de permitir el acceso.

**Flujo de alta de usuarios:** el Super Admin registra al usuario desde el Centro de Control. Supabase envía un correo de invitación y la persona establece su contraseña mediante el enlace recibido. Si la cuenta ya existe y necesita configurar o recuperar su contraseña, puede utilizar la opción «¿Olvidaste tu contraseña?» en la pantalla de acceso.

### Organizaciones, sucursales y permisos

La arquitectura contempla organizaciones con una o varias sucursales y miembros con roles organizacionales.

Roles organizacionales previstos:

| Rol | Alcance |
|---|---|
| Owner | Propietario de la organización |
| Manager | Administración operativa |
| Analyst | Análisis de información |
| Employee | Operaciones asignadas |

Los permisos efectivos deben determinarse en el backend y en la base de datos; ocultar una opción en la interfaz no sustituye un control de autorización.

### Inteligencia comercial

La visión funcional incluye:

- Análisis de ventas e ingresos.
- Rendimiento por producto y departamento.
- Seguimiento de inventario.
- Historial de precios.
- Comparaciones entre períodos.
- Reportes e indicadores empresariales.

La disponibilidad de cada función depende de su estado de implementación y validación.

### PRI AI — visión futura

**PRI AI** será el componente de inteligencia artificial interno de la plataforma, orientado a apoyar al Super Admin en tareas como diagnóstico técnico, análisis del estado de PRI y automatización controlada.

PRI AI será independiente de las funciones de inteligencia empresarial que puedan ofrecerse a las organizaciones clientes. Su implementación se abordará después de consolidar y validar las capacidades centrales del Centro de Control.

## 🏗️ Arquitectura tecnológica

| Componente | Tecnología | Responsabilidad |
|---|---|---|
| Aplicación web | Python + Streamlit | Interfaz y experiencia de usuario |
| Base de datos | PostgreSQL (Supabase) | Datos operativos y relacionales |
| Autenticación | Supabase Auth | Identidad, sesiones e invitaciones |
| Autorización | PostgreSQL RLS + lógica de aplicación | Separación de datos y permisos |
| Verificación anti-bots | Cloudflare Turnstile | Protección del inicio de sesión |
| Repositorio | GitHub | Código fuente y control de versiones |
| Despliegue actual | Streamlit Community Cloud | Publicación de la aplicación |

### Enfoque multi-tenant y seguridad

PRI utiliza una arquitectura de base de datos compartida con separación lógica por organización y sucursal. El diseño contempla controles como:

- Identificación de organizaciones y sucursales.
- Relaciones entre usuarios, organizaciones y sucursales.
- Roles y permisos organizacionales.
- Row Level Security (RLS) en PostgreSQL.
- Uso de credenciales administrativas para operaciones privilegiadas.
- Validación de acceso en el backend.

La arquitectura y las políticas de seguridad continúan en desarrollo y deben superar pruebas de aislamiento entre organizaciones antes de considerarse listas para producción. La presencia de RLS no debe interpretarse, por sí sola, como certificación de seguridad.

## 📁 Estructura del repositorio

Estructura principal conocida del proyecto:

```text
panama-retail-intelligence/
├── src/
│   ├── auth.py
│   ├── login_view.py
│   ├── super_admin.py
│   ├── supabase_client.py
│   └── turnstile.py
├── dashboard.py
├── requirements.txt
└── README.md
```

Los módulos de `src/` separan responsabilidades de autenticación, interfaz de acceso, administración, conexión con Supabase y verificación de seguridad.

## ⚙️ Ejecución local

### 1. Requisitos

- Python 3.x compatible con las dependencias del proyecto.
- Git.
- Un proyecto de Supabase configurado.
- Claves de Cloudflare Turnstile para habilitar la verificación de acceso.

### 2. Clonar el repositorio

```bash
git clone https://github.com/abnerballesteros7/panama-retail-intelligence.git
cd panama-retail-intelligence
```

### 3. Crear un entorno virtual (recomendado)

Windows:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

Linux / macOS:

```bash
python -m venv .venv
source .venv/bin/activate
```

### 4. Instalar dependencias

```bash
pip install -r requirements.txt
```

Dependencias principales fijadas actualmente:

- `streamlit==1.67.0`
- `pandas==3.1.1`
- `supabase==2.34.1`

### 5. Configurar secretos

Crear el archivo `.streamlit/secrets.toml` en el entorno local. No subir este archivo al repositorio.

Ejemplo de estructura:

```toml
SUPABASE_URL = "https://TU-PROYECTO.supabase.co"
SUPABASE_KEY = "TU_CLAVE_PUBLICA_O_ANON"
SUPABASE_SERVICE_ROLE_KEY = "TU_SERVICE_ROLE_KEY"

APP_URL = "http://localhost:8501/"
TURNSTILE_SITE_KEY = "TU_TURNSTILE_SITE_KEY"
```

La clave `SUPABASE_SERVICE_ROLE_KEY` es altamente privilegiada: debe permanecer únicamente en los secretos del servidor y nunca exponerse en el navegador, repositorio o código entregado al usuario. En producción, configura las mismas variables en los secretos de Streamlit Community Cloud.

Para que las invitaciones y los enlaces de recuperación regresen correctamente a la aplicación, configura la URL de la aplicación y las URL permitidas de redirección en **Supabase → Authentication → URL Configuration**. La URL de producción actual es:

`https://panama-retail-intelligence.streamlit.app/`

Configura también las claves de Turnstile correspondientes al dominio utilizado.

### 6. Ejecutar

```bash
python -m streamlit run dashboard.py
```

La aplicación local estará disponible normalmente en `http://localhost:8501`.

## ☁️ Despliegue

El entorno publicado actualmente utiliza Streamlit Community Cloud y está conectado al repositorio de GitHub:

**Aplicación:** https://panama-retail-intelligence.streamlit.app/

Los cambios enviados a la rama principal pueden activar un nuevo despliegue. Las credenciales y demás secretos deben configurarse desde la administración de la aplicación, nunca dentro del código fuente.

## 🔐 Consideraciones de seguridad

- No guardar contraseñas ni claves privadas en GitHub.
- No compartir la clave `service_role` de Supabase.
- Mantener habilitadas y revisar las políticas RLS de las tablas que contienen datos de clientes.
- Validar en el servidor las operaciones privilegiadas y los permisos de cada usuario.
- Probar explícitamente que un usuario de una organización no pueda consultar ni modificar datos de otra.
- Revisar los registros de auditoría y los procedimientos de recuperación antes de operaciones sensibles.
- Utilizar datos de prueba mientras se completan las validaciones de seguridad.

## 🗺️ Estado del proyecto

**Estado general: desarrollo activo.**

PRI está evolucionando desde su prototipo de análisis comercial hacia una plataforma SaaS multiempresa. El Centro de Control, la autenticación, la administración de organizaciones y la gestión centralizada de usuarios forman parte del trabajo actual.

Antes de considerar el producto listo para clientes en producción, quedan tareas de validación y consolidación, entre ellas:

- Completar y verificar el flujo de invitaciones y recuperación de contraseñas.
- Finalizar las pruebas de aislamiento multiempresa y RLS.
- Completar las funciones del Centro de Control, incluidas suscripciones y auditoría global.
- Desarrollar y validar los dashboards de los roles organizacionales.
- Establecer pruebas, monitoreo, copias de seguridad y procedimientos de recuperación.

Este README describe el estado y la dirección del proyecto; no constituye una certificación de que todas las funciones estén terminadas o listas para producción.

## 🌎 Visión

Construir desde Panamá una plataforma tecnológica competitiva que ayude al sector retail a aprovechar sus datos, fortalecer sus operaciones y tomar mejores decisiones.

---

<div align="center">

**Panama Retail Intelligence**

*Turning Retail Data Into Intelligence.*

Desarrollado en Panamá 🇵🇦

</div>
