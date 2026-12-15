import { createClient } from "npm:@supabase/supabase-js@2";

const allowedOrigins = new Set(["https://panama-retail-intelligence.streamlit.app", "https://app.panamaretail.us.ci", "https://panamaretail.us.ci", "https://pri-web-app.abnerballesteros7.workers.dev"]);
const configuredAppUrl = Deno.env.get("PRI_APP_URL");
async function findAuthUserByEmail(admin: any, email: string): Promise<any | null> {
  for (let page = 1; page <= 20; page++) {
    const { data, error } = await admin.auth.admin.listUsers({ page, perPage: 1000 });
    if (error) throw error;
    const users = data?.users ?? [];
    const match = users.find((user: any) => String(user.email ?? "").toLowerCase() === email);
    if (match) return match;
    if (users.length < 1000) return null;
  }
  throw new Error("No se pudo verificar si la cuenta ya existe. Inténtalo nuevamente.");
}

if (configuredAppUrl) {
  try { allowedOrigins.add(new URL(configuredAppUrl).origin); } catch { /* invalid optional URL ignored */ }
}
Deno.serve(async (req: Request) => {
  const origin = req.headers.get("Origin");
  if (origin && !allowedOrigins.has(origin)) {
    return new Response("Origen no autorizado.", { status: 403, headers: { "Vary": "Origin" } });
  }
  const cors = {
    "Access-Control-Allow-Origin": origin ?? "https://app.panamaretail.us.ci",
    "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Vary": "Origin",
  };
  const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), {
    status, headers: { ...cors, "Content-Type": "application/json", "Cache-Control": "no-store" },
  });
  if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
  if (req.method !== "POST") return json({ error: "Método no permitido." }, 405);
  if (!req.headers.get("content-type")?.toLowerCase().includes("application/json")) return json({ error: "Se requiere contenido JSON." }, 415);
  const contentLength = Number(req.headers.get("content-length") ?? "0");
  if (Number.isFinite(contentLength) && contentLength > 32768) return json({ error: "Solicitud demasiado grande." }, 413);

  try {
    const url = Deno.env.get("SUPABASE_URL");
    const anonKey = Deno.env.get("SUPABASE_ANON_KEY");
    const serviceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
    if (!url || !anonKey || !serviceKey) throw new Error("Falta configuración segura de Supabase.");

    const authHeader = req.headers.get("Authorization");
    if (!authHeader?.startsWith("Bearer ")) return json({ error: "Sesión requerida." }, 401);
    const callerClient = createClient(url, anonKey, {
      global: { headers: { Authorization: authHeader } },
      auth: { persistSession: false, autoRefreshToken: false },
    });
    const admin = createClient(url, serviceKey, {
      auth: { persistSession: false, autoRefreshToken: false },
    });
    const { data: authData, error: authError } = await callerClient.auth.getUser();
    if (authError || !authData.user) return json({ error: "La sesión no es válida." }, 401);
    const actorId = authData.user.id;

    const { data: profile, error: profileError } = await admin.from("profiles")
      .select("id,role,is_active").eq("id", actorId).maybeSingle();
    if (profileError || !profile || profile.is_active !== true) {
      return json({ error: "La cuenta no tiene un perfil PRI activo." }, 403);
    }
    const isSuperAdmin = profile.role === "super_admin";
    const rawBody = await req.text();
    if (rawBody.length > 32768) return json({ error: "Solicitud demasiado grande." }, 413);
    let body: any;
    try { body = JSON.parse(rawBody); } catch { return json({ error: "JSON no válido." }, 400); }
    if (!body || typeof body !== "object" || Array.isArray(body)) return json({ error: "Solicitud no válida." }, 400);
    const action = String(body.action ?? "");
    const orgId = Number(body.organization_id);
    if (!Number.isSafeInteger(orgId) || orgId <= 0) return json({ error: "Organización no válida." }, 400);

    async function authorizeOrganization(): Promise<boolean> {
      if (isSuperAdmin) return true;
      const { data: membership, error } = await admin.from("organization_members")
        .select("role,role_id,is_active").eq("organization_id", orgId)
        .eq("user_id", actorId).eq("is_active", true).maybeSingle();
      if (error || !membership || membership.role !== "owner") return false;
      const { data: role } = await admin.from("roles").select("slug")
        .eq("id", membership.role_id).eq("organization_id", orgId).maybeSingle();
      if (role?.slug !== "owner") return false;
      const { data: permissionDef } = await admin.from("permissions").select("id")
        .eq("permission_key", "users.manage").maybeSingle();
      if (!permissionDef) return false;
      const { data: permission } = await admin.from("role_permissions").select("permission_id")
        .eq("role_id", membership.role_id).eq("permission_id", permissionDef.id).maybeSingle();
      if (!permission) return false;
      const { data: org } = await admin.from("organizations").select("is_active")
        .eq("id", orgId).maybeSingle();
      return org?.is_active === true;
    }

    if (!(await authorizeOrganization())) return json({ error: "No tienes autorización para administrar usuarios de esta organización." }, 403);

    if (action === "list") {
      const [{ data: memberships, error: memberError }, { data: orgRoles, error: roleError }, { data: branches, error: branchError }] = await Promise.all([
        admin.from("organization_members").select("id,organization_id,user_id,role,role_id,is_active,created_at")
          .eq("organization_id", orgId).order("created_at", { ascending: false }).limit(2000),
        admin.from("roles").select("id,name,slug,is_system").eq("organization_id", orgId).order("id"),
        admin.from("Supermarkets").select("id,name,is_active").eq("organization_id", orgId).order("id"),
      ]);
      if (memberError || roleError || branchError) throw memberError ?? roleError ?? branchError;
      const memberRows = memberships ?? [];
      const memberByUser = new Map(memberRows.map((m: any) => [m.user_id, m]));
      const [{ data: profiles, error: profilesError }] = await Promise.all([
        memberRows.length
          ? admin.from("profiles").select("id,full_name,role,is_active,created_at").in("id", [...new Set(memberRows.map((m: any) => m.user_id))])
          : Promise.resolve({ data: [], error: null }),
      ]);
      if (profilesError) throw profilesError;
      const profileRows = profiles ?? [];
      const userIds = [...new Set(profileRows.map((p: any) => p.id))];
      const { data: access, error: accessError } = userIds.length && (branches ?? []).length
        ? await admin.from("user_supermarket_access").select("user_id,supermarket_id,is_active")
            .in("user_id", userIds).in("supermarket_id", (branches ?? []).map((b: any) => b.id))
        : { data: [], error: null };
      if (accessError) throw accessError;
      const emailById = new Map<string, string>();
      for (let offset = 0; offset < userIds.length; offset += 25) {
        const batch = userIds.slice(offset, offset + 25);
        const results = await Promise.all(batch.map(async (id: string) => ({ id, result: await admin.auth.admin.getUserById(id) })));
        for (const item of results) if (item.result.data.user?.email) emailById.set(item.id, item.result.data.user.email);
      }
      const users = profileRows.map((p: any) => {
        const membership: any = memberByUser.get(p.id);
        return {
          id: membership?.id ?? 0,
          organization_id: orgId,
          user_id: p.id,
          role: membership?.role ?? p.role ?? "Sin membresía",
          role_id: membership?.role_id ?? 0,
          is_active: membership ? membership.is_active : p.is_active,
          created_at: membership?.created_at ?? p.created_at,
          profile: p,
          email: emailById.get(p.id) ?? "",
          branches: membership
            ? (access ?? []).filter((a: any) => a.user_id === p.id && a.is_active).map((a: any) => a.supermarket_id)
            : [],
        };
      });
      return json({ users, roles: orgRoles ?? [], branches: branches ?? [], is_super_admin: isSuperAdmin });
    }

    if (action === "invite") {
      const { data: orgState, error: orgStateError } = await admin.from("organizations")
        .select("is_active").eq("id", orgId).maybeSingle();
      if (orgStateError) throw orgStateError;
      if (orgState?.is_active !== true) return json({ error: "No puedes invitar usuarios a una organización suspendida." }, 409);

      const fullName = String(body.full_name ?? "").trim();
      const email = String(body.email ?? "").trim().toLowerCase();
      const roleId = Number(body.role_id);
      const branchIds = Array.isArray(body.branch_ids) ? [...new Set(body.branch_ids.map(Number))] : [];
      if (fullName.length < 2 || fullName.length > 120) return json({ error: "El nombre debe tener entre 2 y 120 caracteres." }, 400);
      if (!/^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$/i.test(email)) return json({ error: "Correo electrónico no válido." }, 400);
      if (!Number.isSafeInteger(roleId) || roleId <= 0 || branchIds.length > 500 ||
          branchIds.some((id: number) => !Number.isSafeInteger(id) || id <= 0)) {
        return json({ error: "Rol o sucursal no válidos." }, 400);
      }

      const existingAuthUser = await findAuthUserByEmail(admin, email);
      if (existingAuthUser) {
        const existingUserId = existingAuthUser.id;
        const { data: existingProfile, error: existingProfileError } = await admin.from("profiles")
          .select("id,role,is_active").eq("id", existingUserId).maybeSingle();
        if (existingProfileError) throw existingProfileError;
        if (existingProfile?.is_active === false) {
          return json({ error: "La cuenta existente está suspendida. Un Super Admin debe reactivarla antes de vincularla." }, 409);
        }
        if (existingProfile?.role === "super_admin") {
          return json({ error: "Una cuenta Super Admin no se puede vincular como usuario de una organización." }, 409);
        }
        if (existingProfile) {
          const { error: attachError } = await admin.rpc("pri_attach_existing_user_atomic", {
            p_actor_id: actorId,
            p_organization_id: orgId,
            p_existing_user_id: existingUserId,
            p_role_id: roleId,
            p_branch_ids: branchIds,
          });
          if (attachError) throw attachError;
          return json({ success: true, user_id: existingUserId, existing_user: true });
        }

        const { error: registrationError } = await admin.rpc("pri_register_org_invited_user_atomic", {
          p_actor_id: actorId,
          p_organization_id: orgId,
          p_new_user_id: existingUserId,
          p_full_name: fullName,
          p_email: email,
          p_role_id: roleId,
          p_branch_ids: branchIds,
        });
        if (registrationError) throw registrationError;
        return json({ success: true, user_id: existingUserId, existing_user: true });
      }

      const { data: invitation, error: inviteError } = await admin.auth.admin.inviteUserByEmail(email, {
        data: { full_name: fullName },
        redirectTo: Deno.env.get("PRI_APP_URL") ?? undefined,
      });
      if (inviteError || !invitation.user) throw inviteError ?? new Error("No se pudo crear la invitación.");

      const newUserId = invitation.user.id;
      const { error: registrationError } = await admin.rpc("pri_register_org_invited_user_atomic", {
        p_actor_id: actorId,
        p_organization_id: orgId,
        p_new_user_id: newUserId,
        p_full_name: fullName,
        p_email: email,
        p_role_id: roleId,
        p_branch_ids: branchIds,
      });
      if (registrationError) {
        const { error: cleanupError } = await admin.auth.admin.deleteUser(newUserId);
        if (cleanupError) console.error("Invite compensation failed; orphan Auth user requires review", cleanupError);
        throw registrationError;
      }
      return json({ success: true, user_id: newUserId, existing_user: false });
    }

    if (action === "update_user") {
      const membershipId = Number(body.membership_id);
      const fullName = String(body.full_name ?? "").trim();
      const branchValues = body.branch_ids;
      if (!Number.isSafeInteger(membershipId) || membershipId <= 0) return json({ error: "Membresía no válida." }, 400);
      if (fullName.length < 2 || fullName.length > 120) return json({ error: "El nombre debe tener entre 2 y 120 caracteres." }, 400);
      if (!Array.isArray(branchValues) || branchValues.length > 500) return json({ error: "La selección de sucursales no es válida." }, 400);
      const branchIds = [...new Set(branchValues.map(Number))];
      const roleId = Number(body.role_id);
      if (!Number.isSafeInteger(roleId) || roleId <= 0) return json({ error: "Selecciona un rol válido." }, 400);
      if (branchIds.some((id: number) => !Number.isSafeInteger(id) || id <= 0)) return json({ error: "Una sucursal seleccionada no es válida." }, 400);
      const { error } = await admin.rpc("pri_update_org_member_access_atomic", {
        p_actor_id: actorId,
        p_organization_id: orgId,
        p_membership_id: membershipId,
        p_full_name: fullName,
        p_role_id: roleId,
        p_branch_ids: branchIds,
      });
      if (error) throw error;
      return json({ success: true });
    }

    if (action === "update_role") {
      return json({ error: "Para cambiar un rol, usa Editar datos y asigna las sucursales en la misma operación." }, 409);
    }

    if (action === "remove_member") {
      const membershipId = Number(body.membership_id);
      if (!Number.isSafeInteger(membershipId) || membershipId <= 0) return json({ error: "Membresía no válida." }, 400);
      const { data: membership, error: membershipError } = await admin.from("organization_members")
        .select("id,user_id,role,role_id,is_active").eq("id", membershipId)
        .eq("organization_id", orgId).maybeSingle();
      if (membershipError || !membership) return json({ error: "No se encontró la membresía." }, 404);
      if (membership.user_id === actorId) return json({ error: "No puedes retirar tu propia membresía." }, 403);
      const { data: targetRole, error: targetRoleError } = await admin.from("roles").select("slug")
        .eq("id", membership.role_id).eq("organization_id", orgId).maybeSingle();
      if (targetRoleError) throw targetRoleError;
      if (!isSuperAdmin && targetRole?.slug === "owner") {
        return json({ error: "Solo Super Admin puede retirar una membresía Owner." }, 403);
      }
      const { error } = await admin.rpc("pri_remove_org_member_atomic", {
        p_actor_id: actorId,
        p_organization_id: orgId,
        p_membership_id: membershipId,
      });
      if (error) throw error;
      return json({ success: true, profile_preserved: true, auth_user_preserved: true });
    }

    if (action === "set_membership_active") {
      const membershipId = Number(body.membership_id);
      if (!Number.isSafeInteger(membershipId) || membershipId <= 0) return json({ error: "Membresía no válida." }, 400);
      const { data: membership, error: membershipError } = await admin.from("organization_members")
        .select("id,user_id,role,role_id,is_active").eq("id", membershipId)
        .eq("organization_id", orgId).maybeSingle();
      if (membershipError || !membership) return json({ error: "No se encontró la membresía." }, 404);
      if (membership.user_id === actorId) return json({ error: "No puedes modificar tu propio acceso desde esta pantalla." }, 403);
      const { data: currentRole } = await admin.from("roles").select("slug")
        .eq("id", membership.role_id).eq("organization_id", orgId).maybeSingle();
      if (!isSuperAdmin && currentRole?.slug === "owner") return json({ error: "No puedes administrar la cuenta Owner." }, 403);
      if (typeof body.is_active !== "boolean") return json({ error: "Estado de membresía no válido." }, 400);
      const { error } = await admin.rpc("pri_set_org_member_active_atomic", {
        p_actor_id: actorId,
        p_organization_id: orgId,
        p_membership_id: membershipId,
        p_is_active: body.is_active,
      });
      if (error) throw error;
      return json({ success: true });
    }

    if (action === "set_platform_admin") {
      if (!isSuperAdmin) return json({ error: "Solo un Super Admin puede conceder o retirar privilegios de plataforma." }, 403);
      const userId = String(body.user_id ?? "");
      if (typeof body.enabled !== "boolean") return json({ error: "Estado de Super Admin no válido." }, 400);
      const enabled = body.enabled;
      if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(userId) || userId === actorId) {
        return json({ error: "Usuario no válido o no puedes cambiar tu propio nivel." }, 400);
      }
      const { error } = await admin.rpc("pri_set_platform_admin_atomic", {
        p_actor_id: actorId,
        p_target_user_id: userId,
        p_enabled: enabled,
      });
      if (error) throw error;
      return json({ success: true });
    }

    if (action === "set_profile_active") {
      if (!isSuperAdmin) return json({ error: "Solo el Super Admin puede suspender cuentas globales." }, 403);
      const userId = String(body.user_id ?? "");
      if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(userId) || userId === actorId) {
        return json({ error: "Usuario no válido o no puedes suspender tu propia cuenta." }, 400);
      }
      if (typeof body.is_active !== "boolean") return json({ error: "Estado de cuenta no válido." }, 400);
      const { error } = await admin.rpc("pri_set_profile_active_atomic", {
        p_actor_id: actorId,
        p_target_user_id: userId,
        p_is_active: body.is_active,
      });
      if (error) throw error;
      return json({ success: true });
    }

    return json({ error: "Acción no reconocida." }, 400);
  } catch (error) {
    console.error("manage-organization-users failed", error);
    return json({ error: "No se pudo completar la operación. Verifica los datos e inténtalo nuevamente." }, 400);
  }
});

async function writeAudit(admin: any, actorId: string, orgId: number, userId: string, action: string, oldValues: unknown, newValues: unknown, tableName = "organization_members"): Promise<string | null> {
  try {
    const { data: branch, error: branchError } = await admin.from("Supermarkets").select("id").eq("organization_id", orgId).order("id").limit(1).maybeSingle();
    if (branchError) return `No se pudo determinar la sucursal para auditoría: ${branchError.message}`;
    const { error } = await admin.from("audit_logs").insert({
      supermarket_id: branch?.id ?? null, user_id: actorId, action,
      table_name: tableName, record_id: userId,
      old_values: oldValues, new_values: newValues,
    });
    return error ? `La operación se aplicó, pero no se pudo guardar su auditoría: ${error.message}` : null;
  } catch (error) {
    return `La operación se aplicó, pero falló la auditoría: ${error instanceof Error ? error.message : "error desconocido"}`;
  }
}
