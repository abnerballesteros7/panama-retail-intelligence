# Acceso compartido de PRI Demo Center

La ruta pública `?demo=1` solicita un único identificador y una única clave
compartidos. No utiliza Supabase Auth, no crea usuarios y no consulta datos de
organizaciones o clientes.

## Configuración en Streamlit Community Cloud

En la configuración de la aplicación que publica PRI Demo Center, agrega estos
valores en **Settings → Secrets**:

```toml
PRI_DEMO_EMAIL = "demo@pri.local"
PRI_DEMO_PASSWORD = "REEMPLAZAR_POR_UNA_CLAVE_LARGA_Y_UNICA"
```

- `PRI_DEMO_EMAIL` es opcional; si se omite, el identificador es
  `demo@pri.local`.
- `PRI_DEMO_PASSWORD` es obligatorio. Si no existe, el acceso falla cerrado
  y la demo no se muestra.
- Sustituye el valor de ejemplo por una contraseña aleatoria de al menos
  20 caracteres y guárdala en un gestor de contraseñas.
- Nunca agregues la contraseña real a Git, archivos del proyecto, capturas o
  mensajes públicos.
- Para rotar la clave, cambia el secreto en Streamlit. No hace falta modificar
  el código ni crear usuarios nuevos.

El acceso es compartido: cualquier persona que reciba esas credenciales podrá
entrar a la misma sesión de demostración. Cada navegador mantiene su propia
sesión de Streamlit. El cierre de sesión elimina la autorización de esa sesión.

## Límites de seguridad

Este mecanismo protege el acceso casual a la demostración, no reemplaza una
identidad individual ni ofrece auditoría por visitante. No debe usarse para
proteger información confidencial ni para conceder acceso a producción. La
Demo Center debe continuar usando datos sintéticos y almacenamiento separado.
