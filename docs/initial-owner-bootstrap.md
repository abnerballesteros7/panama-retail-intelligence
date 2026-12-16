# Provisión inicial del primer Owner

El primer Owner de un tenant independiente se crea mediante un comando de operador, nunca mediante una pantalla pública ni un endpoint sin autenticar. El comando usa la clave service-role exclusivamente en un terminal de confianza.

## Requisitos

- Acceso autorizado al proyecto Supabase del tenant.
- La organización debe existir y estar activa, y tener exactamente un rol owner.
- Configurar SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY y APP_URL como variables de entorno del terminal. No guardar la clave en Git ni compartirla.
- En Supabase Auth, permitir APP_URL en Authentication → URL Configuration → Redirect URLs.
- Probar SMTP antes de enviar invitaciones.

## Ejecución en PowerShell

    $env:SUPABASE_URL = "https://<project-ref>.supabase.co"
    $env:SUPABASE_SERVICE_ROLE_KEY = "<secret-service-role-key>"
    $env:APP_URL = "https://<tenant-app>.streamlit.app"
    $env:PRI_BOOTSTRAP_CONFIRM = "YES"

    python scripts/bootstrap_first_owner.py --organization-slug "lacteos-rafa" --owner-name "<nombre del Owner>" --owner-email "<correo del Owner>" --confirm

El proceso se niega a continuar si ya existe un Owner activo, si el usuario ya tiene perfil/membresía, si el correo corresponde a una identidad Auth sin confirmar, o si faltan los datos/configuración. Si el correo ya corresponde a un usuario Auth confirmado y aún no tiene perfil/membresía, reutiliza esa identidad y no envía otra invitación. Si no existe, envía una invitación y crea el perfil/membresía Owner.

Las escrituras parciales se revierten. Si la reversión falla, el comando informa que requiere conciliación manual. Nunca elimina una identidad Auth preexistente. No crea Super Admin ni asigna sucursales al Owner inicial.

## Después

El Owner puede administrar usuarios operativos de su propia organización desde PRI. La creación de otros Owners y Super Admins continúa reservada al flujo de plataforma. Para una identidad Auth preexistente, el usuario inicia sesión con su contraseña actual; si no la conoce, debe usar el flujo normal de recuperación después de confirmar que SMTP funciona.

Este comando es de un solo uso por organización.
