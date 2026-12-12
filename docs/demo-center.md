# PRI Demo Center

La ruta pública `?demo=1` usa cuentas de acceso individuales, cada una vinculada a un tenant sintético. No crea cliente Supabase ni consulta o modifica tablas de clientes.

## Streamlit Secrets

Configura una URL de conexión con el rol limitado `pri_demo_runtime`:

```toml
PRI_DEMO_DATABASE_URL = "postgresql://pri_demo_runtime:REDACTED@HOST/pri_demo_center?sslmode=require"

[PRI_DEMO_ACCOUNTS."demo@empresa.com"]
password = "REEMPLAZAR_POR_UN_SECRETO_LARGO"
tenant_slug = "pri-demo-shared"
```

El ejemplo usa el tenant sintético compartido solo para pruebas internas. Para cada prospecto se debe crear un tenant independiente y asignarle un `tenant_slug` distinto. Nunca asignes dos prospectos al mismo tenant. Usa claves únicas y distintas por cuenta; no reutilices la contraseña de otro prospecto. No guardes contraseñas ni URLs completas en GitHub, documentos, logs o mensajes.

## Almacenamiento Neon

Se provisionó un proyecto Neon separado llamado `PRI Demo Center`, PostgreSQL 17, base `pri_demo_center`. Contiene diez tablas tenant-scoped: `demo_tenants`, `demo_products`, `demo_inventory_movements`, `demo_sales`, `demo_sale_lines`, `demo_price_history`, `demo_imports`, `demo_import_errors`, `demo_lots` y `demo_lot_movements`.

Las tablas operativas tienen IDs `IDENTITY`. Las claves foráneas compuestas incluyen `tenant_id`, impidiendo relaciones entre registros de distintos tenants. El tenant inicial `pri-demo-shared` tiene cuatro productos sintéticos, cuatro movimientos iniciales y cuatro registros de precios.

Se creó el rol `pri_demo_runtime` con permisos `read_write` limitados a la base `pri_demo_center` y al esquema `public`; no es un rol administrador. La contraseña no se incluye en el repositorio.

## Estado de integración

- `src/demo_store_postgres.py` implementa operaciones tenant-scoped para productos, ventas, inventario, CSV, precios, reportes y FoodTrace.
- `src/demo_store.py` selecciona PostgreSQL cuando se configura `PRI_DEMO_DATABASE_URL`; requiere tenant autenticado y falla de forma cerrada si no hay almacenamiento persistente.
- `src/demo_auth.py` lee credenciales individuales desde `PRI_DEMO_ACCOUNTS` y guarda el tenant asociado en la sesión.
- SQLite se conserva solo para desarrollo local y pruebas cuando se define explícitamente `PRI_DEMO_DB_PATH`; no se usa como fallback público.

## Pendiente antes de compartir con prospectos

- Configurar `PRI_DEMO_DATABASE_URL` y cuentas/tenants individuales en Streamlit Secrets.
- Crear un tenant por prospecto antes de darle credenciales. El tenant inicial compartido no debe usarse para demostraciones simultáneas con clientes distintos.
- Ejecutar pruebas reproducibles en un entorno con PostgreSQL y verificar CSV → venta → inventario → reporte → indicadores.
- Verificar el despliegue y el aislamiento real entre dos tenants.
- Añadir administración demostrativa de sucursales, usuarios y roles, o retirar ese alcance de la presentación inicial.

## PRI AI Demo

PRI AI usa el adaptador Qwen registrado, modelo `@cf/qwen/qwen3.8-27b`, mediante `QWEN_API_KEY` y `QWEN_BASE_URL` en Streamlit Secrets. Solo recibe un snapshot acotado de los datos del tenant de demostración actual; no recibe credenciales, no consulta Supabase, no usa internet ni dispone de herramientas de escritura. La disponibilidad y cuota del proveedor pueden variar; no se promete uso ilimitado.
