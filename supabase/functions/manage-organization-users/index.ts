import { createClient } from "npm:@supabase/supabase-js@2";

const cors = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), {
  status, headers: { ...cors, "Content-Type": "application/json" },
});
const allowedRoles = new Set(["owner", "manager", "analyst", "employee"]);
const ownerRoles = new Set(["manager", "analyst", "employee"]);

async function ensureNotLastOwner(admin: any, userId: string, orgId: number) {
  const { data, error } = await admin.from("organization_members")
    .select("user_id").eq("organization_id", orgId).eq("role", "owner").eq("is_active", true);
  if (error) throw error;
  const otherIds = [...new Set((data ?? []).map((row: any) => row.user_id).filter((id: string) => id !== userId))];
  if (!otherIds.length) throw new Error("No puedes retirar o suspender al último Owner activo. Asigna otro Owner primero.");
  const { data: activeProfiles, error: profileError } = await admin.from("profiles")
    .select("id").in("id", otherIds).eq("is_active", true);
  if (profileError) throw profileError;
  if (!(activeProfiles ?? []).length) {
    throw new Error("No puedes retirar o suspender al último Owner activo. Asigna otro Owner primero.");
  }
}

async function ensureNotLastSuperAdmin(admin: any, userId: string) {
  const { count, error } = await admin.from("profiles").select("id", { count: "exact", head: true })
    .eq("role", "super_admin").eq("is_active", true);
  if (error) throw error;
  if ((count ?? 0) <= 1) throw new Error("No puedes retirar o suspender al último Super Admin activo.");
}

Deno.serve(async (req: Request) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: cors });
  if (req.method !== "POST") return json({ error: "Método no permitido." }, 405);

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
    const body = await req.json();
    const action = String(body.action ?? "");
    const orgId = Number(body.organization_id);
    if (!Number.isSafeInteger(orgId) || orgId <= 0) return json({ error: "Organización no válida." }, 400);

    async function authorizeOrganization(): Promise<boolean> {
      if (isSuperAdmin) return true;
      const { data: membership, error } = await admin.from("organization_members")
        .select("role,role_id,is_active").eq("organization_id", orgId)
        .eq("user_id", actorId).eq("is_active", true).maybeSingle();
      if (error || !membership || membership.role !== "owner" || profile.role !== "owner") return false;
      const { data: role } = await admin.from("roles").select("slug")
        .eq("id", membership.role_id).eq("organization_id", orgId).maybeSingle();
      if (role?.slug !== "owner") return false;
      const { data: permissionDef } = await admin.from("permissions").select("id")
        .eq("permission_key", "organization.manage").maybeSingle();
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
        isSuperAdmin
          ? admin.from("profiles").select("id,full_name,role,is_active,created_at").order("created_at", { ascending: false }).limit(2000)
          : memberRows.length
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
      const { data: orgState, error: orgStateError } = await admin.from("organizations").select("is_active").eq("id", orgId).maybeSingle();
      if (orgStateError) throw orgStateError;
      if (orgState?.is_active !== true) return json({ error: "No puedes invitar usuarios a una organización suspendida." }, 409);
      const fullName = String(body.full_name ?? "").trim();
      const email = String(body.email ?? "").trim().toLowerCase();
      const roleId = Number(body.role_id);
      const branchIds = Array.isArray(body.branch_ids) ? [...new Set(body.branch_ids.map(Number))] : [];
      if (fullName.length < 2 || fullName.length > 120) return json({ error: "El nombre debe tener entre 2 y 120 caracteres." }, 400);
      if (!/^[A-Z0-9._%+-]+@[A-Z0-9.-]+\\.[A-Z]{2,}$/i.test(email)) return json({ error: "Correo electrónico no válido." }, 400);
      if (!Number.isSafeInteger(roleId) || roleId <= 0 || branchIds.some((id: number) => !Number.isSafeInteger(id) || id <= 0)) return json({ error: "Rol o sucursal no válidos." }, 400);
      const { data: role } = await admin.from("roles").select("id,slug")
        .eq("id", roleId).eq("organization_id", orgId).maybeSingle();
      if (!role || !allowedRoles.has(role.slug) || (!isSuperAdmin && !ownerRoles.has(role.slug))) {
        return json({ error: "No puedes asignar ese rol." }, 403);
      }
      if (role.slug !== "owner" && branchIds.length === 0) return json({ error: "Asigna al menos una sucursal activa." }, 400);
      const { data: selectedBranches, error: branchError } = branchIds.length
        ? await admin.from("Supermarkets").select("id").eq("organization_id", orgId).eq("is_active", true).in("id", branchIds)
        : { data: [], error: null };
      if (branchError) throw branchError;
      if ((selectedBranches ?? []).length !== branchIds.length) return json({ error: "Una sucursal no pertenece a esta organización o está inactiva." }, 400);
      const { data: invitation, error: inviteError } = await admin.auth.admin.inviteUserByEmail(email, {
        data: { full_name: fullName },
        redirectTo: Deno.env.get("PRI_APP_URL") ?? undefined,
      });
      if (inviteError || !invitation.user) throw inviteError ?? new Error("Supabase Auth no devolvió el usuario invitado.");
      const newUserId = invitation.user.id;
      try {
        const { error: pError } = await admin.from("profiles").insert({
          id: newUserId, full_name: fullName, role: role.slug, is_active: true,
          supermarket_id: branchIds[0] ?? null,
        });
        if (pError) throw pError;
        const { error: mError } = await admin.from("organization_members").insert({
          organization_id: orgId, user_id: newUserId, role: role.slug, role_id: roleId, is_active: true,
        });
        if (mError) throw mError;
        if (branchIds.length) {
          const { error: aError } = await admin.from("user_supermarket_access").insert(
            branchIds.map((id: number) => ({ user_id: newUserId, supermarket_id: id, is_active: true })),
          );
          if (aError) throw aError;
        }
        const auditWarning = await writeAudit(admin, actorId, orgId, newUserId, "INVITE", null, { email, role: role.slug, branch_ids: branchIds });
        return json({ success: true, user_id: newUserId, ...(auditWarning ? { audit_warning: auditWarning } : {}) });
      } catch (error) {
        await admin.from("user_supermarket_access").delete().eq("user_id", newUserId);
        await admin.from("organization_members").delete().eq("user_id", newUserId);
        await admin.from("profiles").delete().eq("id", newUserId);
        await admin.auth.admin.deleteUser(newUserId);
        throw error;
      }
    }

    if (action === "update_user") {
      const membershipId = Number(body.membership_id);
      const fullName = String(body.full_name ?? "").trim();
      const branchValues = body.branch_ids;
      if (!Number.isSafeInteger(membershipId) || membershipId <= 0) return json({ error: "Membresía no válida." }, 400);
      if (fullName.length < 2 || fullName.length > 120) return json({ error: "El nombre debe tener entre 2 y 120 caracteres." }, 400);
      if (!Array.isArray(branchValues) || branchValues.length > 500) return json({ error: "La selección de sucursales no es válida." }, 400);
      const branchIds = [...new Set(branchValues.map(Number))];
      if (branchIds.some((id: number) => !Number.isSafeInteger(id) || id <= 0)) return json({ error: "Una sucursal seleccionada no es válida." }, 400);
      const { data: membership, error: membershipError } = await admin.from("organization_members")
        .select("id,user_id,role,is_active").eq("id", membershipId).eq("organization_id", orgId).maybeSingle();
      if (membershipError || !membership) return json({ error: "No se encontró la membresía." }, 404);
      if (membership.user_id === actorId) return json({ error: "No puedes editar tu propia cuenta desde esta pantalla." }, 403);
      if (!isSuperAdmin && membership.role === "owner") return json({ error: "No puedes editar la cuenta Owner." }, 403);
      const { data: selectedBranches, error: branchError } = branchIds.length
        ? await admin.from("Supermarkets").select("id").eq("organization_id", orgId).eq("is_active", true).in("id", branchIds)
        : { data: [], error: null };
      if (branchError) throw branchError;
      if (membership.role !== "owner" && (branchIds.length === 0 || (selectedBranches ?? []).length !== branchIds.length)) {
        return json({ error: "Asigna al menos una sucursal activa de esta organización." }, 400);
      }
      const { data: profile, error: profileError } = await admin.from("profiles")
        .select("full_name").eq("id", membership.user_id).single();
      if (profileError || !profile) throw new Error("No se pudo cargar el perfil del usuario.");
      const { error: updateProfileError } = await admin.from("profiles")
        .update({ full_name: fullName, updated_at: new Date().toISOString() }).eq("id", membership.user_id);
      if (updateProfileError) throw updateProfileError;

      if (membership.role !== "owner") {
        const { data: organizationBranches, error: organizationBranchesError } = await admin.from("Supermarkets")
          .select("id").eq("organization_id", orgId);
        if (organizationBranchesError) throw organizationBranchesError;
        const orgBranchIds = (organizationBranches ?? []).map((b: any) => b.id);
        const { data: existingAccess, error: existingAccessError } = await admin.from("user_supermarket_access")
          .select("supermarket_id").eq("user_id", membership.user_id).in("supermarket_id", orgBranchIds);
        if (existingAccessError) throw existingAccessError;
        const existingIds = (existingAccess ?? []).map((a: any) => a.supermarket_id);
        const toDeactivate = existingIds.filter((id: number) => !branchIds.includes(id));
        if (toDeactivate.length) {
          const { error: deactivateError } = await admin.from("user_supermarket_access")
            .update({ is_active: false }).eq("user_id", membership.user_id).in("supermarket_id", toDeactivate);
          if (deactivateError) throw deactivateError;
        }
        if (branchIds.length) {
          const { error: upsertError } = await admin.from("user_supermarket_access").upsert(
            branchIds.map((id: number) => ({ user_id: membership.user_id, supermarket_id: id, is_active: true })),
            { onConflict: "user_id,supermarket_id" },
          );
          if (upsertError) throw upsertError;
        }
      }
      const auditWarning = await writeAudit(admin, actorId, orgId, membership.user_id, "UPDATE_USER",
        { full_name: profile.full_name }, { full_name: fullName, branch_ids: membership.role === "owner" ? "all" : branchIds });
      return json({ success: true, ...(auditWarning ? { audit_warning: auditWarning } : {}) });
    }

    if (action === "update_role" || action === "set_membership_active") {
      const membershipId = Number(body.membership_id);
      if (!Number.isSafeInteger(membershipId) || membershipId <= 0) return json({ error: "Membresía no válida." }, 400);
      const { data: membership, error: membershipError } = await admin.from("organization_members")
        .select("id,user_id,role,role_id,is_active").eq("id", membershipId)
        .eq("organization_id", orgId).maybeSingle();
      if (membershipError || !membership) return json({ error: "No se encontró la membresía." }, 404);
      if (membership.user_id === actorId) return json({ error: "No puedes modificar tu propio rol o acceso desde esta pantalla." }, 403);
      const { data: currentRole } = await admin.from("roles").select("slug")
        .eq("id", membership.role_id).maybeSingle();
      if (!isSuperAdmin && currentRole?.slug === "owner") return json({ error: "No puedes administrar la cuenta Owner." }, 403);
      if (action === "update_role") {
        const nextRoleId = Number(body.role_id);
        const { data: nextRole } = await admin.from("roles").select("id,slug")
          .eq("id", nextRoleId).eq("organization_id", orgId).maybeSingle();
        if (!nextRole || !allowedRoles.has(nextRole.slug) || (!isSuperAdmin && !ownerRoles.has(nextRole.slug))) return json({ error: "No puedes asignar ese rol." }, 403);
        if (membership.role === "owner" && nextRole.slug !== "owner") await ensureNotLastOwner(admin, membership.user_id, orgId);
        const { data: targetProfile, error: targetProfileError } = await admin.from("profiles")
          .select("role").eq("id", membership.user_id).single();
        if (targetProfileError || !targetProfile) throw new Error("No se pudo cargar el perfil del usuario.");
        if (targetProfile.role !== "super_admin") {
          const { data: otherMemberships, error: otherError } = await admin.from("organization_members")
            .select("id,role").eq("user_id", membership.user_id).eq("is_active", true);
          if (otherError) throw otherError;
          if ((otherMemberships ?? []).some((m: any) => m.id !== membershipId && m.role !== nextRole.slug)) {
            return json({ error: "Este usuario tiene otro rol activo en otra organización. El modelo actual requiere un rol global coherente para sus membresías." }, 409);
          }
        }
        const { error } = await admin.from("organization_members").update({ role: nextRole.slug, role_id: nextRoleId, updated_at: new Date().toISOString() }).eq("id", membershipId);
        if (error) throw error;
        // Do not demote a platform Super Admin when only changing an organization membership.
        if (targetProfile.role !== "super_admin") {
          const { error: profileUpdateError } = await admin.from("profiles")
            .update({ role: nextRole.slug, updated_at: new Date().toISOString() }).eq("id", membership.user_id);
          if (profileUpdateError) throw profileUpdateError;
        }
        const auditWarning = await writeAudit(admin, actorId, orgId, membership.user_id, "UPDATE_ROLE", { role: membership.role }, { role: nextRole.slug });
        if (auditWarning) return json({ success: true, audit_warning: auditWarning });
      } else {
        const nextActive = body.is_active === true;
        if (!nextActive && membership.role === "owner") await ensureNotLastOwner(admin, membership.user_id, orgId);
        const { error } = await admin.from("organization_members").update({ is_active: nextActive, updated_at: new Date().toISOString() }).eq("id", membershipId);
        if (error) throw error;
        // Keep the original branch assignments intact. Membership status already gates access;
        // reactivating must not grant branches that were never assigned.
        const auditWarning = await writeAudit(admin, actorId, orgId, membership.user_id, nextActive ? "ACTIVATE_MEMBERSHIP" : "SUSPEND_MEMBERSHIP", { is_active: membership.is_active }, { is_active: nextActive });
        if (auditWarning) return json({ success: true, audit_warning: auditWarning });
      }
      return json({ success: true });
    }

    if (action === "set_platform_admin") {
      if (!isSuperAdmin) return json({ error: "Solo un Super Admin puede conceder o retirar privilegios de plataforma." }, 403);
      const userId = String(body.user_id ?? "");
      const enabled = body.enabled === true;
      if (!userId || userId === actorId) return json({ error: "No puedes cambiar tu propio nivel de Super Admin desde este panel." }, 400);
      const { data: target, error: targetError } = await admin.from("profiles").select("role,is_active").eq("id", userId).maybeSingle();
      if (targetError || !target) return json({ error: "No se encontró el perfil." }, 404);
      if (enabled && target.is_active !== true) return json({ error: "Solo puedes conceder privilegios a una cuenta activa." }, 409);
      if (target.role === "super_admin" && !enabled) await ensureNotLastSuperAdmin(admin, userId);
      let nextRole = "super_admin";
      if (!enabled) {
        const { data: targetMemberships, error: membershipError } = await admin.from("organization_members")
          .select("organization_id,role").eq("user_id", userId).eq("is_active", true).order("organization_id");
        if (membershipError) throw membershipError;
        const roles = [...new Set((targetMemberships ?? []).map((m: any) => m.role))];
        if (roles.length > 1) return json({ error: "Esta cuenta tiene roles distintos en varias organizaciones. Revisa su identidad antes de retirar Super Admin." }, 409);
        nextRole = roles[0] ?? "employee";
        for (const membership of targetMemberships ?? []) {
          if (membership.role === "owner") await ensureNotLastOwner(admin, userId, membership.organization_id);
        }
      }
      const { error } = await admin.from("profiles").update({ role: enabled ? "super_admin" : nextRole, updated_at: new Date().toISOString() }).eq("id", userId);
      if (error) throw error;
      const auditWarning = await writeAudit(admin, actorId, orgId, userId, enabled ? "GRANT_SUPER_ADMIN" : "REVOKE_SUPER_ADMIN",
        { role: target.role }, { role: enabled ? "super_admin" : nextRole }, "profiles");
      return json({ success: true, ...(auditWarning ? { audit_warning: auditWarning } : {}) });
    }

    if (action === "set_profile_active") {
      if (!isSuperAdmin) return json({ error: "Solo el Super Admin puede suspender cuentas globales." }, 403);
      const userId = String(body.user_id ?? "");
      if (!userId || userId === actorId) return json({ error: "No puedes suspender tu propia cuenta desde este panel." }, 400);
      const nextActive = body.is_active === true;
      const { data: target } = await admin.from("profiles").select("role,is_active").eq("id", userId).maybeSingle();
      if (!target) return json({ error: "No se encontró el perfil." }, 404);
      if (target.role === "super_admin" && !nextActive) await ensureNotLastSuperAdmin(admin, userId);
      if (!nextActive) {
        const { data: ownerMemberships, error: ownerError } = await admin.from("organization_members")
          .select("organization_id").eq("user_id", userId).eq("role", "owner").eq("is_active", true);
        if (ownerError) throw ownerError;
        for (const membership of ownerMemberships ?? []) await ensureNotLastOwner(admin, userId, membership.organization_id);
      }
      const { error } = await admin.from("profiles").update({ is_active: nextActive, updated_at: new Date().toISOString() }).eq("id", userId);
      if (error) throw error;
      const auditWarning = await writeAudit(admin, actorId, orgId, userId, nextActive ? "ACTIVATE_PROFILE" : "SUSPEND_PROFILE", { is_active: target.is_active }, { is_active: nextActive }, "profiles");
      return json({ success: true, ...(auditWarning ? { audit_warning: auditWarning } : {}) });
    }

    return json({ error: "Acción no reconocida." }, 400);
  } catch (error) {
    return json({ error: error instanceof Error ? error.message : "No se pudo completar la operación." }, 400);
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
