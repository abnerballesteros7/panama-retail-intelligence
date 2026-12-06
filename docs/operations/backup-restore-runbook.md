# PRI — procedimiento de respaldo y recuperación de Supabase

**Estado:** procedimiento documentado. El 6-DIC-2026 se ejecutó y validó una exportación cifrada y una restauración local; la evidencia detallada está en [backup-and-restore-validation-2026-12-06.md](../backup-and-restore-validation-2026-12-06.md). La recuperación externa integral y RPO/RTO siguen pendientes.
**Entorno actual:** Supabase Free, PostgreSQL 17.12.
**Regla de seguridad:** no ejecutar una restauración contra el proyecto de producción como prueba. La primera restauración debe hacerse en un proyecto aislado y autorizado.

## 1. Objetivo y alcance

Este procedimiento describe cómo generar una exportación lógica externa de la base de datos y cómo preparar una restauración de ensayo. No activa servicios de pago, no cambia la configuración de Supabase y no modifica datos del proyecto.

Una exportación lógica de PostgreSQL no equivale a una copia integral del proyecto Supabase. En particular, no debe asumirse que incluye objetos binarios de Storage, configuración de Auth, claves API, secretos, Edge Functions, ajustes de Realtime ni configuración del proyecto. Esos elementos requieren inventario y recuperación separados.

## 2. Responsables y autorización

Antes de generar una copia de datos de clientes:

1. Obtener autorización del responsable de la organización y confirmar la finalidad y retención.
2. Confirmar quién puede acceder al archivo y dónde se almacenará.
3. Utilizar una conexión de base de datos con privilegios suficientes, guardada en un gestor de secretos o variable de entorno temporal.
4. No pegar contraseñas, cadenas de conexión ni tokens en el repositorio, tickets, capturas o conversaciones.
5. No enviar archivos de respaldo a servicios externos no aprobados.

Una restauración sustituye o altera datos del destino. Requiere aprobación explícita del propietario del entorno de destino y una ventana de mantenimiento si el destino está en uso.

## 3. Preparación de la copia lógica

Requisitos:
- Supabase CLI compatible con la versión documentada.
- Docker disponible, ya que la CLI ejecuta herramientas de PostgreSQL en contenedor.
- Acceso de red al proyecto.
- Cadena de conexión obtenida desde **Supabase Dashboard → Connect**. Utilizar conexión directa si la red lo permite; en caso contrario, usar el Session Pooler recomendado por Supabase.

En PowerShell, solicitar la cadena sin escribirla como literal en el historial:

```powershell
$secure = Read-Host "Pega la cadena de conexión PostgreSQL" -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
  $env:PRI_DATABASE_URL = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
} finally {
  [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
}
```

En una sesión Bash, solicitarla de forma oculta:

```bash
read -rsp "Cadena de conexión PostgreSQL: " PRI_DATABASE_URL
export PRI_DATABASE_URL
echo
```

Crear una carpeta local protegida y ejecutar los tres dumps recomendados por Supabase:

```bash
mkdir -p backups/pri
supabase db dump --remote="$PRI_DATABASE_URL" -f backups/pri/roles.sql --role-only || { unset PRI_DATABASE_URL; exit 1; }
supabase db dump --remote="$PRI_DATABASE_URL" -f backups/pri/schema.sql || { unset PRI_DATABASE_URL; exit 1; }
supabase db dump --remote="$PRI_DATABASE_URL" -f backups/pri/data.sql --use-copy --data-only -x "storage.buckets_vectors" -x "storage.vector_indexes" || { unset PRI_DATABASE_URL; exit 1; }
test -s backups/pri/roles.sql && test -s backups/pri/schema.sql && test -s backups/pri/data.sql || { unset PRI_DATABASE_URL; exit 1; }
sha256sum backups/pri/roles.sql backups/pri/schema.sql backups/pri/data.sql
unset PRI_DATABASE_URL
```

En PowerShell, sustituir las continuaciones Bash por una sola línea por comando y usar `$env:PRI_DATABASE_URL`. Las exclusiones `storage.buckets_vectors` y `storage.vector_indexes` siguen la guía vigente de Supabase para el dump de datos:

```powershell
try {
  New-Item -ItemType Directory -Force backups/pri | Out-Null
  supabase db dump --remote="$env:PRI_DATABASE_URL" -f backups/pri/roles.sql --role-only
  if ($LASTEXITCODE -ne 0) { throw "Falló el dump de roles (código $LASTEXITCODE)" }
  supabase db dump --remote="$env:PRI_DATABASE_URL" -f backups/pri/schema.sql
  if ($LASTEXITCODE -ne 0) { throw "Falló el dump de esquema (código $LASTEXITCODE)" }
  supabase db dump --remote="$env:PRI_DATABASE_URL" -f backups/pri/data.sql --use-copy --data-only -x "storage.buckets_vectors" -x "storage.vector_indexes"
  if ($LASTEXITCODE -ne 0) { throw "Falló el dump de datos (código $LASTEXITCODE)" }
  Get-Item backups/pri/roles.sql, backups/pri/schema.sql, backups/pri/data.sql | Select-Object Name, Length
  Get-FileHash backups/pri/roles.sql, backups/pri/schema.sql, backups/pri/data.sql -Algorithm SHA256
} finally {
  Remove-Item Env:PRI_DATABASE_URL -ErrorAction SilentlyContinue
  $secure = $null
  [GC]::Collect()
}
```

La CLI excluye esquemas administrados por Supabase, como Auth y Storage, y esquemas de extensiones. Las exclusiones explícitas de las dos tablas vectoriales en el dump de datos siguen el procedimiento oficial vigente. El dump de esquema por defecto no incluye datos ni roles personalizados; por eso se generan archivos separados. Confirmar el alcance de la versión instalada de CLI antes de depender de estos archivos. En Supabase Free no hay backups automáticos diarios: la exportación manual externa es responsabilidad del operador.

## 4. Verificación y custodia

Después de cada ejecución:

- Confirmar que los tres archivos existen y no están vacíos. Los comandos de ejecución anteriores abortan si falla un dump y muestran tamaño/hash para detectar archivos ausentes o vacíos; un hash no demuestra por sí solo que el contenido sea restaurable.
- Confirmar en la salida `Target:` que el destino es el proyecto PRI esperado antes de aceptar los archivos. Si el destino no coincide exactamente, detenerse y no utilizar la copia.
- Registrar fecha UTC, versión de CLI, versión PostgreSQL, proyecto de origen (referencia, nunca contraseña), tamaño y SHA-256 de cada archivo.
- Guardar una copia cifrada fuera del equipo de trabajo, en una ubicación aprobada.
- Restringir permisos de lectura a responsables autorizados.
- Definir retención y eliminación segura.
- No considerar la existencia de archivos como prueba de restaurabilidad.

Comandos para obtener hashes:

```powershell
Get-FileHash backups/pri/roles.sql -Algorithm SHA256
Get-FileHash backups/pri/schema.sql -Algorithm SHA256
Get-FileHash backups/pri/data.sql -Algorithm SHA256
```

```bash
sha256sum backups/pri/roles.sql backups/pri/schema.sql backups/pri/data.sql
```

No subir `backups/` al repositorio. Mantenerla fuera de Git y de las imágenes Docker.

## 5. Ensayo de restauración — solo destino aislado

No ejecutar esta sección contra el proyecto productivo.

1. Obtener autorización para crear o utilizar un proyecto Supabase de ensayo.
2. Crear el proyecto de destino y anotar su referencia.
3. Comparar la versión de PostgreSQL y habilitar previamente las extensiones requeridas.
4. Revisar los SQL exportados y las instrucciones de privilegios predeterminados de Supabase para el proyecto de destino. La base destino puede conceder privilegios predeterminados más amplios que los del dump; revisar y, cuando corresponda, revocar privilegios predeterminados de tablas, funciones y secuencias para `anon` y `authenticated` antes de restaurar. No aplicar revocaciones o grants a ciegas: comparar primero con las políticas y grants esperados de PRI.
5. Restaurar roles, esquema y datos en el destino aislado siguiendo el procedimiento vigente de Supabase CLI/psql para la versión instalada.
6. Revisar errores y detenerse ante cualquier error de roles, propietarios, extensiones, funciones o permisos.
7. Verificar tablas, conteos, restricciones, índices, funciones, triggers, RLS, políticas y grants.
8. Reconfigurar por separado Auth, Storage, URLs de retorno, proveedores, secretos, Edge Functions, Realtime y demás ajustes que no formen parte del dump.
9. Ejecutar pruebas de login, aislamiento entre organizaciones, lectura/escritura autorizada e importaciones sintéticas.
10. Registrar duración, errores, datos recuperados y diferencias. La prueba solo se considera aprobada si los controles definidos se cumplen.

Una restauración lógica manual a otro proyecto no copia automáticamente la clave raíz de cifrado de Supabase; los secretos de Vault y columnas cifradas pueden requerir tratamiento adicional. No asumir que el dump contiene las cuentas Auth o los objetos de Storage.

## 6. Objetivos de recuperación que deben aprobarse

Antes de vender PRI con un compromiso de continuidad, acordar con el cliente:

- **RPO:** cantidad máxima de datos que se acepta perder.
- **RTO:** tiempo máximo aceptable para volver a operar.
- Frecuencia de exportación y retención.
- Ubicación secundaria y cifrado.
- Responsable de ejecutar y verificar las copias.
- Frecuencia de pruebas de restauración.
- Comunicación de incidentes y criterios para declarar recuperación.

No se asignan valores RPO/RTO en este documento porque todavía no han sido aprobados ni medidos.

## 7. Estado actual y pendientes

- [x] Procedimiento de exportación lógica documentado.
- [x] Límites de alcance de los dumps identificados.
- [x] Exportación lógica ejecutada y verificada el 6-DIC-2026.
- [x] Copia cifrada externa AES-256 creada y comprobada.
- [x] Restauración local de esquema y datos completada.
- [x] Conteos de las 28 tablas públicas comparados; controles RLS, grants, FKs, triggers, secuencias y funciones revisados.
- [ ] Restauración independiente en otro host/proyecto autorizado.
- [ ] Recuperación integral de componentes Supabase (Auth, Storage, secretos, Edge Functions y configuración) validada por separado.
- [ ] Objetivos RPO/RTO aprobados y medidos.
- [ ] Calendario recurrente de copias y pruebas de recuperación establecido.

**Estado de salida:** existe un punto de recuperación cifrado y una restauración local verificada. No es todavía una certificación de recuperación ante desastres integral ni una garantía de RPO/RTO. Consulta el informe enlazado arriba para conocer el alcance y las limitaciones.

## 8. Referencias oficiales

- [Supabase — Database Backups](https://supabase.com/docs/guides/platform/backups)
- [Supabase — Backup and Restore using the CLI](https://supabase.com/docs/guides/platform/migrating-within-supabase/backup-restore)
- [Supabase CLI — db dump](https://supabase.com/docs/reference/cli/supabase-db-dump)
