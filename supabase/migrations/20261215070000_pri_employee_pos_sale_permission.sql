BEGIN;

INSERT INTO public.permissions (permission_key, description)
VALUES ('inventory.sale_post', 'Descontar existencias únicamente mediante el registro atómico de una venta POS')
ON CONFLICT (permission_key) DO NOTHING;

-- Cashiers can post a sale, but cannot adjust stock manually or import inventory.
INSERT INTO public.role_permissions (role_id, permission_id)
SELECT r.id, p.id
FROM public.roles r
JOIN public.permissions p
  ON p.permission_key IN ('sales.create','inventory.sale_post')
WHERE r.is_system IS TRUE
  AND r.slug IN ('owner','manager','employee')
ON CONFLICT DO NOTHING;

CREATE OR REPLACE FUNCTION private.grant_pos_sale_permissions_to_new_role()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
DECLARE
    v_sales_create bigint;
    v_inventory_sale_post bigint;
BEGIN
    IF NEW.is_system IS TRUE AND NEW.slug IN ('owner','manager','employee') THEN
        SELECT id INTO v_sales_create FROM public.permissions WHERE permission_key='sales.create';
        SELECT id INTO v_inventory_sale_post FROM public.permissions WHERE permission_key='inventory.sale_post';
        INSERT INTO public.role_permissions (role_id,permission_id)
        VALUES (NEW.id,v_sales_create),(NEW.id,v_inventory_sale_post)
        ON CONFLICT DO NOTHING;
    END IF;
    RETURN NEW;
END;
$function$;

REVOKE ALL ON FUNCTION private.grant_pos_sale_permissions_to_new_role()
    FROM PUBLIC, anon, authenticated;

CREATE TRIGGER roles_default_pos_sale_permissions
AFTER INSERT ON public.roles
FOR EACH ROW
EXECUTE FUNCTION private.grant_pos_sale_permissions_to_new_role();

COMMIT;
