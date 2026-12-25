-- Roles mínimos de Supabase para las pruebas locales
CREATE ROLE anon NOLOGIN;
CREATE ROLE authenticated NOLOGIN;
CREATE ROLE service_role NOLOGIN BYPASSRLS;
CREATE ROLE supabase_admin NOLOGIN;

-- Esquema de autenticación simulado
CREATE SCHEMA auth;

CREATE TABLE auth.users (
    id uuid PRIMARY KEY,
    email text UNIQUE,
    raw_user_meta_data jsonb NOT NULL DEFAULT '{}'::jsonb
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

-- Simulación local de auth.jwt() para validar claims de rol en RPCs.
CREATE FUNCTION auth.jwt()
RETURNS jsonb
LANGUAGE sql
STABLE
AS $$
    SELECT COALESCE(
        NULLIF(current_setting('request.jwt.claims', true), '')::jsonb,
        '{}'::jsonb
    );
$$;

GRANT EXECUTE ON FUNCTION auth.jwt()
TO anon, authenticated, service_role;
GRANT SELECT ON auth.users TO authenticated, service_role;
-- El rol privilegiado simula la creación de cuentas Auth en las pruebas aisladas.
GRANT INSERT ON auth.users TO service_role;

-- Habilitar pgTAP para las pruebas automatizadas
CREATE EXTENSION IF NOT EXISTS pgtap;
