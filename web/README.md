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


## Cloudflare Workers deployment

This app is configured as a Vite-built React single-page application served with Cloudflare Workers Static Assets. Client-side navigation falls back to `index.html`.

1. Set `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, and `VITE_TURNSTILE_SITE_KEY` in the deployment environment. These are public client settings; never put a Supabase service-role key or Turnstile secret in Vite variables.
2. From this directory, authenticate Wrangler with the Cloudflare account that owns the target Worker: `npx wrangler login`.
3. Build and preview the Worker locally with `npm run cf:dev`.
4. Deploy with `npm run cf:deploy`. This publishes the current app to the Worker named `pri-web-app` and its `workers.dev` address. Custom domains are configured separately in Cloudflare after the deployment is reviewed.

The current web application is still under migration. A successful static deployment does not mean every PRI module or workflow is complete. Keep the existing Streamlit app available until the web replacement has passed authentication, authorization, data-isolation, and workflow tests.
