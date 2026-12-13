# PRI Web

Nueva interfaz web de Panama Retail Intelligence, separada de la aplicación Streamlit existente.

## Estado

Esta carpeta contiene la base de la nueva aplicación: React + TypeScript + Vite, diseño responsive PRI e inicio de sesión con Supabase Auth. La pantalla valida el perfil activo en `profiles` usando la sesión del usuario y el cliente público de Supabase.

**Todavía no es el reemplazo funcional de Streamlit.** Los módulos operativos, la resolución completa de membresías/organizaciones/sucursales, la matriz de permisos y las operaciones de negocio deben migrarse y probarse antes de habilitar clientes.

## Desarrollo local

1. Instala Node.js LTS.
2. Copia `.env.example` a `.env.local`.
3. Completa `VITE_SUPABASE_URL` y `VITE_SUPABASE_ANON_KEY` con los valores públicos del proyecto.
4. Desde esta carpeta ejecuta:

```bash
npm install
npm run dev
```

Para validar el build:

```bash
npm run build
```

## Seguridad

- Solo se permite la clave publicable/anon de Supabase en variables `VITE_*`.
- **Nunca** colocar `SUPABASE_SERVICE_ROLE_KEY` ni secretos privados en el frontend.
- Las consultas del navegador deben quedar sujetas a RLS.
- No se deben mostrar cifras de negocio hasta conectar consultas autorizadas; los valores vacíos se muestran como guiones.
- El acceso a un perfil activo no sustituye la validación de membresía, sucursal y permisos. Esa capa debe completarse antes de habilitar operaciones.

## Despliegue

La aplicación está preparada para generar archivos estáticos con `npm run build` en `web/dist`. Todavía no se ha conectado a Cloudflare ni se ha desplegado.
