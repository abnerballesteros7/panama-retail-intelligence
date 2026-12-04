-- Local PostgreSQL test double for Supabase Vault. Never used in production.
CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;
CREATE SCHEMA IF NOT EXISTS vault;

CREATE TABLE IF NOT EXISTS vault.secrets (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name text UNIQUE NOT NULL,
    secret text NOT NULL,
    description text
);

CREATE OR REPLACE VIEW vault.decrypted_secrets AS
SELECT id, name, secret AS decrypted_secret, description
FROM vault.secrets;

CREATE OR REPLACE FUNCTION vault.create_secret(
    p_secret text,
    p_name text DEFAULT NULL,
    p_description text DEFAULT NULL
)
RETURNS uuid
LANGUAGE plpgsql
AS $function$
DECLARE
    v_id uuid;
BEGIN
    INSERT INTO vault.secrets(name, secret, description)
    VALUES (p_name, p_secret, p_description)
    RETURNING id INTO v_id;
    RETURN v_id;
END;
$function$;
