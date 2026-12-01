--
-- PostgreSQL database dump
--

\restrict LaSTW0vVdZIOtweQn6hQmbe6glUXIemubqnU3sd8Cy5gSS3LxOA7EQ9aifauHjY

-- Dumped from database version 17.12
-- Dumped by pg_dump version 18.6 (Ubuntu 18.6-0ubuntu0.26.04.1)

SET statement_timeout = 0;
SET lock_timeout = 0;
SET idle_in_transaction_session_timeout = 0;
SET transaction_timeout = 0;
SET client_encoding = 'UTF8';
SET standard_conforming_strings = on;
SELECT pg_catalog.set_config('search_path', '', false);
SET check_function_bodies = false;
SET xmloption = content;
SET client_min_messages = warning;
SET row_security = off;

--
-- Name: private; Type: SCHEMA; Schema: -; Owner: -
--

CREATE SCHEMA private;


--
-- Name: public; Type: SCHEMA; Schema: -; Owner: -
--



--
-- Name: SCHEMA public; Type: COMMENT; Schema: -; Owner: -
--

COMMENT ON SCHEMA public IS 'standard public schema';


--
-- Name: audit_user_access_request(); Type: FUNCTION; Schema: private; Owner: -
--

CREATE FUNCTION private.audit_user_access_request() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO ''
    AS $$
DECLARE
    v_old jsonb := NULL;
    v_new jsonb := NULL;
    v_actor uuid;
    v_branch_id bigint;
    v_record_id text;
    v_action text := TG_OP;
BEGIN
    IF TG_OP = 'INSERT' THEN
        v_new := to_jsonb(NEW);
        v_actor := NEW.requested_by;
        v_branch_id := NEW.branch_id;
        v_record_id := NEW.id::text;
    ELSIF TG_OP = 'UPDATE' THEN
        v_old := to_jsonb(OLD);
        v_new := to_jsonb(NEW);
        v_actor := COALESCE(NEW.reviewed_by, NEW.requested_by);
        v_branch_id := NEW.branch_id;
        v_record_id := NEW.id::text;
    ELSE
        v_old := to_jsonb(OLD);
        v_actor := OLD.requested_by;
        v_branch_id := OLD.branch_id;
        v_record_id := OLD.id::text;
    END IF;

    INSERT INTO public.audit_logs (
        supermarket_id, user_id, action, table_name, record_id,
        old_values, new_values
    )
    VALUES (
        v_branch_id,
        v_actor,
        v_action,
        TG_TABLE_NAME,
        v_record_id,
        v_old,
        v_new
    );

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;


--
-- Name: can_access_supermarket(bigint); Type: FUNCTION; Schema: private; Owner: -
--

CREATE FUNCTION private.can_access_supermarket(p_supermarket_id bigint) RETURNS boolean
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path TO ''
    AS $$
    SELECT
        private.is_super_admin()
        OR EXISTS (
            SELECT 1
            FROM public.profiles p
            JOIN public.organization_members om
              ON om.user_id = p.id
            JOIN public.roles r
              ON r.id = om.role_id
             AND r.organization_id = om.organization_id
            JOIN public.organizations o
              ON o.id = om.organization_id
            JOIN public."Supermarkets" s
              ON s.organization_id = o.id
            WHERE p.id = (SELECT auth.uid())
              AND p.is_active IS TRUE
              AND om.is_active IS TRUE
              AND o.is_active IS TRUE
              AND s.is_active IS TRUE
              AND s.id = p_supermarket_id
              AND (
                    r.slug = 'owner'
                    OR EXISTS (
                        SELECT 1
                        FROM public.user_supermarket_access usa
                        WHERE usa.user_id = p.id
                          AND usa.supermarket_id = s.id
                          AND usa.is_active IS TRUE
                    )
              )
        );
$$;


--
-- Name: can_manage_org(bigint); Type: FUNCTION; Schema: private; Owner: -
--

CREATE FUNCTION private.can_manage_org(p_organization_id bigint) RETURNS boolean
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path TO ''
    AS $$
    SELECT
        private.is_super_admin()
        OR EXISTS (
            SELECT 1
            FROM public.profiles p
            JOIN public.organization_members om
              ON om.user_id = p.id
            JOIN public.roles r
              ON r.id = om.role_id
             AND r.organization_id = om.organization_id
            JOIN public.organizations o
              ON o.id = om.organization_id
            WHERE p.id = (SELECT auth.uid())
              AND p.is_active IS TRUE
              AND om.organization_id = p_organization_id
              AND om.is_active IS TRUE
              AND r.slug = 'owner'
              AND o.is_active IS TRUE
        );
$$;


--
-- Name: current_user_role(); Type: FUNCTION; Schema: private; Owner: -
--

CREATE FUNCTION private.current_user_role() RETURNS text
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path TO ''
    AS $$
    SELECT p.role
    FROM public.profiles p
    WHERE p.id = (SELECT auth.uid())
      AND p.is_active = TRUE
    LIMIT 1;
$$;


--
-- Name: current_user_supermarket_id(); Type: FUNCTION; Schema: private; Owner: -
--

CREATE FUNCTION private.current_user_supermarket_id() RETURNS bigint
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path TO ''
    AS $$
    SELECT p.supermarket_id
    FROM public.profiles p
    WHERE p.id = (SELECT auth.uid())
      AND p.is_active = TRUE
      AND p.role <> 'super_admin'
    LIMIT 1;
$$;


--
-- Name: has_org_permission(bigint, text); Type: FUNCTION; Schema: private; Owner: -
--

CREATE FUNCTION private.has_org_permission(p_organization_id bigint, p_permission text) RETURNS boolean
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path TO ''
    AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.profiles p
        JOIN public.organization_members om
          ON om.user_id = p.id
        JOIN public.roles r
          ON r.id = om.role_id
         AND r.organization_id = om.organization_id
        JOIN public.organizations o
          ON o.id = om.organization_id
        JOIN public.role_permissions rp
          ON rp.role_id = r.id
        JOIN public.permissions perm
          ON perm.id = rp.permission_id
        WHERE p.id = (SELECT auth.uid())
          AND p.is_active IS TRUE
          AND p.role = om.role
          AND om.organization_id = p_organization_id
          AND om.is_active IS TRUE
          AND o.is_active IS TRUE
          AND perm.permission_key = p_permission
    );
$$;


--
-- Name: has_permission(bigint, text); Type: FUNCTION; Schema: private; Owner: -
--

CREATE FUNCTION private.has_permission(p_supermarket_id bigint, p_permission text) RETURNS boolean
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path TO ''
    AS $$
    SELECT
        private.is_super_admin()
        OR EXISTS (
            SELECT 1
            FROM public.profiles p
            JOIN public.organization_members om
              ON om.user_id = p.id
            JOIN public.roles r
              ON r.id = om.role_id
             AND r.organization_id = om.organization_id
            JOIN public.organizations o
              ON o.id = om.organization_id
            JOIN public."Supermarkets" s
              ON s.organization_id = o.id
            WHERE p.id = (SELECT auth.uid())
              AND p.is_active IS TRUE
              AND om.is_active IS TRUE
              AND o.is_active IS TRUE
              AND s.is_active IS TRUE
              AND s.id = p_supermarket_id
              AND (
                    r.slug = 'owner'
                    OR EXISTS (
                        SELECT 1
                        FROM public.user_supermarket_access usa
                        WHERE usa.user_id = p.id
                          AND usa.supermarket_id = s.id
                          AND usa.is_active IS TRUE
                    )
              )
              AND EXISTS (
                    SELECT 1
                    FROM public.role_permissions rp
                    JOIN public.permissions perm
                      ON perm.id = rp.permission_id
                    WHERE rp.role_id = r.id
                      AND perm.permission_key = p_permission
              )
        );
$$;


--
-- Name: is_active_org_member(bigint); Type: FUNCTION; Schema: private; Owner: -
--

CREATE FUNCTION private.is_active_org_member(p_organization_id bigint) RETURNS boolean
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path TO ''
    AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.organization_members om
        JOIN public.profiles p
          ON p.id = om.user_id
        JOIN public.organizations o
          ON o.id = om.organization_id
        WHERE om.organization_id = p_organization_id
          AND om.user_id = (SELECT auth.uid())
          AND om.is_active IS TRUE
          AND p.is_active IS TRUE
          AND o.is_active IS TRUE
    );
$$;


--
-- Name: is_super_admin(); Type: FUNCTION; Schema: private; Owner: -
--

CREATE FUNCTION private.is_super_admin() RETURNS boolean
    LANGUAGE sql STABLE SECURITY DEFINER
    SET search_path TO ''
    AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.profiles p
        WHERE p.id = (SELECT auth.uid())
          AND p.role = 'super_admin'
          AND p.is_active = TRUE
    );
$$;


--
-- Name: validate_user_access_request(); Type: FUNCTION; Schema: private; Owner: -
--

CREATE FUNCTION private.validate_user_access_request() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO ''
    AS $$
BEGIN
    IF auth.uid() IS NULL THEN
        RAISE EXCEPTION 'An authenticated Owner is required to submit an access request.';
    END IF;

    NEW.requested_by := auth.uid();
    NEW.email := lower(btrim(NEW.email));
    NEW.full_name := btrim(NEW.full_name);
    NEW.status := 'pending';
    NEW.reviewed_by := NULL;
    NEW.reviewed_at := NULL;
    NEW.review_note := NULL;
    NEW.processed_auth_user_id := NULL;

    IF NOT private.has_org_permission(
        NEW.organization_id, 'organization.manage'
    ) THEN
        RAISE EXCEPTION 'You are not authorized to request access for this organization.';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public."Supermarkets" s
        WHERE s.id = NEW.branch_id
          AND s.organization_id = NEW.organization_id
          AND s.is_active IS TRUE
    ) THEN
        RAISE EXCEPTION 'The selected branch is not active in this organization.';
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM public.roles r
        WHERE r.id = NEW.requested_role_id
          AND r.organization_id = NEW.organization_id
          AND r.slug IN ('manager', 'analyst', 'employee')
    ) THEN
        RAISE EXCEPTION 'Only Manager, Analyst, or Employee roles may be requested.';
    END IF;

    RETURN NEW;
END;
$$;


--
-- Name: apply_inventory_movement(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.apply_inventory_movement() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $$
DECLARE
    v_stock numeric;
    v_new_stock numeric;
BEGIN
    IF current_setting('pri.inventory_movement_internal', true) = 'on' THEN
        RETURN NEW;
    END IF;

    -- The caller cannot spoof the actor or timestamp on a ledger row.
    NEW.created_by := auth.uid();
    NEW.created_at := now();

    PERFORM set_config('pri.inventory_movement_internal', 'on', true);

    INSERT INTO public.inventory (supermarket_id, product_id, stock_quantity, minimum_stock)
    VALUES (NEW.supermarket_id, NEW.product_id, 0, 0)
    ON CONFLICT (supermarket_id, product_id) DO NOTHING;

    SELECT i.stock_quantity
      INTO v_stock
      FROM public.inventory i
     WHERE i.supermarket_id = NEW.supermarket_id
       AND i.product_id = NEW.product_id
     FOR UPDATE;

    IF v_stock IS NULL THEN
        RAISE EXCEPTION 'Inventory row is not available for this product';
    END IF;

    v_new_stock := v_stock + NEW.quantity_delta;
    IF v_new_stock < 0 THEN
        RAISE EXCEPTION 'Inventory movement would result in negative stock';
    END IF;

    NEW.stock_before := v_stock;
    NEW.stock_after := v_new_stock;

    UPDATE public.inventory
       SET stock_quantity = v_new_stock,
           updated_at = now()
     WHERE supermarket_id = NEW.supermarket_id
       AND product_id = NEW.product_id;

    PERFORM set_config('pri.inventory_movement_internal', 'off', true);
    RETURN NEW;
EXCEPTION
    WHEN OTHERS THEN
        PERFORM set_config('pri.inventory_movement_internal', 'off', true);
        RAISE;
END;
$$;


--
-- Name: capture_inventory_stock_change(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.capture_inventory_stock_change() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $$
DECLARE
    v_before numeric;
    v_after numeric;
    v_delta numeric;
    v_type text;
    v_reason text;
BEGIN
    IF current_setting('pri.inventory_movement_internal', true) = 'on' THEN
        RETURN NULL;
    END IF;

    IF TG_OP = 'INSERT' THEN
        v_before := 0;
        v_after := NEW.stock_quantity;
        v_type := 'opening_balance';
        v_reason := 'Saldo inicial registrado automáticamente';
    ELSIF TG_OP = 'DELETE' THEN
        v_before := OLD.stock_quantity;
        v_after := 0;
        v_type := 'adjustment';
        v_reason := 'Registro de inventario eliminado; saldo cerrado automáticamente';
    ELSE
        v_before := OLD.stock_quantity;
        v_after := NEW.stock_quantity;
        v_type := 'adjustment';
        v_reason := 'Ajuste de existencia registrado automáticamente';
    END IF;

    v_delta := v_after - v_before;
    IF v_delta = 0 THEN
        RETURN NULL;
    END IF;

    PERFORM set_config('pri.inventory_movement_internal', 'on', true);
    INSERT INTO public.inventory_movements (
        supermarket_id, product_id, movement_type, quantity_delta,
        stock_before, stock_after, reason, created_by
    )
    VALUES (
        CASE WHEN TG_OP = 'DELETE' THEN OLD.supermarket_id ELSE NEW.supermarket_id END,
        CASE WHEN TG_OP = 'DELETE' THEN OLD.product_id ELSE NEW.product_id END,
        v_type, v_delta, v_before, v_after, v_reason, auth.uid()
    );
    PERFORM set_config('pri.inventory_movement_internal', 'off', true);
    RETURN NULL;
EXCEPTION
    WHEN OTHERS THEN
        PERFORM set_config('pri.inventory_movement_internal', 'off', true);
        RAISE;
END;
$$;


--
-- Name: create_pri_default_roles(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.create_pri_default_roles() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO ''
    AS $$
BEGIN
    INSERT INTO public.roles
        (organization_id, name, slug, description, is_system)
    VALUES
        (NEW.id, 'Owner', 'owner',
         'Administración completa de la organización', TRUE),
        (NEW.id, 'Manager', 'manager',
         'Administración de sucursales autorizadas', TRUE),
        (NEW.id, 'Analyst', 'analyst',
         'Consulta de datos e informes', TRUE),
        (NEW.id, 'Employee', 'employee',
         'Acceso operativo limitado', TRUE)
    ON CONFLICT (organization_id, slug) DO NOTHING;

    -- Manager: lectura y operaciones sobre sucursales.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'manager'
      AND p.permission_key IN (
        'products.read', 'products.create',
        'products.update', 'products.delete',
        'sales.read', 'sales.create',
        'sales.update', 'sales.delete',
        'inventory.read', 'inventory.update',
        'prices.read', 'prices.create', 'prices.update',
        'imports.read', 'imports.create',
        'reports.read'
      )
    ON CONFLICT DO NOTHING;

    -- Analyst: consulta e informes.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'analyst'
      AND p.permission_key IN (
        'products.read', 'sales.read',
        'inventory.read', 'prices.read',
        'imports.read', 'reports.read'
      )
    ON CONFLICT DO NOTHING;

    -- Employee: consulta operativa limitada.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'employee'
      AND p.permission_key IN (
        'products.read', 'sales.read', 'inventory.read'
      )
    ON CONFLICT DO NOTHING;

    -- Owner tiene todos los permisos.
    INSERT INTO public.role_permissions (role_id, permission_id)
    SELECT r.id, p.id
    FROM public.roles r
    CROSS JOIN public.permissions p
    WHERE r.organization_id = NEW.id
      AND r.slug = 'owner'
    ON CONFLICT DO NOTHING;

    RETURN NEW;
END;
$$;


--
-- Name: log_pri_audit(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.log_pri_audit() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO ''
    AS $$
DECLARE
    v_old JSONB := NULL;
    v_new JSONB := NULL;
    v_data JSONB;
    v_supermarket_id BIGINT;
    v_user_id UUID;
    v_record_id TEXT;
BEGIN
    v_user_id := auth.uid();

    IF TG_OP = 'INSERT' THEN
        v_new := to_jsonb(NEW);
        v_data := v_new;

    ELSIF TG_OP = 'UPDATE' THEN
        v_old := to_jsonb(OLD);
        v_new := to_jsonb(NEW);

        IF v_old IS NOT DISTINCT FROM v_new THEN
            RETURN NEW;
        END IF;

        v_data := v_new;

    ELSIF TG_OP = 'DELETE' THEN
        v_old := to_jsonb(OLD);
        v_data := v_old;
    END IF;

    v_record_id := v_data ->> 'id';

    v_supermarket_id :=
        NULLIF(v_data ->> 'supermarket_id', '')::BIGINT;

    INSERT INTO public.audit_logs (
        supermarket_id,
        user_id,
        action,
        table_name,
        record_id,
        old_values,
        new_values
    )
    VALUES (
        v_supermarket_id,
        v_user_id,
        TG_OP,
        TG_TABLE_NAME,
        v_record_id,
        v_old,
        v_new
    );

    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;

    RETURN NEW;
END;
$$;


--
-- Name: pri_import_sale_with_items(bigint, text, timestamp with time zone, text, jsonb); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.pri_import_sale_with_items(p_supermarket_id bigint, p_external_id text, p_sold_at timestamp with time zone, p_source text, p_items jsonb) RETURNS jsonb
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $$
DECLARE
    v_sale_id bigint;
    v_total numeric;
    v_item_count integer;
BEGIN
    IF auth.uid() IS NULL THEN
        RAISE EXCEPTION 'Authentication required' USING ERRCODE = '42501';
    END IF;
    IF NOT private.can_access_supermarket(p_supermarket_id)
       OR NOT private.has_permission(p_supermarket_id, 'sales.create') THEN
        RAISE EXCEPTION 'Not authorized to import sales for this branch' USING ERRCODE = '42501';
    END IF;
    IF p_external_id IS NULL OR length(btrim(p_external_id)) = 0 OR length(p_external_id) > 160 THEN
        RAISE EXCEPTION 'Invalid external ticket identifier' USING ERRCODE = '22023';
    END IF;
    IF p_sold_at IS NULL OR p_items IS NULL OR jsonb_typeof(p_items) <> 'array' THEN
        RAISE EXCEPTION 'A ticket requires a timestamp and an items array' USING ERRCODE = '22023';
    END IF;
    IF jsonb_array_length(p_items) = 0 THEN
        RAISE EXCEPTION 'A ticket requires at least one item' USING ERRCODE = '22023';
    END IF;

    SELECT count(*) INTO v_item_count
    FROM jsonb_to_recordset(p_items) AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric);
    IF v_item_count <> jsonb_array_length(p_items) OR EXISTS (
        SELECT 1
        FROM jsonb_to_recordset(p_items) AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        WHERE x.product_id IS NULL OR x.quantity IS NULL OR x.quantity <= 0
           OR x.unit_price IS NULL OR x.unit_price < 0
           OR coalesce(x.discount, 0) < 0
           OR coalesce(x.discount, 0) > x.quantity * x.unit_price
    ) THEN
        RAISE EXCEPTION 'Invalid ticket item values' USING ERRCODE = '22023';
    END IF;
    IF EXISTS (
        SELECT 1
        FROM jsonb_to_recordset(p_items) AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric)
        LEFT JOIN public.products p
          ON p.id = x.product_id AND p.supermarket_id = p_supermarket_id
        WHERE p.id IS NULL
    ) THEN
        RAISE EXCEPTION 'One or more products do not belong to this branch' USING ERRCODE = '23503';
    END IF;

    SELECT sum(x.quantity * x.unit_price - coalesce(x.discount, 0))
      INTO v_total
    FROM jsonb_to_recordset(p_items) AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric);

    INSERT INTO public.sales (supermarket_id, external_id, sold_at, total_amount, source)
    VALUES (p_supermarket_id, btrim(p_external_id), p_sold_at, v_total, coalesce(nullif(btrim(p_source), ''), 'csv'))
    ON CONFLICT (supermarket_id, external_id) WHERE external_id IS NOT NULL DO NOTHING
    RETURNING id INTO v_sale_id;

    IF v_sale_id IS NULL THEN
        RETURN jsonb_build_object('sale_id', 0, 'duplicate', true, 'items_inserted', 0);
    END IF;

    INSERT INTO public.sale_items (sale_id, product_id, quantity, unit_price, discount, supermarket_id)
    SELECT v_sale_id, x.product_id, x.quantity, x.unit_price, coalesce(x.discount, 0), p_supermarket_id
    FROM jsonb_to_recordset(p_items) AS x(product_id bigint, quantity numeric, unit_price numeric, discount numeric);

    RETURN jsonb_build_object('sale_id', v_sale_id, 'duplicate', false, 'items_inserted', v_item_count, 'total_amount', v_total);
END;
$$;


--
-- Name: FUNCTION pri_import_sale_with_items(p_supermarket_id bigint, p_external_id text, p_sold_at timestamp with time zone, p_source text, p_items jsonb); Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON FUNCTION public.pri_import_sale_with_items(p_supermarket_id bigint, p_external_id text, p_sold_at timestamp with time zone, p_source text, p_items jsonb) IS 'Atomically imports one POS ticket and its lines; enforces branch access, sales.create, product tenant ownership, and external ticket idempotency.';


--
-- Name: rls_auto_enable(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.rls_auto_enable() RETURNS event_trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO 'pg_catalog'
    AS $$
DECLARE
  cmd record;
  tbl name;
BEGIN
  FOR cmd IN
    SELECT *
    FROM pg_event_trigger_ddl_commands()
    WHERE command_tag IN ('CREATE TABLE', 'CREATE TABLE AS', 'SELECT INTO')
      AND object_type IN ('table','partitioned table')
  LOOP
     IF cmd.schema_name IS NOT NULL AND cmd.schema_name IN ('public') AND cmd.schema_name NOT IN ('pg_catalog','information_schema') AND cmd.schema_name NOT LIKE 'pg_toast%' AND cmd.schema_name NOT LIKE 'pg_temp%' THEN
      BEGIN
        SELECT c.relname INTO tbl FROM pg_catalog.pg_class c WHERE c.oid = cmd.objid;
        EXECUTE format('alter table if exists %I.%I enable row level security', cmd.schema_name, tbl);
        RAISE LOG 'rls_auto_enable: enabled RLS on %', cmd.object_identity;
      EXCEPTION
        WHEN OTHERS THEN
          RAISE LOG 'rls_auto_enable: failed to enable RLS on %', cmd.object_identity;
      END;
     ELSE
        RAISE LOG 'rls_auto_enable: skip % (either system schema or not in enforced list: %.)', cmd.object_identity, cmd.schema_name;
     END IF;
  END LOOP;
END;
$$;


--
-- Name: set_pri_ai_settings_updated_at(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.set_pri_ai_settings_updated_at() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $$
begin
    new.updated_at = now();
    return new;
end;
$$;


--
-- Name: sync_organization_member_role(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.sync_organization_member_role() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path TO ''
    AS $$
DECLARE
    v_role_slug text;
BEGIN
    SELECT r.slug
    INTO v_role_slug
    FROM public.roles r
    WHERE r.id = NEW.role_id
      AND r.organization_id = NEW.organization_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION
            'El rol indicado no existe dentro de esta organización.';
    END IF;

    NEW.role := v_role_slug;

    RETURN NEW;
END;
$$;


--
-- Name: validate_daily_sales_tenant(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.validate_daily_sales_tenant() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO ''
    AS $$
DECLARE
    v_product_supermarket BIGINT;
BEGIN
    SELECT supermarket_id
    INTO v_product_supermarket
    FROM public.products
    WHERE id = NEW.product_id;

    IF v_product_supermarket IS NULL THEN
        RAISE EXCEPTION 'Producto no encontrado';
    END IF;

    IF v_product_supermarket <> NEW.supermarket_id THEN
        RAISE EXCEPTION
            'El producto no pertenece a este supermercado';
    END IF;

    RETURN NEW;
END;
$$;


--
-- Name: validate_inventory_tenant(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.validate_inventory_tenant() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO ''
    AS $$
DECLARE
    v_product_supermarket BIGINT;
BEGIN
    SELECT supermarket_id
    INTO v_product_supermarket
    FROM public.products
    WHERE id = NEW.product_id;

    IF v_product_supermarket IS NULL THEN
        RAISE EXCEPTION 'Producto no encontrado';
    END IF;

    IF v_product_supermarket <> NEW.supermarket_id THEN
        RAISE EXCEPTION
            'El producto no pertenece a este supermercado';
    END IF;

    RETURN NEW;
END;
$$;


--
-- Name: validate_price_history_tenant(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.validate_price_history_tenant() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO ''
    AS $$
DECLARE
    v_product_supermarket BIGINT;
BEGIN
    SELECT supermarket_id
    INTO v_product_supermarket
    FROM public.products
    WHERE id = NEW.product_id;

    IF v_product_supermarket IS NULL THEN
        RAISE EXCEPTION 'Producto no encontrado';
    END IF;

    IF v_product_supermarket <> NEW.supermarket_id THEN
        RAISE EXCEPTION
            'El producto no pertenece a este supermercado';
    END IF;

    RETURN NEW;
END;
$$;


--
-- Name: validate_sale_item_tenant(); Type: FUNCTION; Schema: public; Owner: -
--

CREATE FUNCTION public.validate_sale_item_tenant() RETURNS trigger
    LANGUAGE plpgsql SECURITY DEFINER
    SET search_path TO ''
    AS $$
DECLARE
    v_sale_supermarket BIGINT;
    v_product_supermarket BIGINT;
BEGIN
    SELECT s.supermarket_id
    INTO v_sale_supermarket
    FROM public.sales s
    WHERE s.id = NEW.sale_id;

    SELECT p.supermarket_id
    INTO v_product_supermarket
    FROM public.products p
    WHERE p.id = NEW.product_id;

    IF v_sale_supermarket IS NULL
       OR v_product_supermarket IS NULL THEN
        RAISE EXCEPTION 'Venta o producto no encontrado';
    END IF;

    IF NEW.supermarket_id IS NULL
       OR NEW.supermarket_id <> v_sale_supermarket
       OR NEW.supermarket_id <> v_product_supermarket THEN
        RAISE EXCEPTION
            'La sucursal del artículo, la venta y el producto deben coincidir';
    END IF;

    RETURN NEW;
END;
$$;


SET default_tablespace = '';

SET default_table_access_method = heap;

--
-- Name: Supermarkets; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public."Supermarkets" (
    id bigint NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    name text,
    slug text,
    contact_email text,
    is_active boolean DEFAULT true,
    subscription_plan text DEFAULT 'free'::text,
    updated_at timestamp with time zone DEFAULT now(),
    organization_id bigint NOT NULL
);
ALTER TABLE ONLY public."Supermarkets" ALTER COLUMN id SET (pg_attver=167820704);
ALTER TABLE ONLY public."Supermarkets" ALTER COLUMN created_at SET (pg_attver=167837752);
ALTER TABLE ONLY public."Supermarkets" ALTER COLUMN name SET (pg_attver=167842056);
ALTER TABLE ONLY public."Supermarkets" ALTER COLUMN slug SET (pg_attver=167857664);
ALTER TABLE ONLY public."Supermarkets" ALTER COLUMN contact_email SET (pg_attver=167858456);
ALTER TABLE ONLY public."Supermarkets" ALTER COLUMN is_active SET (pg_attver=167859256);
ALTER TABLE ONLY public."Supermarkets" ALTER COLUMN subscription_plan SET (pg_attver=167861440);
ALTER TABLE ONLY public."Supermarkets" ALTER COLUMN updated_at SET (pg_attver=167868120);
ALTER TABLE ONLY public."Supermarkets" ALTER COLUMN organization_id SET (pg_attver=1879048280);


--
-- Name: TABLE "Supermarkets"; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public."Supermarkets" IS 'Tabla principal de supermercados registrados en Panama Retail Intelligence. Cada supermercado representa un cliente independiente dentro de la plataforma SaaS.';


--
-- Name: Supermarkets_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public."Supermarkets" ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public."Supermarkets_id_seq"
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: audit_logs; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.audit_logs (
    id bigint NOT NULL,
    supermarket_id bigint,
    user_id uuid,
    action text NOT NULL,
    table_name text NOT NULL,
    record_id text,
    old_values jsonb,
    new_values jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);
ALTER TABLE ONLY public.audit_logs ALTER COLUMN id SET (pg_attver=1258331680);
ALTER TABLE ONLY public.audit_logs ALTER COLUMN supermarket_id SET (pg_attver=1258331680);
ALTER TABLE ONLY public.audit_logs ALTER COLUMN user_id SET (pg_attver=1258331680);
ALTER TABLE ONLY public.audit_logs ALTER COLUMN action SET (pg_attver=1258331680);
ALTER TABLE ONLY public.audit_logs ALTER COLUMN table_name SET (pg_attver=1258331680);
ALTER TABLE ONLY public.audit_logs ALTER COLUMN record_id SET (pg_attver=1258331680);
ALTER TABLE ONLY public.audit_logs ALTER COLUMN old_values SET (pg_attver=1258331680);
ALTER TABLE ONLY public.audit_logs ALTER COLUMN new_values SET (pg_attver=1258331680);
ALTER TABLE ONLY public.audit_logs ALTER COLUMN created_at SET (pg_attver=1258331680);


--
-- Name: audit_logs_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.audit_logs ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.audit_logs_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: csv_imports; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.csv_imports (
    id bigint NOT NULL,
    supermarket_id bigint NOT NULL,
    uploaded_by uuid,
    file_name text NOT NULL,
    import_type text NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    rows_processed integer DEFAULT 0 NOT NULL,
    rows_failed integer DEFAULT 0 NOT NULL,
    error_details jsonb,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    file_hash text,
    CONSTRAINT csv_imports_file_hash_sha256_check CHECK (((file_hash IS NULL) OR (file_hash ~ '^[0-9a-f]{64}$'::text))),
    CONSTRAINT csv_imports_import_type_check CHECK ((import_type = ANY (ARRAY['products'::text, 'individual_sales'::text, 'daily_sales'::text, 'inventory'::text, 'prices'::text]))),
    CONSTRAINT csv_imports_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'processing'::text, 'completed'::text, 'failed'::text])))
);
ALTER TABLE ONLY public.csv_imports ALTER COLUMN id SET (pg_attver=1124392608);
ALTER TABLE ONLY public.csv_imports ALTER COLUMN supermarket_id SET (pg_attver=1124392608);
ALTER TABLE ONLY public.csv_imports ALTER COLUMN uploaded_by SET (pg_attver=1124392608);
ALTER TABLE ONLY public.csv_imports ALTER COLUMN file_name SET (pg_attver=1124392608);
ALTER TABLE ONLY public.csv_imports ALTER COLUMN import_type SET (pg_attver=1124392608);
ALTER TABLE ONLY public.csv_imports ALTER COLUMN status SET (pg_attver=1124392608);
ALTER TABLE ONLY public.csv_imports ALTER COLUMN rows_processed SET (pg_attver=1124392608);
ALTER TABLE ONLY public.csv_imports ALTER COLUMN rows_failed SET (pg_attver=1124392608);
ALTER TABLE ONLY public.csv_imports ALTER COLUMN error_details SET (pg_attver=1124392608);
ALTER TABLE ONLY public.csv_imports ALTER COLUMN created_at SET (pg_attver=1124392608);
ALTER TABLE ONLY public.csv_imports ALTER COLUMN file_hash SET (pg_attver=14025753560);


--
-- Name: COLUMN csv_imports.file_hash; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON COLUMN public.csv_imports.file_hash IS 'SHA-256 fingerprint of the exact uploaded file bytes; unique per branch and import type.';


--
-- Name: csv_imports_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.csv_imports ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.csv_imports_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: daily_sales; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.daily_sales (
    id bigint NOT NULL,
    supermarket_id bigint NOT NULL,
    product_id bigint NOT NULL,
    sale_date date NOT NULL,
    quantity_sold numeric(14,3) DEFAULT 0 NOT NULL,
    total_amount numeric(14,2) DEFAULT 0 NOT NULL,
    source text DEFAULT 'csv'::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT daily_sales_quantity_nonnegative CHECK ((quantity_sold >= (0)::numeric)),
    CONSTRAINT daily_sales_total_nonnegative CHECK ((total_amount >= (0)::numeric))
);
ALTER TABLE ONLY public.daily_sales ALTER COLUMN id SET (pg_attver=1124263480);
ALTER TABLE ONLY public.daily_sales ALTER COLUMN supermarket_id SET (pg_attver=1124263480);
ALTER TABLE ONLY public.daily_sales ALTER COLUMN product_id SET (pg_attver=1124263480);
ALTER TABLE ONLY public.daily_sales ALTER COLUMN sale_date SET (pg_attver=1124263480);
ALTER TABLE ONLY public.daily_sales ALTER COLUMN quantity_sold SET (pg_attver=1124263480);
ALTER TABLE ONLY public.daily_sales ALTER COLUMN total_amount SET (pg_attver=1124263480);
ALTER TABLE ONLY public.daily_sales ALTER COLUMN source SET (pg_attver=1124263480);
ALTER TABLE ONLY public.daily_sales ALTER COLUMN created_at SET (pg_attver=1124263480);


--
-- Name: daily_sales_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.daily_sales ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.daily_sales_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: inventory; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.inventory (
    id bigint NOT NULL,
    supermarket_id bigint NOT NULL,
    product_id bigint NOT NULL,
    stock_quantity numeric(14,3) DEFAULT 0 NOT NULL,
    minimum_stock numeric(14,3) DEFAULT 0 NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT inventory_minimum_stock_nonnegative CHECK ((minimum_stock >= (0)::numeric)),
    CONSTRAINT inventory_stock_nonnegative CHECK ((stock_quantity >= (0)::numeric))
);
ALTER TABLE ONLY public.inventory ALTER COLUMN id SET (pg_attver=1124317192);
ALTER TABLE ONLY public.inventory ALTER COLUMN supermarket_id SET (pg_attver=1124317192);
ALTER TABLE ONLY public.inventory ALTER COLUMN product_id SET (pg_attver=1124317192);
ALTER TABLE ONLY public.inventory ALTER COLUMN stock_quantity SET (pg_attver=1124317192);
ALTER TABLE ONLY public.inventory ALTER COLUMN minimum_stock SET (pg_attver=1124317192);
ALTER TABLE ONLY public.inventory ALTER COLUMN updated_at SET (pg_attver=1124317192);


--
-- Name: inventory_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.inventory ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.inventory_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: inventory_movements; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.inventory_movements (
    id bigint NOT NULL,
    supermarket_id bigint NOT NULL,
    product_id bigint NOT NULL,
    movement_type text NOT NULL,
    quantity_delta numeric NOT NULL,
    stock_before numeric DEFAULT 0 NOT NULL,
    stock_after numeric DEFAULT 0 NOT NULL,
    reason text NOT NULL,
    reference text,
    created_by uuid DEFAULT auth.uid(),
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT inventory_movements_balance_check CHECK ((stock_after = (stock_before + quantity_delta))),
    CONSTRAINT inventory_movements_movement_type_check CHECK ((movement_type = ANY (ARRAY['entry'::text, 'exit'::text, 'adjustment'::text, 'opening_balance'::text]))),
    CONSTRAINT inventory_movements_quantity_delta_check CHECK ((quantity_delta <> (0)::numeric)),
    CONSTRAINT inventory_movements_reason_check CHECK (((length(btrim(reason)) >= 3) AND (length(btrim(reason)) <= 500))),
    CONSTRAINT inventory_movements_stock_after_check CHECK ((stock_after >= (0)::numeric)),
    CONSTRAINT inventory_movements_stock_before_check CHECK ((stock_before >= (0)::numeric)),
    CONSTRAINT inventory_movements_type_delta_check CHECK ((((movement_type = ANY (ARRAY['entry'::text, 'opening_balance'::text])) AND (quantity_delta > (0)::numeric)) OR ((movement_type = 'exit'::text) AND (quantity_delta < (0)::numeric)) OR ((movement_type = 'adjustment'::text) AND (quantity_delta <> (0)::numeric))))
);
ALTER TABLE ONLY public.inventory_movements ALTER COLUMN id SET (pg_attver=14294226936);
ALTER TABLE ONLY public.inventory_movements ALTER COLUMN supermarket_id SET (pg_attver=14294226936);
ALTER TABLE ONLY public.inventory_movements ALTER COLUMN product_id SET (pg_attver=14294226936);
ALTER TABLE ONLY public.inventory_movements ALTER COLUMN movement_type SET (pg_attver=14294226936);
ALTER TABLE ONLY public.inventory_movements ALTER COLUMN quantity_delta SET (pg_attver=14294226936);
ALTER TABLE ONLY public.inventory_movements ALTER COLUMN stock_before SET (pg_attver=14294226936);
ALTER TABLE ONLY public.inventory_movements ALTER COLUMN stock_after SET (pg_attver=14294226936);
ALTER TABLE ONLY public.inventory_movements ALTER COLUMN reason SET (pg_attver=14294226936);
ALTER TABLE ONLY public.inventory_movements ALTER COLUMN reference SET (pg_attver=14294226936);
ALTER TABLE ONLY public.inventory_movements ALTER COLUMN created_by SET (pg_attver=14294226936);
ALTER TABLE ONLY public.inventory_movements ALTER COLUMN created_at SET (pg_attver=14294226936);


--
-- Name: TABLE inventory_movements; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.inventory_movements IS 'Append-only inventory ledger. Every recorded movement updates inventory atomically; direct stock imports/changes are mirrored as opening balances or adjustments.';


--
-- Name: inventory_movements_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.inventory_movements ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.inventory_movements_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: organization_members; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.organization_members (
    id bigint NOT NULL,
    organization_id bigint NOT NULL,
    user_id uuid NOT NULL,
    role text DEFAULT 'employee'::text NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    role_id bigint NOT NULL
);
ALTER TABLE ONLY public.organization_members ALTER COLUMN id SET (pg_attver=1895865256);
ALTER TABLE ONLY public.organization_members ALTER COLUMN organization_id SET (pg_attver=1895865256);
ALTER TABLE ONLY public.organization_members ALTER COLUMN user_id SET (pg_attver=1895865256);
ALTER TABLE ONLY public.organization_members ALTER COLUMN role SET (pg_attver=1895865256);
ALTER TABLE ONLY public.organization_members ALTER COLUMN is_active SET (pg_attver=1895865256);
ALTER TABLE ONLY public.organization_members ALTER COLUMN created_at SET (pg_attver=1895865256);
ALTER TABLE ONLY public.organization_members ALTER COLUMN updated_at SET (pg_attver=1895865256);
ALTER TABLE ONLY public.organization_members ALTER COLUMN role_id SET (pg_attver=2063780008);


--
-- Name: organization_members_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.organization_members ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.organization_members_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: organizations; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.organizations (
    id bigint NOT NULL,
    name text NOT NULL,
    slug text NOT NULL,
    contact_email text,
    is_active boolean DEFAULT true NOT NULL,
    subscription_plan text DEFAULT 'free'::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);
ALTER TABLE ONLY public.organizations ALTER COLUMN id SET (pg_attver=1845537960);
ALTER TABLE ONLY public.organizations ALTER COLUMN name SET (pg_attver=1845537960);
ALTER TABLE ONLY public.organizations ALTER COLUMN slug SET (pg_attver=1845537960);
ALTER TABLE ONLY public.organizations ALTER COLUMN contact_email SET (pg_attver=1845537960);
ALTER TABLE ONLY public.organizations ALTER COLUMN is_active SET (pg_attver=1845537960);
ALTER TABLE ONLY public.organizations ALTER COLUMN subscription_plan SET (pg_attver=1845537960);
ALTER TABLE ONLY public.organizations ALTER COLUMN created_at SET (pg_attver=1845537960);
ALTER TABLE ONLY public.organizations ALTER COLUMN updated_at SET (pg_attver=1845537960);


--
-- Name: organizations_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.organizations ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.organizations_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: permissions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.permissions (
    id bigint NOT NULL,
    permission_key text NOT NULL,
    description text NOT NULL
);
ALTER TABLE ONLY public.permissions ALTER COLUMN id SET (pg_attver=2063717040);
ALTER TABLE ONLY public.permissions ALTER COLUMN permission_key SET (pg_attver=2063717040);
ALTER TABLE ONLY public.permissions ALTER COLUMN description SET (pg_attver=2063717040);


--
-- Name: permissions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.permissions ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.permissions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: pri_ai_settings; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.pri_ai_settings (
    id smallint NOT NULL,
    model text NOT NULL,
    updated_by uuid,
    updated_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT pri_ai_settings_id_check CHECK ((id = 1)),
    CONSTRAINT pri_ai_settings_model_check CHECK ((model = ANY (ARRAY['gemini-3.8-flash'::text, 'gemini-3.5-flash-lite'::text])))
);
ALTER TABLE ONLY public.pri_ai_settings ALTER COLUMN id SET (pg_attver=8791346352);
ALTER TABLE ONLY public.pri_ai_settings ALTER COLUMN model SET (pg_attver=8791346352);
ALTER TABLE ONLY public.pri_ai_settings ALTER COLUMN updated_by SET (pg_attver=8791346352);
ALTER TABLE ONLY public.pri_ai_settings ALTER COLUMN updated_at SET (pg_attver=8791346352);


--
-- Name: price_history; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.price_history (
    id bigint NOT NULL,
    supermarket_id bigint NOT NULL,
    product_id bigint NOT NULL,
    price numeric(14,2) NOT NULL,
    recorded_at timestamp with time zone DEFAULT now() NOT NULL,
    source text DEFAULT 'csv'::text NOT NULL,
    CONSTRAINT price_history_price_nonnegative CHECK ((price >= (0)::numeric))
);
ALTER TABLE ONLY public.price_history ALTER COLUMN id SET (pg_attver=1124354064);
ALTER TABLE ONLY public.price_history ALTER COLUMN supermarket_id SET (pg_attver=1124354064);
ALTER TABLE ONLY public.price_history ALTER COLUMN product_id SET (pg_attver=1124354064);
ALTER TABLE ONLY public.price_history ALTER COLUMN price SET (pg_attver=1124354064);
ALTER TABLE ONLY public.price_history ALTER COLUMN recorded_at SET (pg_attver=1124354064);
ALTER TABLE ONLY public.price_history ALTER COLUMN source SET (pg_attver=1124354064);


--
-- Name: price_history_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.price_history ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.price_history_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: products; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.products (
    id bigint NOT NULL,
    supermarket_id bigint NOT NULL,
    sku text,
    barcode text,
    name text NOT NULL,
    brand text,
    category text,
    unit text,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    updated_at timestamp with time zone DEFAULT now() NOT NULL
);
ALTER TABLE ONLY public.products ALTER COLUMN id SET (pg_attver=1124115288);
ALTER TABLE ONLY public.products ALTER COLUMN supermarket_id SET (pg_attver=1124115288);
ALTER TABLE ONLY public.products ALTER COLUMN sku SET (pg_attver=1124115288);
ALTER TABLE ONLY public.products ALTER COLUMN barcode SET (pg_attver=1124115288);
ALTER TABLE ONLY public.products ALTER COLUMN name SET (pg_attver=1124115288);
ALTER TABLE ONLY public.products ALTER COLUMN brand SET (pg_attver=1124115288);
ALTER TABLE ONLY public.products ALTER COLUMN category SET (pg_attver=1124115288);
ALTER TABLE ONLY public.products ALTER COLUMN unit SET (pg_attver=1124115288);
ALTER TABLE ONLY public.products ALTER COLUMN is_active SET (pg_attver=1124115288);
ALTER TABLE ONLY public.products ALTER COLUMN created_at SET (pg_attver=1124115288);
ALTER TABLE ONLY public.products ALTER COLUMN updated_at SET (pg_attver=1124115288);


--
-- Name: products_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.products ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.products_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: profiles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.profiles (
    id uuid NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    supermarket_id bigint,
    role text DEFAULT 'employee'::text,
    full_name text,
    is_active boolean DEFAULT true,
    updated_at timestamp with time zone DEFAULT now(),
    CONSTRAINT profiles_role_check CHECK ((role = ANY (ARRAY['super_admin'::text, 'owner'::text, 'manager'::text, 'analyst'::text, 'employee'::text])))
);
ALTER TABLE ONLY public.profiles ALTER COLUMN id SET (pg_attver=268483240);
ALTER TABLE ONLY public.profiles ALTER COLUMN created_at SET (pg_attver=268499912);
ALTER TABLE ONLY public.profiles ALTER COLUMN supermarket_id SET (pg_attver=268502072);
ALTER TABLE ONLY public.profiles ALTER COLUMN role SET (pg_attver=268502872);
ALTER TABLE ONLY public.profiles ALTER COLUMN full_name SET (pg_attver=268520056);
ALTER TABLE ONLY public.profiles ALTER COLUMN is_active SET (pg_attver=268520848);
ALTER TABLE ONLY public.profiles ALTER COLUMN updated_at SET (pg_attver=268522976);


--
-- Name: TABLE profiles; Type: COMMENT; Schema: public; Owner: -
--

COMMENT ON TABLE public.profiles IS 'Perfiles de los usuarios registrados en Panama Retail Intelligence. Define su supermercado asociado y su rol dentro de la plataforma.';


--
-- Name: role_permissions; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.role_permissions (
    id bigint NOT NULL,
    role_id bigint NOT NULL,
    permission_id bigint NOT NULL
);
ALTER TABLE ONLY public.role_permissions ALTER COLUMN id SET (pg_attver=2063749296);
ALTER TABLE ONLY public.role_permissions ALTER COLUMN role_id SET (pg_attver=2063749296);
ALTER TABLE ONLY public.role_permissions ALTER COLUMN permission_id SET (pg_attver=2063749296);


--
-- Name: role_permissions_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.role_permissions ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.role_permissions_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: roles; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.roles (
    id bigint NOT NULL,
    organization_id bigint NOT NULL,
    name text NOT NULL,
    slug text NOT NULL,
    description text,
    is_system boolean DEFAULT false NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);
ALTER TABLE ONLY public.roles ALTER COLUMN id SET (pg_attver=2063639040);
ALTER TABLE ONLY public.roles ALTER COLUMN organization_id SET (pg_attver=2063639040);
ALTER TABLE ONLY public.roles ALTER COLUMN name SET (pg_attver=2063639040);
ALTER TABLE ONLY public.roles ALTER COLUMN slug SET (pg_attver=2063639040);
ALTER TABLE ONLY public.roles ALTER COLUMN description SET (pg_attver=2063639040);
ALTER TABLE ONLY public.roles ALTER COLUMN is_system SET (pg_attver=2063639040);
ALTER TABLE ONLY public.roles ALTER COLUMN created_at SET (pg_attver=2063639040);


--
-- Name: roles_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.roles ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.roles_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: sale_items; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sale_items (
    id bigint NOT NULL,
    sale_id bigint NOT NULL,
    product_id bigint NOT NULL,
    quantity numeric(14,3) NOT NULL,
    unit_price numeric(14,2) NOT NULL,
    discount numeric(14,2) DEFAULT 0 NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    supermarket_id bigint NOT NULL,
    CONSTRAINT sale_items_discount_nonnegative CHECK ((discount >= (0)::numeric)),
    CONSTRAINT sale_items_quantity_positive CHECK ((quantity > (0)::numeric)),
    CONSTRAINT sale_items_unit_price_nonnegative CHECK ((unit_price >= (0)::numeric))
);
ALTER TABLE ONLY public.sale_items ALTER COLUMN id SET (pg_attver=1124222256);
ALTER TABLE ONLY public.sale_items ALTER COLUMN sale_id SET (pg_attver=1124222256);
ALTER TABLE ONLY public.sale_items ALTER COLUMN product_id SET (pg_attver=1124222256);
ALTER TABLE ONLY public.sale_items ALTER COLUMN quantity SET (pg_attver=1124222256);
ALTER TABLE ONLY public.sale_items ALTER COLUMN unit_price SET (pg_attver=1124222256);
ALTER TABLE ONLY public.sale_items ALTER COLUMN discount SET (pg_attver=1124222256);
ALTER TABLE ONLY public.sale_items ALTER COLUMN created_at SET (pg_attver=1124222256);
ALTER TABLE ONLY public.sale_items ALTER COLUMN supermarket_id SET (pg_attver=2684354648);


--
-- Name: sale_items_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.sale_items ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.sale_items_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: sales; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.sales (
    id bigint NOT NULL,
    supermarket_id bigint NOT NULL,
    external_id text,
    sold_at timestamp with time zone NOT NULL,
    total_amount numeric(14,2) DEFAULT 0 NOT NULL,
    source text DEFAULT 'csv'::text NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT sales_total_amount_nonnegative CHECK ((total_amount >= (0)::numeric))
);
ALTER TABLE ONLY public.sales ALTER COLUMN id SET (pg_attver=1124184768);
ALTER TABLE ONLY public.sales ALTER COLUMN supermarket_id SET (pg_attver=1124184768);
ALTER TABLE ONLY public.sales ALTER COLUMN external_id SET (pg_attver=1124184768);
ALTER TABLE ONLY public.sales ALTER COLUMN sold_at SET (pg_attver=1124184768);
ALTER TABLE ONLY public.sales ALTER COLUMN total_amount SET (pg_attver=1124184768);
ALTER TABLE ONLY public.sales ALTER COLUMN source SET (pg_attver=1124184768);
ALTER TABLE ONLY public.sales ALTER COLUMN created_at SET (pg_attver=1124184768);


--
-- Name: sales_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.sales ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.sales_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: user_access_requests; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_access_requests (
    id bigint NOT NULL,
    organization_id bigint NOT NULL,
    branch_id bigint NOT NULL,
    requested_by uuid NOT NULL,
    full_name text NOT NULL,
    email text NOT NULL,
    requested_role_id bigint NOT NULL,
    status text DEFAULT 'pending'::text NOT NULL,
    reviewed_by uuid,
    reviewed_at timestamp with time zone,
    review_note text,
    processed_auth_user_id uuid,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT user_access_requests_email_check CHECK ((email = lower(btrim(email)))),
    CONSTRAINT user_access_requests_email_check1 CHECK ((email ~* '^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$'::text)),
    CONSTRAINT user_access_requests_full_name_check CHECK (((char_length(btrim(full_name)) >= 2) AND (char_length(btrim(full_name)) <= 120))),
    CONSTRAINT user_access_requests_review_state_check CHECK ((((status = 'pending'::text) AND (reviewed_by IS NULL) AND (reviewed_at IS NULL) AND (processed_auth_user_id IS NULL)) OR ((status = 'approved'::text) AND (reviewed_by IS NOT NULL) AND (reviewed_at IS NOT NULL) AND (processed_auth_user_id IS NOT NULL)) OR ((status = 'rejected'::text) AND (reviewed_by IS NOT NULL) AND (reviewed_at IS NOT NULL) AND (processed_auth_user_id IS NULL)))),
    CONSTRAINT user_access_requests_status_check CHECK ((status = ANY (ARRAY['pending'::text, 'approved'::text, 'rejected'::text])))
);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN id SET (pg_attver=14344755680);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN organization_id SET (pg_attver=14344755680);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN branch_id SET (pg_attver=14344755680);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN requested_by SET (pg_attver=14344755680);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN full_name SET (pg_attver=14344755680);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN email SET (pg_attver=14344755680);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN requested_role_id SET (pg_attver=14344755680);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN status SET (pg_attver=14344755680);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN reviewed_by SET (pg_attver=14344755680);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN reviewed_at SET (pg_attver=14344755680);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN review_note SET (pg_attver=14344755680);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN processed_auth_user_id SET (pg_attver=14344755680);
ALTER TABLE ONLY public.user_access_requests ALTER COLUMN created_at SET (pg_attver=14344755680);


--
-- Name: user_access_requests_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.user_access_requests ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.user_access_requests_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: user_supermarket_access; Type: TABLE; Schema: public; Owner: -
--

CREATE TABLE public.user_supermarket_access (
    id bigint NOT NULL,
    user_id uuid NOT NULL,
    supermarket_id bigint NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
);
ALTER TABLE ONLY public.user_supermarket_access ALTER COLUMN id SET (pg_attver=2013305840);
ALTER TABLE ONLY public.user_supermarket_access ALTER COLUMN user_id SET (pg_attver=2013305840);
ALTER TABLE ONLY public.user_supermarket_access ALTER COLUMN supermarket_id SET (pg_attver=2013305840);
ALTER TABLE ONLY public.user_supermarket_access ALTER COLUMN is_active SET (pg_attver=2013305840);
ALTER TABLE ONLY public.user_supermarket_access ALTER COLUMN created_at SET (pg_attver=2013305840);


--
-- Name: user_supermarket_access_id_seq; Type: SEQUENCE; Schema: public; Owner: -
--

ALTER TABLE public.user_supermarket_access ALTER COLUMN id ADD GENERATED BY DEFAULT AS IDENTITY (
    SEQUENCE NAME public.user_supermarket_access_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);


--
-- Name: Supermarkets Supermarkets_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public."Supermarkets"
    ADD CONSTRAINT "Supermarkets_pkey" PRIMARY KEY (id);


--
-- Name: audit_logs audit_logs_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_pkey PRIMARY KEY (id);


--
-- Name: csv_imports csv_imports_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.csv_imports
    ADD CONSTRAINT csv_imports_pkey PRIMARY KEY (id);


--
-- Name: daily_sales daily_sales_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_sales
    ADD CONSTRAINT daily_sales_pkey PRIMARY KEY (id);


--
-- Name: daily_sales daily_sales_supermarket_id_product_id_sale_date_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_sales
    ADD CONSTRAINT daily_sales_supermarket_id_product_id_sale_date_key UNIQUE (supermarket_id, product_id, sale_date);


--
-- Name: inventory_movements inventory_movements_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inventory_movements
    ADD CONSTRAINT inventory_movements_pkey PRIMARY KEY (id);


--
-- Name: inventory inventory_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inventory
    ADD CONSTRAINT inventory_pkey PRIMARY KEY (id);


--
-- Name: inventory inventory_supermarket_id_product_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inventory
    ADD CONSTRAINT inventory_supermarket_id_product_id_key UNIQUE (supermarket_id, product_id);


--
-- Name: organization_members organization_members_organization_id_user_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_members
    ADD CONSTRAINT organization_members_organization_id_user_id_key UNIQUE (organization_id, user_id);


--
-- Name: organization_members organization_members_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_members
    ADD CONSTRAINT organization_members_pkey PRIMARY KEY (id);


--
-- Name: organizations organizations_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organizations
    ADD CONSTRAINT organizations_pkey PRIMARY KEY (id);


--
-- Name: organizations organizations_slug_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organizations
    ADD CONSTRAINT organizations_slug_key UNIQUE (slug);


--
-- Name: permissions permissions_permission_key_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.permissions
    ADD CONSTRAINT permissions_permission_key_key UNIQUE (permission_key);


--
-- Name: permissions permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.permissions
    ADD CONSTRAINT permissions_pkey PRIMARY KEY (id);


--
-- Name: pri_ai_settings pri_ai_settings_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pri_ai_settings
    ADD CONSTRAINT pri_ai_settings_pkey PRIMARY KEY (id);


--
-- Name: price_history price_history_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_history
    ADD CONSTRAINT price_history_pkey PRIMARY KEY (id);


--
-- Name: products products_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT products_pkey PRIMARY KEY (id);


--
-- Name: products products_supermarket_id_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT products_supermarket_id_id_key UNIQUE (supermarket_id, id);


--
-- Name: products products_supermarket_id_sku_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT products_supermarket_id_sku_key UNIQUE (supermarket_id, sku);


--
-- Name: profiles profiles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.profiles
    ADD CONSTRAINT profiles_pkey PRIMARY KEY (id);


--
-- Name: role_permissions role_permissions_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_permissions
    ADD CONSTRAINT role_permissions_pkey PRIMARY KEY (id);


--
-- Name: role_permissions role_permissions_role_id_permission_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_permissions
    ADD CONSTRAINT role_permissions_role_id_permission_id_key UNIQUE (role_id, permission_id);


--
-- Name: roles roles_organization_id_slug_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_organization_id_slug_key UNIQUE (organization_id, slug);


--
-- Name: roles roles_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_pkey PRIMARY KEY (id);


--
-- Name: sale_items sale_items_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sale_items
    ADD CONSTRAINT sale_items_pkey PRIMARY KEY (id);


--
-- Name: sales sales_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sales
    ADD CONSTRAINT sales_pkey PRIMARY KEY (id);


--
-- Name: sales sales_supermarket_id_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sales
    ADD CONSTRAINT sales_supermarket_id_id_key UNIQUE (supermarket_id, id);


--
-- Name: user_access_requests user_access_requests_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_access_requests
    ADD CONSTRAINT user_access_requests_pkey PRIMARY KEY (id);


--
-- Name: user_supermarket_access user_supermarket_access_pkey; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_supermarket_access
    ADD CONSTRAINT user_supermarket_access_pkey PRIMARY KEY (id);


--
-- Name: user_supermarket_access user_supermarket_access_user_id_supermarket_id_key; Type: CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_supermarket_access
    ADD CONSTRAINT user_supermarket_access_user_id_supermarket_id_key UNIQUE (user_id, supermarket_id);


--
-- Name: idx_audit_logs_supermarket; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_logs_supermarket ON public.audit_logs USING btree (supermarket_id, created_at DESC);


--
-- Name: idx_audit_logs_table; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_logs_table ON public.audit_logs USING btree (table_name, created_at DESC);


--
-- Name: idx_audit_logs_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_audit_logs_user ON public.audit_logs USING btree (user_id, created_at DESC);


--
-- Name: idx_csv_imports_supermarket; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_csv_imports_supermarket ON public.csv_imports USING btree (supermarket_id, created_at);


--
-- Name: idx_csv_imports_uploaded_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_csv_imports_uploaded_by ON public.csv_imports USING btree (uploaded_by);


--
-- Name: idx_daily_sales_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_daily_sales_date ON public.daily_sales USING btree (supermarket_id, sale_date);


--
-- Name: idx_daily_sales_product_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_daily_sales_product_id ON public.daily_sales USING btree (product_id);


--
-- Name: idx_inventory_movements_branch_product_created; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_inventory_movements_branch_product_created ON public.inventory_movements USING btree (supermarket_id, product_id, created_at DESC, id DESC);


--
-- Name: idx_inventory_movements_created_by; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_inventory_movements_created_by ON public.inventory_movements USING btree (created_by);


--
-- Name: idx_inventory_product_id; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_inventory_product_id ON public.inventory USING btree (product_id);


--
-- Name: idx_inventory_supermarket; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_inventory_supermarket ON public.inventory USING btree (supermarket_id);


--
-- Name: idx_org_members_org; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_org_members_org ON public.organization_members USING btree (organization_id);


--
-- Name: idx_org_members_role; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_org_members_role ON public.organization_members USING btree (role_id);


--
-- Name: idx_org_members_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_org_members_user ON public.organization_members USING btree (user_id);


--
-- Name: idx_price_history_product_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_price_history_product_date ON public.price_history USING btree (product_id, recorded_at);


--
-- Name: idx_price_history_supermarket_product; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_price_history_supermarket_product ON public.price_history USING btree (supermarket_id, product_id);


--
-- Name: idx_products_supermarket; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_products_supermarket ON public.products USING btree (supermarket_id);


--
-- Name: idx_profiles_supermarket; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_profiles_supermarket ON public.profiles USING btree (supermarket_id);


--
-- Name: idx_role_permissions_permission; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_role_permissions_permission ON public.role_permissions USING btree (permission_id);


--
-- Name: idx_role_permissions_role; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_role_permissions_role ON public.role_permissions USING btree (role_id);


--
-- Name: idx_roles_organization; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_roles_organization ON public.roles USING btree (organization_id);


--
-- Name: idx_sale_items_product; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sale_items_product ON public.sale_items USING btree (product_id);


--
-- Name: idx_sale_items_sale; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sale_items_sale ON public.sale_items USING btree (sale_id);


--
-- Name: idx_sale_items_supermarket_product; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sale_items_supermarket_product ON public.sale_items USING btree (supermarket_id, product_id);


--
-- Name: idx_sale_items_supermarket_sale; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sale_items_supermarket_sale ON public.sale_items USING btree (supermarket_id, sale_id);


--
-- Name: idx_sales_supermarket_date; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_sales_supermarket_date ON public.sales USING btree (supermarket_id, sold_at);


--
-- Name: idx_supermarkets_organization; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_supermarkets_organization ON public."Supermarkets" USING btree (organization_id);


--
-- Name: idx_user_supermarket_access_supermarket; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_supermarket_access_supermarket ON public.user_supermarket_access USING btree (supermarket_id);


--
-- Name: idx_user_supermarket_access_user; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX idx_user_supermarket_access_user ON public.user_supermarket_access USING btree (user_id);


--
-- Name: uq_csv_imports_branch_type_file_hash; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_csv_imports_branch_type_file_hash ON public.csv_imports USING btree (supermarket_id, import_type, file_hash) WHERE (file_hash IS NOT NULL);


--
-- Name: uq_sales_branch_external_id; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX uq_sales_branch_external_id ON public.sales USING btree (supermarket_id, external_id) WHERE (external_id IS NOT NULL);


--
-- Name: user_access_requests_branch_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX user_access_requests_branch_idx ON public.user_access_requests USING btree (branch_id);


--
-- Name: user_access_requests_org_email_active_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE UNIQUE INDEX user_access_requests_org_email_active_idx ON public.user_access_requests USING btree (organization_id, lower(email)) WHERE (status = ANY (ARRAY['pending'::text, 'approved'::text]));


--
-- Name: user_access_requests_org_status_created_idx; Type: INDEX; Schema: public; Owner: -
--

CREATE INDEX user_access_requests_org_status_created_idx ON public.user_access_requests USING btree (organization_id, status, created_at DESC);


--
-- Name: inventory_movements apply_inventory_movement_before_insert; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER apply_inventory_movement_before_insert BEFORE INSERT ON public.inventory_movements FOR EACH ROW EXECUTE FUNCTION public.apply_inventory_movement();


--
-- Name: csv_imports audit_csv_imports; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER audit_csv_imports AFTER INSERT OR DELETE OR UPDATE ON public.csv_imports FOR EACH ROW EXECUTE FUNCTION public.log_pri_audit();


--
-- Name: daily_sales audit_daily_sales; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER audit_daily_sales AFTER INSERT OR DELETE OR UPDATE ON public.daily_sales FOR EACH ROW EXECUTE FUNCTION public.log_pri_audit();


--
-- Name: inventory audit_inventory; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER audit_inventory AFTER INSERT OR DELETE OR UPDATE ON public.inventory FOR EACH ROW EXECUTE FUNCTION public.log_pri_audit();


--
-- Name: inventory_movements audit_inventory_movements; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER audit_inventory_movements AFTER INSERT ON public.inventory_movements FOR EACH ROW EXECUTE FUNCTION public.log_pri_audit();


--
-- Name: price_history audit_price_history; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER audit_price_history AFTER INSERT OR DELETE OR UPDATE ON public.price_history FOR EACH ROW EXECUTE FUNCTION public.log_pri_audit();


--
-- Name: products audit_products; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER audit_products AFTER INSERT OR DELETE OR UPDATE ON public.products FOR EACH ROW EXECUTE FUNCTION public.log_pri_audit();


--
-- Name: sale_items audit_sale_items; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER audit_sale_items AFTER INSERT OR DELETE OR UPDATE ON public.sale_items FOR EACH ROW EXECUTE FUNCTION public.log_pri_audit();


--
-- Name: sales audit_sales; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER audit_sales AFTER INSERT OR DELETE OR UPDATE ON public.sales FOR EACH ROW EXECUTE FUNCTION public.log_pri_audit();


--
-- Name: inventory capture_inventory_stock_change_after_write; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER capture_inventory_stock_change_after_write AFTER INSERT OR DELETE OR UPDATE OF stock_quantity ON public.inventory FOR EACH ROW EXECUTE FUNCTION public.capture_inventory_stock_change();


--
-- Name: user_access_requests trg_audit_user_access_request; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_audit_user_access_request AFTER INSERT OR DELETE OR UPDATE ON public.user_access_requests FOR EACH ROW EXECUTE FUNCTION private.audit_user_access_request();


--
-- Name: pri_ai_settings trg_pri_ai_settings_updated_at; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_pri_ai_settings_updated_at BEFORE UPDATE ON public.pri_ai_settings FOR EACH ROW EXECUTE FUNCTION public.set_pri_ai_settings_updated_at();


--
-- Name: organizations trg_pri_default_roles; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_pri_default_roles AFTER INSERT ON public.organizations FOR EACH ROW EXECUTE FUNCTION public.create_pri_default_roles();


--
-- Name: organization_members trg_sync_organization_member_role; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_sync_organization_member_role BEFORE INSERT OR UPDATE ON public.organization_members FOR EACH ROW EXECUTE FUNCTION public.sync_organization_member_role();


--
-- Name: user_access_requests trg_validate_user_access_request; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER trg_validate_user_access_request BEFORE INSERT ON public.user_access_requests FOR EACH ROW EXECUTE FUNCTION private.validate_user_access_request();


--
-- Name: daily_sales validate_daily_sales_tenant_trigger; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER validate_daily_sales_tenant_trigger BEFORE INSERT OR UPDATE ON public.daily_sales FOR EACH ROW EXECUTE FUNCTION public.validate_daily_sales_tenant();


--
-- Name: inventory validate_inventory_tenant_trigger; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER validate_inventory_tenant_trigger BEFORE INSERT OR UPDATE ON public.inventory FOR EACH ROW EXECUTE FUNCTION public.validate_inventory_tenant();


--
-- Name: price_history validate_price_history_tenant_trigger; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER validate_price_history_tenant_trigger BEFORE INSERT OR UPDATE ON public.price_history FOR EACH ROW EXECUTE FUNCTION public.validate_price_history_tenant();


--
-- Name: sale_items validate_sale_item_tenant_trigger; Type: TRIGGER; Schema: public; Owner: -
--

CREATE TRIGGER validate_sale_item_tenant_trigger BEFORE INSERT OR UPDATE ON public.sale_items FOR EACH ROW EXECUTE FUNCTION public.validate_sale_item_tenant();


--
-- Name: Supermarkets Supermarkets_organization_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public."Supermarkets"
    ADD CONSTRAINT "Supermarkets_organization_id_fkey" FOREIGN KEY (organization_id) REFERENCES public.organizations(id) ON DELETE RESTRICT;


--
-- Name: audit_logs audit_logs_supermarket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_supermarket_id_fkey FOREIGN KEY (supermarket_id) REFERENCES public."Supermarkets"(id);


--
-- Name: audit_logs audit_logs_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.audit_logs
    ADD CONSTRAINT audit_logs_user_id_fkey FOREIGN KEY (user_id) REFERENCES auth.users(id) ON DELETE SET NULL;


--
-- Name: csv_imports csv_imports_supermarket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.csv_imports
    ADD CONSTRAINT csv_imports_supermarket_id_fkey FOREIGN KEY (supermarket_id) REFERENCES public."Supermarkets"(id);


--
-- Name: csv_imports csv_imports_uploaded_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.csv_imports
    ADD CONSTRAINT csv_imports_uploaded_by_fkey FOREIGN KEY (uploaded_by) REFERENCES auth.users(id);


--
-- Name: daily_sales daily_sales_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_sales
    ADD CONSTRAINT daily_sales_product_id_fkey FOREIGN KEY (product_id) REFERENCES public.products(id);


--
-- Name: daily_sales daily_sales_supermarket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_sales
    ADD CONSTRAINT daily_sales_supermarket_id_fkey FOREIGN KEY (supermarket_id) REFERENCES public."Supermarkets"(id);


--
-- Name: daily_sales daily_sales_supermarket_product_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.daily_sales
    ADD CONSTRAINT daily_sales_supermarket_product_fkey FOREIGN KEY (supermarket_id, product_id) REFERENCES public.products(supermarket_id, id);


--
-- Name: inventory_movements inventory_movements_branch_product_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inventory_movements
    ADD CONSTRAINT inventory_movements_branch_product_fkey FOREIGN KEY (supermarket_id, product_id) REFERENCES public.products(supermarket_id, id) ON DELETE RESTRICT;


--
-- Name: inventory_movements inventory_movements_created_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inventory_movements
    ADD CONSTRAINT inventory_movements_created_by_fkey FOREIGN KEY (created_by) REFERENCES auth.users(id);


--
-- Name: inventory inventory_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inventory
    ADD CONSTRAINT inventory_product_id_fkey FOREIGN KEY (product_id) REFERENCES public.products(id);


--
-- Name: inventory inventory_supermarket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inventory
    ADD CONSTRAINT inventory_supermarket_id_fkey FOREIGN KEY (supermarket_id) REFERENCES public."Supermarkets"(id);


--
-- Name: inventory inventory_supermarket_product_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.inventory
    ADD CONSTRAINT inventory_supermarket_product_fkey FOREIGN KEY (supermarket_id, product_id) REFERENCES public.products(supermarket_id, id);


--
-- Name: organization_members organization_members_organization_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_members
    ADD CONSTRAINT organization_members_organization_id_fkey FOREIGN KEY (organization_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: organization_members organization_members_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_members
    ADD CONSTRAINT organization_members_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.roles(id) ON DELETE RESTRICT;


--
-- Name: organization_members organization_members_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.organization_members
    ADD CONSTRAINT organization_members_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.profiles(id) ON DELETE CASCADE;


--
-- Name: pri_ai_settings pri_ai_settings_updated_by_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.pri_ai_settings
    ADD CONSTRAINT pri_ai_settings_updated_by_fkey FOREIGN KEY (updated_by) REFERENCES auth.users(id) ON DELETE SET NULL;


--
-- Name: price_history price_history_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_history
    ADD CONSTRAINT price_history_product_id_fkey FOREIGN KEY (product_id) REFERENCES public.products(id);


--
-- Name: price_history price_history_supermarket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_history
    ADD CONSTRAINT price_history_supermarket_id_fkey FOREIGN KEY (supermarket_id) REFERENCES public."Supermarkets"(id);


--
-- Name: price_history price_history_supermarket_product_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.price_history
    ADD CONSTRAINT price_history_supermarket_product_fkey FOREIGN KEY (supermarket_id, product_id) REFERENCES public.products(supermarket_id, id);


--
-- Name: products products_supermarket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.products
    ADD CONSTRAINT products_supermarket_id_fkey FOREIGN KEY (supermarket_id) REFERENCES public."Supermarkets"(id);


--
-- Name: profiles profiles_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.profiles
    ADD CONSTRAINT profiles_id_fkey FOREIGN KEY (id) REFERENCES auth.users(id) ON DELETE CASCADE;


--
-- Name: profiles profiles_supermarket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.profiles
    ADD CONSTRAINT profiles_supermarket_id_fkey FOREIGN KEY (supermarket_id) REFERENCES public."Supermarkets"(id) ON DELETE RESTRICT;


--
-- Name: role_permissions role_permissions_permission_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_permissions
    ADD CONSTRAINT role_permissions_permission_id_fkey FOREIGN KEY (permission_id) REFERENCES public.permissions(id) ON DELETE CASCADE;


--
-- Name: role_permissions role_permissions_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.role_permissions
    ADD CONSTRAINT role_permissions_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.roles(id) ON DELETE CASCADE;


--
-- Name: roles roles_organization_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_organization_id_fkey FOREIGN KEY (organization_id) REFERENCES public.organizations(id) ON DELETE CASCADE;


--
-- Name: sale_items sale_items_product_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sale_items
    ADD CONSTRAINT sale_items_product_id_fkey FOREIGN KEY (product_id) REFERENCES public.products(id);


--
-- Name: sale_items sale_items_sale_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sale_items
    ADD CONSTRAINT sale_items_sale_id_fkey FOREIGN KEY (sale_id) REFERENCES public.sales(id) ON DELETE CASCADE;


--
-- Name: sale_items sale_items_supermarket_product_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sale_items
    ADD CONSTRAINT sale_items_supermarket_product_fkey FOREIGN KEY (supermarket_id, product_id) REFERENCES public.products(supermarket_id, id);


--
-- Name: sale_items sale_items_supermarket_sale_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sale_items
    ADD CONSTRAINT sale_items_supermarket_sale_fkey FOREIGN KEY (supermarket_id, sale_id) REFERENCES public.sales(supermarket_id, id);


--
-- Name: sales sales_supermarket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.sales
    ADD CONSTRAINT sales_supermarket_id_fkey FOREIGN KEY (supermarket_id) REFERENCES public."Supermarkets"(id);


--
-- Name: user_access_requests user_access_requests_branch_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_access_requests
    ADD CONSTRAINT user_access_requests_branch_id_fkey FOREIGN KEY (branch_id) REFERENCES public."Supermarkets"(id) ON DELETE RESTRICT;


--
-- Name: user_access_requests user_access_requests_organization_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_access_requests
    ADD CONSTRAINT user_access_requests_organization_id_fkey FOREIGN KEY (organization_id) REFERENCES public.organizations(id) ON DELETE RESTRICT;


--
-- Name: user_access_requests user_access_requests_requested_role_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_access_requests
    ADD CONSTRAINT user_access_requests_requested_role_id_fkey FOREIGN KEY (requested_role_id) REFERENCES public.roles(id) ON DELETE RESTRICT;


--
-- Name: user_supermarket_access user_supermarket_access_supermarket_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_supermarket_access
    ADD CONSTRAINT user_supermarket_access_supermarket_id_fkey FOREIGN KEY (supermarket_id) REFERENCES public."Supermarkets"(id) ON DELETE CASCADE;


--
-- Name: user_supermarket_access user_supermarket_access_user_id_fkey; Type: FK CONSTRAINT; Schema: public; Owner: -
--

ALTER TABLE ONLY public.user_supermarket_access
    ADD CONSTRAINT user_supermarket_access_user_id_fkey FOREIGN KEY (user_id) REFERENCES public.profiles(id) ON DELETE CASCADE;


--
-- Name: pri_ai_settings Active PRI profiles can read PRI AI settings; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY "Active PRI profiles can read PRI AI settings" ON public.pri_ai_settings FOR SELECT TO authenticated USING ((EXISTS ( SELECT 1
   FROM public.profiles p
  WHERE ((p.id = ( SELECT auth.uid() AS uid)) AND (p.is_active IS TRUE)))));


--
-- Name: pri_ai_settings Only Super Admin can update PRI AI settings; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY "Only Super Admin can update PRI AI settings" ON public.pri_ai_settings FOR UPDATE TO authenticated USING (( SELECT private.is_super_admin() AS is_super_admin)) WITH CHECK ((( SELECT private.is_super_admin() AS is_super_admin) AND (updated_by = ( SELECT auth.uid() AS uid))));


--
-- Name: Supermarkets; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public."Supermarkets" ENABLE ROW LEVEL SECURITY;

--
-- Name: audit_logs; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.audit_logs ENABLE ROW LEVEL SECURITY;

--
-- Name: audit_logs audit_logs_select_super_admin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY audit_logs_select_super_admin ON public.audit_logs FOR SELECT TO authenticated USING (( SELECT private.is_super_admin() AS is_super_admin));


--
-- Name: csv_imports; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.csv_imports ENABLE ROW LEVEL SECURITY;

--
-- Name: csv_imports csv_imports_insert_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY csv_imports_insert_authorized ON public.csv_imports FOR INSERT TO authenticated WITH CHECK ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'imports.create'::text) AND ((uploaded_by IS NULL) OR (uploaded_by = ( SELECT auth.uid() AS uid)))));


--
-- Name: csv_imports csv_imports_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY csv_imports_select_authorized ON public.csv_imports FOR SELECT TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'imports.read'::text)));


--
-- Name: csv_imports csv_imports_update_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY csv_imports_update_authorized ON public.csv_imports FOR UPDATE TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'imports.create'::text))) WITH CHECK ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'imports.create'::text)));


--
-- Name: daily_sales; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.daily_sales ENABLE ROW LEVEL SECURITY;

--
-- Name: daily_sales daily_sales_delete_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY daily_sales_delete_authorized ON public.daily_sales FOR DELETE TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'sales.delete'::text)));


--
-- Name: daily_sales daily_sales_insert_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY daily_sales_insert_authorized ON public.daily_sales FOR INSERT TO authenticated WITH CHECK ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'sales.create'::text) AND (EXISTS ( SELECT 1
   FROM public.products p
  WHERE ((p.id = daily_sales.product_id) AND (p.supermarket_id = daily_sales.supermarket_id))))));


--
-- Name: daily_sales daily_sales_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY daily_sales_select_authorized ON public.daily_sales FOR SELECT TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'sales.read'::text)));


--
-- Name: daily_sales daily_sales_update_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY daily_sales_update_authorized ON public.daily_sales FOR UPDATE TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'sales.update'::text))) WITH CHECK ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'sales.update'::text) AND (EXISTS ( SELECT 1
   FROM public.products p
  WHERE ((p.id = daily_sales.product_id) AND (p.supermarket_id = daily_sales.supermarket_id))))));


--
-- Name: inventory; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.inventory ENABLE ROW LEVEL SECURITY;

--
-- Name: inventory inventory_delete_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY inventory_delete_authorized ON public.inventory FOR DELETE TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'inventory.update'::text)));


--
-- Name: inventory inventory_insert_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY inventory_insert_authorized ON public.inventory FOR INSERT TO authenticated WITH CHECK ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'inventory.update'::text) AND (EXISTS ( SELECT 1
   FROM public.products p
  WHERE ((p.id = inventory.product_id) AND (p.supermarket_id = inventory.supermarket_id))))));


--
-- Name: inventory_movements; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.inventory_movements ENABLE ROW LEVEL SECURITY;

--
-- Name: inventory_movements inventory_movements_insert_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY inventory_movements_insert_authorized ON public.inventory_movements FOR INSERT TO authenticated WITH CHECK ((( SELECT private.can_access_supermarket(inventory_movements.supermarket_id) AS can_access_supermarket) AND ( SELECT private.has_permission(inventory_movements.supermarket_id, 'inventory.update'::text) AS has_permission) AND (created_by = ( SELECT auth.uid() AS uid)) AND (EXISTS ( SELECT 1
   FROM public.products p
  WHERE ((p.id = inventory_movements.product_id) AND (p.supermarket_id = inventory_movements.supermarket_id))))));


--
-- Name: inventory_movements inventory_movements_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY inventory_movements_select_authorized ON public.inventory_movements FOR SELECT TO authenticated USING ((( SELECT private.can_access_supermarket(inventory_movements.supermarket_id) AS can_access_supermarket) AND ( SELECT private.has_permission(inventory_movements.supermarket_id, 'inventory.read'::text) AS has_permission)));


--
-- Name: inventory inventory_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY inventory_select_authorized ON public.inventory FOR SELECT TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'inventory.read'::text)));


--
-- Name: inventory inventory_update_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY inventory_update_authorized ON public.inventory FOR UPDATE TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'inventory.update'::text))) WITH CHECK ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'inventory.update'::text) AND (EXISTS ( SELECT 1
   FROM public.products p
  WHERE ((p.id = inventory.product_id) AND (p.supermarket_id = inventory.supermarket_id))))));


--
-- Name: organization_members; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.organization_members ENABLE ROW LEVEL SECURITY;

--
-- Name: organization_members organization_members_delete_super_admin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY organization_members_delete_super_admin ON public.organization_members FOR DELETE TO authenticated USING (private.is_super_admin());


--
-- Name: organization_members organization_members_insert_super_admin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY organization_members_insert_super_admin ON public.organization_members FOR INSERT TO authenticated WITH CHECK (private.is_super_admin());


--
-- Name: organization_members organization_members_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY organization_members_select_authorized ON public.organization_members FOR SELECT TO authenticated USING ((private.is_super_admin() OR (user_id = ( SELECT auth.uid() AS uid)) OR private.can_manage_org(organization_id)));


--
-- Name: organization_members organization_members_update_super_admin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY organization_members_update_super_admin ON public.organization_members FOR UPDATE TO authenticated USING (private.is_super_admin()) WITH CHECK (private.is_super_admin());


--
-- Name: organizations; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.organizations ENABLE ROW LEVEL SECURITY;

--
-- Name: organizations organizations_delete_super_admin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY organizations_delete_super_admin ON public.organizations FOR DELETE TO authenticated USING (private.is_super_admin());


--
-- Name: organizations organizations_insert_super_admin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY organizations_insert_super_admin ON public.organizations FOR INSERT TO authenticated WITH CHECK (private.is_super_admin());


--
-- Name: organizations organizations_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY organizations_select_authorized ON public.organizations FOR SELECT TO authenticated USING ((private.is_super_admin() OR (EXISTS ( SELECT 1
   FROM public.organization_members om
  WHERE ((om.organization_id = organizations.id) AND (om.user_id = ( SELECT auth.uid() AS uid)) AND (om.is_active = true))))));


--
-- Name: organizations organizations_update_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY organizations_update_authorized ON public.organizations FOR UPDATE TO authenticated USING ((private.is_super_admin() OR private.has_org_permission(id, 'organization.manage'::text))) WITH CHECK ((private.is_super_admin() OR private.has_org_permission(id, 'organization.manage'::text)));


--
-- Name: permissions; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.permissions ENABLE ROW LEVEL SECURITY;

--
-- Name: permissions permissions_select_authenticated; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY permissions_select_authenticated ON public.permissions FOR SELECT TO authenticated USING (true);


--
-- Name: pri_ai_settings; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.pri_ai_settings ENABLE ROW LEVEL SECURITY;

--
-- Name: price_history; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.price_history ENABLE ROW LEVEL SECURITY;

--
-- Name: price_history price_history_delete_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY price_history_delete_authorized ON public.price_history FOR DELETE TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'prices.update'::text)));


--
-- Name: price_history price_history_insert_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY price_history_insert_authorized ON public.price_history FOR INSERT TO authenticated WITH CHECK ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'prices.create'::text) AND (EXISTS ( SELECT 1
   FROM public.products p
  WHERE ((p.id = price_history.product_id) AND (p.supermarket_id = price_history.supermarket_id))))));


--
-- Name: price_history price_history_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY price_history_select_authorized ON public.price_history FOR SELECT TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'prices.read'::text)));


--
-- Name: price_history price_history_update_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY price_history_update_authorized ON public.price_history FOR UPDATE TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'prices.update'::text))) WITH CHECK ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'prices.update'::text) AND (EXISTS ( SELECT 1
   FROM public.products p
  WHERE ((p.id = price_history.product_id) AND (p.supermarket_id = price_history.supermarket_id))))));


--
-- Name: products; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.products ENABLE ROW LEVEL SECURITY;

--
-- Name: products products_delete_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY products_delete_authorized ON public.products FOR DELETE TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'products.delete'::text)));


--
-- Name: products products_insert_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY products_insert_authorized ON public.products FOR INSERT TO authenticated WITH CHECK ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'products.create'::text)));


--
-- Name: products products_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY products_select_authorized ON public.products FOR SELECT TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'products.read'::text)));


--
-- Name: products products_update_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY products_update_authorized ON public.products FOR UPDATE TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'products.update'::text))) WITH CHECK ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'products.update'::text)));


--
-- Name: profiles; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;

--
-- Name: profiles profiles_delete_super_admin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY profiles_delete_super_admin ON public.profiles FOR DELETE TO authenticated USING (( SELECT private.is_super_admin() AS is_super_admin));


--
-- Name: profiles profiles_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY profiles_select_authorized ON public.profiles FOR SELECT TO authenticated USING ((( SELECT private.is_super_admin() AS is_super_admin) OR (id = ( SELECT auth.uid() AS uid)) OR (EXISTS ( SELECT 1
   FROM public.organization_members om
  WHERE ((om.user_id = profiles.id) AND private.can_manage_org(om.organization_id))))));


--
-- Name: profiles profiles_update_super_admin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY profiles_update_super_admin ON public.profiles FOR UPDATE TO authenticated USING (( SELECT private.is_super_admin() AS is_super_admin)) WITH CHECK (( SELECT private.is_super_admin() AS is_super_admin));


--
-- Name: role_permissions; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.role_permissions ENABLE ROW LEVEL SECURITY;

--
-- Name: role_permissions role_permissions_delete_owner; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY role_permissions_delete_owner ON public.role_permissions FOR DELETE TO authenticated USING ((EXISTS ( SELECT 1
   FROM public.roles r
  WHERE ((r.id = role_permissions.role_id) AND private.can_manage_org(r.organization_id) AND (r.is_system = false)))));


--
-- Name: role_permissions role_permissions_insert_owner; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY role_permissions_insert_owner ON public.role_permissions FOR INSERT TO authenticated WITH CHECK ((EXISTS ( SELECT 1
   FROM public.roles r
  WHERE ((r.id = role_permissions.role_id) AND private.can_manage_org(r.organization_id) AND (r.is_system = false)))));


--
-- Name: role_permissions role_permissions_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY role_permissions_select_authorized ON public.role_permissions FOR SELECT TO authenticated USING ((private.is_super_admin() OR (EXISTS ( SELECT 1
   FROM (public.roles r
     JOIN public.organization_members om ON ((om.organization_id = r.organization_id)))
  WHERE ((r.id = role_permissions.role_id) AND (om.user_id = ( SELECT auth.uid() AS uid)) AND (om.is_active = true))))));


--
-- Name: roles; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.roles ENABLE ROW LEVEL SECURITY;

--
-- Name: roles roles_delete_owner; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY roles_delete_owner ON public.roles FOR DELETE TO authenticated USING ((private.can_manage_org(organization_id) AND (is_system = false)));


--
-- Name: roles roles_insert_owner; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY roles_insert_owner ON public.roles FOR INSERT TO authenticated WITH CHECK ((private.can_manage_org(organization_id) AND (is_system = false)));


--
-- Name: roles roles_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY roles_select_authorized ON public.roles FOR SELECT TO authenticated USING ((private.is_super_admin() OR private.is_active_org_member(organization_id)));


--
-- Name: roles roles_update_owner; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY roles_update_owner ON public.roles FOR UPDATE TO authenticated USING ((private.can_manage_org(organization_id) AND (is_system = false))) WITH CHECK ((private.can_manage_org(organization_id) AND (is_system = false)));


--
-- Name: sale_items; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.sale_items ENABLE ROW LEVEL SECURITY;

--
-- Name: sale_items sale_items_delete_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY sale_items_delete_authorized ON public.sale_items FOR DELETE TO authenticated USING ((EXISTS ( SELECT 1
   FROM public.sales s
  WHERE ((s.id = sale_items.sale_id) AND private.can_access_supermarket(s.supermarket_id) AND private.has_permission(s.supermarket_id, 'sales.delete'::text)))));


--
-- Name: sale_items sale_items_insert_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY sale_items_insert_authorized ON public.sale_items FOR INSERT TO authenticated WITH CHECK ((EXISTS ( SELECT 1
   FROM (public.sales s
     JOIN public.products p ON (((p.id = sale_items.product_id) AND (p.supermarket_id = s.supermarket_id))))
  WHERE ((s.id = sale_items.sale_id) AND private.can_access_supermarket(s.supermarket_id) AND private.has_permission(s.supermarket_id, 'sales.create'::text)))));


--
-- Name: sale_items sale_items_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY sale_items_select_authorized ON public.sale_items FOR SELECT TO authenticated USING ((EXISTS ( SELECT 1
   FROM public.sales s
  WHERE ((s.id = sale_items.sale_id) AND private.can_access_supermarket(s.supermarket_id) AND private.has_permission(s.supermarket_id, 'sales.read'::text)))));


--
-- Name: sale_items sale_items_update_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY sale_items_update_authorized ON public.sale_items FOR UPDATE TO authenticated USING ((EXISTS ( SELECT 1
   FROM public.sales s
  WHERE ((s.id = sale_items.sale_id) AND private.can_access_supermarket(s.supermarket_id) AND private.has_permission(s.supermarket_id, 'sales.update'::text))))) WITH CHECK ((EXISTS ( SELECT 1
   FROM (public.sales s
     JOIN public.products p ON (((p.id = sale_items.product_id) AND (p.supermarket_id = s.supermarket_id))))
  WHERE ((s.id = sale_items.sale_id) AND private.can_access_supermarket(s.supermarket_id) AND private.has_permission(s.supermarket_id, 'sales.update'::text)))));


--
-- Name: sales; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.sales ENABLE ROW LEVEL SECURITY;

--
-- Name: sales sales_delete_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY sales_delete_authorized ON public.sales FOR DELETE TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'sales.delete'::text)));


--
-- Name: sales sales_insert_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY sales_insert_authorized ON public.sales FOR INSERT TO authenticated WITH CHECK ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'sales.create'::text)));


--
-- Name: sales sales_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY sales_select_authorized ON public.sales FOR SELECT TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'sales.read'::text)));


--
-- Name: sales sales_update_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY sales_update_authorized ON public.sales FOR UPDATE TO authenticated USING ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'sales.update'::text))) WITH CHECK ((private.can_access_supermarket(supermarket_id) AND private.has_permission(supermarket_id, 'sales.update'::text)));


--
-- Name: Supermarkets supermarkets_delete_super_admin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY supermarkets_delete_super_admin ON public."Supermarkets" FOR DELETE TO authenticated USING (private.is_super_admin());


--
-- Name: Supermarkets supermarkets_insert_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY supermarkets_insert_authorized ON public."Supermarkets" FOR INSERT TO authenticated WITH CHECK ((private.is_super_admin() OR private.has_org_permission(organization_id, 'branches.manage'::text)));


--
-- Name: Supermarkets supermarkets_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY supermarkets_select_authorized ON public."Supermarkets" FOR SELECT TO authenticated USING (private.can_access_supermarket(id));


--
-- Name: Supermarkets supermarkets_update_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY supermarkets_update_authorized ON public."Supermarkets" FOR UPDATE TO authenticated USING ((private.is_super_admin() OR private.has_org_permission(organization_id, 'branches.manage'::text))) WITH CHECK ((private.is_super_admin() OR private.has_org_permission(organization_id, 'branches.manage'::text)));


--
-- Name: user_supermarket_access user_access_delete_super_admin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY user_access_delete_super_admin ON public.user_supermarket_access FOR DELETE TO authenticated USING (private.is_super_admin());


--
-- Name: user_supermarket_access user_access_insert_super_admin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY user_access_insert_super_admin ON public.user_supermarket_access FOR INSERT TO authenticated WITH CHECK (private.is_super_admin());


--
-- Name: user_access_requests; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.user_access_requests ENABLE ROW LEVEL SECURITY;

--
-- Name: user_access_requests user_access_requests_owner_insert; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY user_access_requests_owner_insert ON public.user_access_requests FOR INSERT TO authenticated WITH CHECK (((requested_by = ( SELECT auth.uid() AS uid)) AND (status = 'pending'::text) AND (reviewed_by IS NULL) AND (reviewed_at IS NULL) AND (processed_auth_user_id IS NULL) AND private.has_org_permission(organization_id, 'organization.manage'::text)));


--
-- Name: user_access_requests user_access_requests_owner_select; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY user_access_requests_owner_select ON public.user_access_requests FOR SELECT TO authenticated USING (private.has_org_permission(organization_id, 'organization.manage'::text));


--
-- Name: user_supermarket_access user_access_select_authorized; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY user_access_select_authorized ON public.user_supermarket_access FOR SELECT TO authenticated USING ((private.is_super_admin() OR (user_id = ( SELECT auth.uid() AS uid)) OR (EXISTS ( SELECT 1
   FROM public."Supermarkets" s
  WHERE ((s.id = user_supermarket_access.supermarket_id) AND private.can_manage_org(s.organization_id))))));


--
-- Name: user_supermarket_access user_access_update_super_admin; Type: POLICY; Schema: public; Owner: -
--

CREATE POLICY user_access_update_super_admin ON public.user_supermarket_access FOR UPDATE TO authenticated USING (private.is_super_admin()) WITH CHECK (private.is_super_admin());


--
-- Name: user_supermarket_access; Type: ROW SECURITY; Schema: public; Owner: -
--

ALTER TABLE public.user_supermarket_access ENABLE ROW LEVEL SECURITY;

--
-- Name: SCHEMA private; Type: ACL; Schema: -; Owner: -
--

GRANT USAGE ON SCHEMA private TO authenticated;
GRANT USAGE ON SCHEMA private TO service_role;


--
-- Name: SCHEMA public; Type: ACL; Schema: -; Owner: -
--

GRANT USAGE ON SCHEMA public TO postgres;
GRANT USAGE ON SCHEMA public TO anon;
GRANT USAGE ON SCHEMA public TO authenticated;
GRANT USAGE ON SCHEMA public TO service_role;


--
-- Name: FUNCTION audit_user_access_request(); Type: ACL; Schema: private; Owner: -
--

REVOKE ALL ON FUNCTION private.audit_user_access_request() FROM PUBLIC;


--
-- Name: FUNCTION can_access_supermarket(p_supermarket_id bigint); Type: ACL; Schema: private; Owner: -
--

REVOKE ALL ON FUNCTION private.can_access_supermarket(p_supermarket_id bigint) FROM PUBLIC;
GRANT ALL ON FUNCTION private.can_access_supermarket(p_supermarket_id bigint) TO authenticated;
GRANT ALL ON FUNCTION private.can_access_supermarket(p_supermarket_id bigint) TO service_role;


--
-- Name: FUNCTION can_manage_org(p_organization_id bigint); Type: ACL; Schema: private; Owner: -
--

REVOKE ALL ON FUNCTION private.can_manage_org(p_organization_id bigint) FROM PUBLIC;
GRANT ALL ON FUNCTION private.can_manage_org(p_organization_id bigint) TO authenticated;
GRANT ALL ON FUNCTION private.can_manage_org(p_organization_id bigint) TO service_role;


--
-- Name: FUNCTION current_user_role(); Type: ACL; Schema: private; Owner: -
--

REVOKE ALL ON FUNCTION private.current_user_role() FROM PUBLIC;
GRANT ALL ON FUNCTION private.current_user_role() TO authenticated;


--
-- Name: FUNCTION current_user_supermarket_id(); Type: ACL; Schema: private; Owner: -
--

REVOKE ALL ON FUNCTION private.current_user_supermarket_id() FROM PUBLIC;
GRANT ALL ON FUNCTION private.current_user_supermarket_id() TO authenticated;


--
-- Name: FUNCTION has_org_permission(p_organization_id bigint, p_permission text); Type: ACL; Schema: private; Owner: -
--

REVOKE ALL ON FUNCTION private.has_org_permission(p_organization_id bigint, p_permission text) FROM PUBLIC;
GRANT ALL ON FUNCTION private.has_org_permission(p_organization_id bigint, p_permission text) TO authenticated;


--
-- Name: FUNCTION has_permission(p_supermarket_id bigint, p_permission text); Type: ACL; Schema: private; Owner: -
--

REVOKE ALL ON FUNCTION private.has_permission(p_supermarket_id bigint, p_permission text) FROM PUBLIC;
GRANT ALL ON FUNCTION private.has_permission(p_supermarket_id bigint, p_permission text) TO authenticated;
GRANT ALL ON FUNCTION private.has_permission(p_supermarket_id bigint, p_permission text) TO service_role;


--
-- Name: FUNCTION is_active_org_member(p_organization_id bigint); Type: ACL; Schema: private; Owner: -
--

REVOKE ALL ON FUNCTION private.is_active_org_member(p_organization_id bigint) FROM PUBLIC;
GRANT ALL ON FUNCTION private.is_active_org_member(p_organization_id bigint) TO authenticated;


--
-- Name: FUNCTION is_super_admin(); Type: ACL; Schema: private; Owner: -
--

REVOKE ALL ON FUNCTION private.is_super_admin() FROM PUBLIC;
GRANT ALL ON FUNCTION private.is_super_admin() TO authenticated;


--
-- Name: FUNCTION validate_user_access_request(); Type: ACL; Schema: private; Owner: -
--

REVOKE ALL ON FUNCTION private.validate_user_access_request() FROM PUBLIC;


--
-- Name: FUNCTION apply_inventory_movement(); Type: ACL; Schema: public; Owner: -
--

REVOKE ALL ON FUNCTION public.apply_inventory_movement() FROM PUBLIC;
GRANT ALL ON FUNCTION public.apply_inventory_movement() TO service_role;


--
-- Name: FUNCTION capture_inventory_stock_change(); Type: ACL; Schema: public; Owner: -
--

REVOKE ALL ON FUNCTION public.capture_inventory_stock_change() FROM PUBLIC;
GRANT ALL ON FUNCTION public.capture_inventory_stock_change() TO service_role;


--
-- Name: FUNCTION create_pri_default_roles(); Type: ACL; Schema: public; Owner: -
--

REVOKE ALL ON FUNCTION public.create_pri_default_roles() FROM PUBLIC;


--
-- Name: FUNCTION log_pri_audit(); Type: ACL; Schema: public; Owner: -
--

REVOKE ALL ON FUNCTION public.log_pri_audit() FROM PUBLIC;


--
-- Name: FUNCTION pri_import_sale_with_items(p_supermarket_id bigint, p_external_id text, p_sold_at timestamp with time zone, p_source text, p_items jsonb); Type: ACL; Schema: public; Owner: -
--

REVOKE ALL ON FUNCTION public.pri_import_sale_with_items(p_supermarket_id bigint, p_external_id text, p_sold_at timestamp with time zone, p_source text, p_items jsonb) FROM PUBLIC;
GRANT ALL ON FUNCTION public.pri_import_sale_with_items(p_supermarket_id bigint, p_external_id text, p_sold_at timestamp with time zone, p_source text, p_items jsonb) TO authenticated;
GRANT ALL ON FUNCTION public.pri_import_sale_with_items(p_supermarket_id bigint, p_external_id text, p_sold_at timestamp with time zone, p_source text, p_items jsonb) TO service_role;


--
-- Name: FUNCTION rls_auto_enable(); Type: ACL; Schema: public; Owner: -
--

REVOKE ALL ON FUNCTION public.rls_auto_enable() FROM PUBLIC;


--
-- Name: FUNCTION set_pri_ai_settings_updated_at(); Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON FUNCTION public.set_pri_ai_settings_updated_at() TO anon;
GRANT ALL ON FUNCTION public.set_pri_ai_settings_updated_at() TO authenticated;
GRANT ALL ON FUNCTION public.set_pri_ai_settings_updated_at() TO service_role;


--
-- Name: FUNCTION sync_organization_member_role(); Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON FUNCTION public.sync_organization_member_role() TO anon;
GRANT ALL ON FUNCTION public.sync_organization_member_role() TO authenticated;
GRANT ALL ON FUNCTION public.sync_organization_member_role() TO service_role;


--
-- Name: FUNCTION validate_daily_sales_tenant(); Type: ACL; Schema: public; Owner: -
--

REVOKE ALL ON FUNCTION public.validate_daily_sales_tenant() FROM PUBLIC;


--
-- Name: FUNCTION validate_inventory_tenant(); Type: ACL; Schema: public; Owner: -
--

REVOKE ALL ON FUNCTION public.validate_inventory_tenant() FROM PUBLIC;


--
-- Name: FUNCTION validate_price_history_tenant(); Type: ACL; Schema: public; Owner: -
--

REVOKE ALL ON FUNCTION public.validate_price_history_tenant() FROM PUBLIC;


--
-- Name: FUNCTION validate_sale_item_tenant(); Type: ACL; Schema: public; Owner: -
--

REVOKE ALL ON FUNCTION public.validate_sale_item_tenant() FROM PUBLIC;


--
-- Name: TABLE "Supermarkets"; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public."Supermarkets" TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public."Supermarkets" TO authenticated;


--
-- Name: SEQUENCE "Supermarkets_id_seq"; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public."Supermarkets_id_seq" TO anon;
GRANT ALL ON SEQUENCE public."Supermarkets_id_seq" TO service_role;


--
-- Name: TABLE audit_logs; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.audit_logs TO service_role;
GRANT SELECT ON TABLE public.audit_logs TO authenticated;


--
-- Name: SEQUENCE audit_logs_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.audit_logs_id_seq TO anon;
GRANT ALL ON SEQUENCE public.audit_logs_id_seq TO service_role;


--
-- Name: TABLE csv_imports; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.csv_imports TO service_role;
GRANT SELECT,INSERT,UPDATE ON TABLE public.csv_imports TO authenticated;


--
-- Name: SEQUENCE csv_imports_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.csv_imports_id_seq TO anon;
GRANT ALL ON SEQUENCE public.csv_imports_id_seq TO service_role;


--
-- Name: TABLE daily_sales; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.daily_sales TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.daily_sales TO authenticated;


--
-- Name: SEQUENCE daily_sales_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.daily_sales_id_seq TO anon;
GRANT ALL ON SEQUENCE public.daily_sales_id_seq TO service_role;


--
-- Name: TABLE inventory; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.inventory TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.inventory TO authenticated;


--
-- Name: SEQUENCE inventory_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.inventory_id_seq TO anon;
GRANT ALL ON SEQUENCE public.inventory_id_seq TO service_role;


--
-- Name: TABLE inventory_movements; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.inventory_movements TO service_role;
GRANT SELECT,INSERT ON TABLE public.inventory_movements TO authenticated;


--
-- Name: SEQUENCE inventory_movements_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.inventory_movements_id_seq TO service_role;
GRANT SELECT,USAGE ON SEQUENCE public.inventory_movements_id_seq TO authenticated;


--
-- Name: TABLE organization_members; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.organization_members TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.organization_members TO authenticated;


--
-- Name: SEQUENCE organization_members_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.organization_members_id_seq TO anon;
GRANT ALL ON SEQUENCE public.organization_members_id_seq TO service_role;


--
-- Name: TABLE organizations; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.organizations TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.organizations TO authenticated;


--
-- Name: SEQUENCE organizations_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.organizations_id_seq TO anon;
GRANT ALL ON SEQUENCE public.organizations_id_seq TO service_role;


--
-- Name: TABLE permissions; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.permissions TO service_role;
GRANT SELECT ON TABLE public.permissions TO authenticated;


--
-- Name: SEQUENCE permissions_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.permissions_id_seq TO anon;
GRANT ALL ON SEQUENCE public.permissions_id_seq TO service_role;


--
-- Name: TABLE pri_ai_settings; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.pri_ai_settings TO service_role;
GRANT SELECT,UPDATE ON TABLE public.pri_ai_settings TO authenticated;


--
-- Name: TABLE price_history; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.price_history TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.price_history TO authenticated;


--
-- Name: SEQUENCE price_history_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.price_history_id_seq TO anon;
GRANT ALL ON SEQUENCE public.price_history_id_seq TO service_role;


--
-- Name: TABLE products; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.products TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.products TO authenticated;


--
-- Name: SEQUENCE products_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.products_id_seq TO anon;
GRANT ALL ON SEQUENCE public.products_id_seq TO service_role;


--
-- Name: TABLE profiles; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.profiles TO service_role;
GRANT SELECT,DELETE,UPDATE ON TABLE public.profiles TO authenticated;


--
-- Name: TABLE role_permissions; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.role_permissions TO service_role;
GRANT SELECT,INSERT,DELETE ON TABLE public.role_permissions TO authenticated;


--
-- Name: SEQUENCE role_permissions_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.role_permissions_id_seq TO anon;
GRANT ALL ON SEQUENCE public.role_permissions_id_seq TO service_role;


--
-- Name: TABLE roles; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.roles TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.roles TO authenticated;


--
-- Name: SEQUENCE roles_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.roles_id_seq TO anon;
GRANT ALL ON SEQUENCE public.roles_id_seq TO service_role;


--
-- Name: TABLE sale_items; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.sale_items TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.sale_items TO authenticated;


--
-- Name: SEQUENCE sale_items_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.sale_items_id_seq TO anon;
GRANT ALL ON SEQUENCE public.sale_items_id_seq TO service_role;


--
-- Name: TABLE sales; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.sales TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.sales TO authenticated;


--
-- Name: SEQUENCE sales_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.sales_id_seq TO anon;
GRANT ALL ON SEQUENCE public.sales_id_seq TO service_role;


--
-- Name: TABLE user_access_requests; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.user_access_requests TO service_role;
GRANT SELECT,INSERT ON TABLE public.user_access_requests TO authenticated;


--
-- Name: SEQUENCE user_access_requests_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.user_access_requests_id_seq TO anon;
GRANT ALL ON SEQUENCE public.user_access_requests_id_seq TO authenticated;
GRANT ALL ON SEQUENCE public.user_access_requests_id_seq TO service_role;


--
-- Name: TABLE user_supermarket_access; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON TABLE public.user_supermarket_access TO service_role;
GRANT SELECT,INSERT,DELETE,UPDATE ON TABLE public.user_supermarket_access TO authenticated;


--
-- Name: SEQUENCE user_supermarket_access_id_seq; Type: ACL; Schema: public; Owner: -
--

GRANT ALL ON SEQUENCE public.user_supermarket_access_id_seq TO anon;
GRANT ALL ON SEQUENCE public.user_supermarket_access_id_seq TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: public; Owner: -
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON SEQUENCES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON SEQUENCES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON SEQUENCES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON SEQUENCES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR SEQUENCES; Type: DEFAULT ACL; Schema: public; Owner: -
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON SEQUENCES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON SEQUENCES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON SEQUENCES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON SEQUENCES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR FUNCTIONS; Type: DEFAULT ACL; Schema: public; Owner: -
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON FUNCTIONS TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON FUNCTIONS TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON FUNCTIONS TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON FUNCTIONS TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR FUNCTIONS; Type: DEFAULT ACL; Schema: public; Owner: -
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON FUNCTIONS TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON FUNCTIONS TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON FUNCTIONS TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON FUNCTIONS TO service_role;

-- Stage 6 hardening: future application functions require explicit grants.
ALTER DEFAULT PRIVILEGES FOR ROLE postgres
    REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public
    REVOKE EXECUTE ON FUNCTIONS FROM anon, authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin
    REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public
    REVOKE EXECUTE ON FUNCTIONS FROM anon, authenticated;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: public; Owner: -
--

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON TABLES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON TABLES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON TABLES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT ALL ON TABLES TO service_role;


--
-- Name: DEFAULT PRIVILEGES FOR TABLES; Type: DEFAULT ACL; Schema: public; Owner: -
--

ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON TABLES TO postgres;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON TABLES TO anon;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON TABLES TO authenticated;
ALTER DEFAULT PRIVILEGES FOR ROLE supabase_admin IN SCHEMA public GRANT ALL ON TABLES TO service_role;


--
-- PostgreSQL database dump complete
--

\unrestrict LaSTW0vVdZIOtweQn6hQmbe6glUXIemubqnU3sd8Cy5gSS3LxOA7EQ9aifauHjY
