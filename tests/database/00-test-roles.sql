-- Roles mínimos de Supabase para las pruebas locales
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN BYPASSRLS;
CREATE ROLE supabase_admin NOLOGIN;

-- Esquema de autenticación simulado
CREATE SCHEMA auth;

CREATE TABLE auth.users (
    id uuid PRIMARY KEY,
    email text UNIQUE
);

-- Simulación local de auth.uid()
CREATE FUNCTION auth.uid()
RETURNS uuid
LANGUAGE sql
STABLE
AS $$
    SELECT nullif(
        current_setting('request.jwt.claim.sub', true),
        ''
    )::uuid;
$$;

GRANT USAGE ON SCHEMA auth TO anon, authenticated, service_role;
GRANT EXECUTE ON FUNCTION auth.uid()
TO anon, authenticated, service_role;

-- Simulación local de auth.role() para probar RPCs restringidas a service_role.
CREATE FUNCTION auth.role()
RETURNS text
LANGUAGE sql
STABLE
AS $$
    SELECT nullif(
        current_setting('request.jwt.claim.role', true),
        ''
    );
$$;

GRANT EXECUTE ON FUNCTION auth.role()
TO anon, authenticated, service_role;
GRANT SELECT ON auth.users TO authenticated, service_role;
-- El rol privilegiado simula la creación de cuentas Auth en las pruebas aisladas.
GRANT INSERT ON auth.users TO service_role;

-- Habilitar pgTAP para las pruebas automatizadas
CREATE EXTENSION IF NOT EXISTS pgtap;
