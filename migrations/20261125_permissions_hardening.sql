-- ============================================================
-- PANAMA RETAIL INTELLIGENCE (PRI)
-- HISTORIAL DE REVISIÓN Y ENDURECIMIENTO DE PERMISOS SQL
-- Fecha: 2026-11-25
-- Proyecto Supabase: PRI
-- Estado: Registro documental; NO ejecutar como migración.
-- ============================================================

-- OBJETIVO:
-- Documentar la revisión de privilegios efectivos de las
-- 16 tablas principales de PRI para los roles:
-- anon, authenticated y service_role.
--
-- Las consultas de verificación utilizadas fueron basadas en:
-- has_table_privilege()
--
-- ============================================================
-- RESULTADO FINAL VERIFICADO
-- ============================================================

-- 1. profiles
-- anon: sin privilegios
-- authenticated: SELECT, UPDATE, DELETE
-- service_role: privilegios completos

-- 2. organizations
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, UPDATE, DELETE
-- service_role: privilegios completos

-- 3. organization_members
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, UPDATE, DELETE
-- service_role: privilegios completos

-- 4. user_supermarket_access
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, UPDATE, DELETE
-- service_role: privilegios completos

-- 5. roles
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, UPDATE, DELETE
-- service_role: privilegios completos

-- 6. permissions
-- anon: sin privilegios
-- authenticated: SELECT
-- service_role: privilegios completos

-- 7. role_permissions
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, DELETE
-- service_role: privilegios completos

-- 8. public."Supermarkets"
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, UPDATE, DELETE
-- service_role: privilegios completos

-- 9. products
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, UPDATE, DELETE
-- service_role: privilegios completos

-- 10. sales
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, UPDATE, DELETE
-- service_role: privilegios completos

-- 11. sale_items
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, UPDATE, DELETE
-- service_role: privilegios completos

-- 12. daily_sales
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, UPDATE, DELETE
-- service_role: privilegios completos

-- 13. inventory
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, UPDATE, DELETE
-- service_role: privilegios completos

-- 14. price_history
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, UPDATE, DELETE
-- service_role: privilegios completos

-- 15. csv_imports
-- anon: sin privilegios
-- authenticated: SELECT, INSERT, UPDATE
-- service_role: privilegios completos

-- 16. audit_logs
-- anon: sin privilegios
-- authenticated: SELECT
-- service_role: privilegios completos

-- ============================================================
-- CORRECCIONES DOCUMENTADAS
-- ============================================================

-- role_permissions:
-- Se revocaron todos los privilegios de anon y authenticated.
-- Se concedieron SELECT, INSERT y DELETE a authenticated.

-- public."Supermarkets":
-- Se revocaron todos los privilegios de anon y authenticated.
-- Se concedieron SELECT, INSERT, UPDATE y DELETE a authenticated.

-- csv_imports:
-- Se revocó DELETE a authenticated.

-- audit_logs:
-- Se revocaron todos los privilegios de anon y authenticated.
-- Se concedió únicamente SELECT a authenticated.

-- ============================================================
-- NOTAS DE SEGURIDAD
-- ============================================================

-- 1. TRUNCATE no está concedido a authenticated en las 16 tablas.
-- 2. Los privilegios de service_role se conservaron.
-- 3. RLS constituye una capa independiente de autorización.
-- 4. La revisión de privilegios no sustituye pruebas funcionales.
-- 5. Falta validar aislamiento entre organizaciones.
--
-- FIN DEL REGISTRO
-- ============================================================
