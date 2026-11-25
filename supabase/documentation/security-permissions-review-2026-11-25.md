# PRI — Revisión de permisos SQL

**Fecha:** 25 de noviembre de 2026  
**Proyecto:** Panama Retail Intelligence (PRI)  
**Plataforma:** Supabase / PostgreSQL  
**Estado:** Revisión de privilegios SQL completada

---

## 1. Objetivo

Revisar los privilegios SQL de las 16 tablas principales de PRI para aplicar el principio de mínimo privilegio.

Se verificaron tres roles de PostgreSQL:

- `anon`: solicitudes sin autenticación.
- `authenticated`: usuarios que iniciaron sesión.
- `service_role`: procesos privilegiados del servidor.

## 2. Resultados de la revisión

| N.º | Tabla | anon | authenticated |
|---:|---|---|---|
| 1 | profiles | Sin permisos | SELECT, UPDATE, DELETE |
| 2 | organizations | Sin permisos | CRUD |
| 3 | organization_members | Sin permisos | CRUD |
| 4 | user_supermarket_access | Sin permisos | CRUD |
| 5 | roles | Sin permisos | CRUD |
| 6 | permissions | Sin permisos | SELECT |
| 7 | role_permissions | Sin permisos | SELECT, INSERT, DELETE |
| 8 | Supermarkets | Sin permisos | CRUD |
| 9 | products | Sin permisos | CRUD |
| 10 | sales | Sin permisos | CRUD |
| 11 | sale_items | Sin permisos | CRUD |
| 12 | daily_sales | Sin permisos | CRUD |
| 13 | inventory | Sin permisos | CRUD |
| 14 | price_history | Sin permisos | CRUD |
| 15 | csv_imports | Sin permisos | SELECT, INSERT, UPDATE |
| 16 | audit_logs | Sin permisos | SELECT |

**Nota:** CRUD significa SELECT, INSERT, UPDATE y DELETE.

En todas las tablas se verificó que `authenticated` no tuviera TRUNCATE.

`service_role` conservó sus privilegios completos en las 16 tablas.

## 3. Correcciones realizadas

Durante la revisión se identificaron y corrigieron privilegios excesivos.

Las correcciones incluyeron:

- Retirar privilegios innecesarios de `anon`.
- Limitar los privilegios de `authenticated` según la función de cada tabla.
- Restringir DELETE en `csv_imports`.
- Restringir las operaciones de escritura directa en `audit_logs`.
- Limitar las operaciones de `role_permissions` a SELECT, INSERT y DELETE.
- Retirar TRUNCATE de los permisos de `authenticated`.

## 4. Criterios de seguridad

### anon
No tiene privilegios directos sobre las 16 tablas revisadas.

### authenticated
Tiene únicamente los privilegios SQL definidos para cada tabla.

Estos privilegios no representan acceso irrestricto a los registros.

### service_role
Conserva privilegios administrativos para los procesos autorizados del servidor.

Su clave secreta nunca debe exponerse en el frontend, Streamlit ni repositorios públicos.

## 5. Relación entre privilegios SQL y RLS

PRI utiliza dos capas complementarias de seguridad:

**Privilegios SQL:** determinan qué operaciones puede intentar ejecutar un rol sobre una tabla.

**Row Level Security (RLS):** determina qué registros puede consultar o modificar un usuario según las políticas configuradas.

Los privilegios SQL por sí solos no garantizan el aislamiento entre organizaciones.

## 6. Estado de validación

- [x] Revisión de 16 tablas.
- [x] Verificación de privilegios efectivos mediante `has_table_privilege()`.
- [x] Corrección de privilegios excesivos identificados.
- [x] Verificación de los permisos después de las correcciones.
- [ ] Auditoría funcional de todas las políticas RLS.
- [ ] Pruebas de aislamiento entre organizaciones.
- [ ] Pruebas funcionales con Owner, Manager, Analyst y Employee.
- [ ] Validación integral de seguridad antes del piloto.

## 7. Conclusión

La revisión de privilegios SQL de las 16 tablas se completó el 25 de noviembre de 2026.

Los resultados obtenidos coinciden con los privilegios definidos para cada tabla.

Esta etapa constituye una parte de la seguridad de la arquitectura multi-organización de Panama Retail Intelligence.

**Importante:** la finalización de esta revisión no equivale a una certificación de seguridad ni demuestra por sí sola que el aislamiento multi-tenant funciona correctamente. Esas validaciones permanecen pendientes.

---

**Panama Retail Intelligence (PRI)**  
*Arquitectura SaaS multi-organización para inteligencia comercial y análisis de supermercados.*
