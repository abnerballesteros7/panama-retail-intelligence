import type { User } from "@supabase/supabase-js";
import { supabase } from "./supabase";

export type Organization = {
  id: number;
  name: string;
  slug: string | null;
  contact_email: string | null;
  is_active: boolean;
  deleted_at?: string | null;
};
export type Branch = {
  id: number;
  name: string;
  organization_id: number;
  contact_email: string | null;
  is_active: boolean;
};
export type OrganizationRole = {
  organization_id: number;
  organization_name: string;
  role_id: number;
  role_name: string;
  role_slug: string;
};
export type Principal = {
  user_id: string;
  email: string;
  full_name: string;
  platform_role: string;
  role_label: string;
  is_super_admin: boolean;
  needs_organization_setup: boolean;
  organizations: Organization[];
  branches: Branch[];
  organization_roles: OrganizationRole[];
  permissions_by_branch: Record<string, string[]>;
  permissions_by_organization: Record<string, string[]>;
  enabled_modules_by_organization: Record<string, string[]>;
};

const ORG_PERMISSIONS = new Set(["organization.manage", "branches.manage", "roles.manage"]);
const ROLE_LABELS: Record<string, string> = {
  super_admin: "Super Admin", owner: "Owner", manager: "Manager",
  analyst: "Analyst", employee: "Employee",
};

function fail(message: string): never { throw new Error(message); }

async function allRows<T>(table: string, columns: string, configure?: (query: any) => any): Promise<T[]> {
  if (!supabase) return fail("La conexión de PRI no está configurada.");
  const result: T[] = [];
  const pageSize = 1000;
  for (let from = 0; ; from += pageSize) {
    let query = supabase.from(table).select(columns);
    if (configure) query = configure(query);
    const { data, error } = await query.range(from, from + pageSize - 1);
    if (error) {
      const code = error.code ? ` (${error.code})` : "";
      throw new Error(`No se pudo consultar ${table}${code}. Comprueba la conexión y los permisos de tu cuenta.`);
    }
    const rows = (data ?? []) as T[];
    result.push(...rows);
    if (rows.length < pageSize) break;
    if (result.length > 100000) fail("El alcance de la cuenta supera el límite seguro de consulta.");
  }
  return result;
}

export async function resolvePrincipal(user: User): Promise<Principal> {
  if (!supabase) return fail("La conexión de PRI no está configurada.");
  const { data: profile, error: profileError } = await supabase.from("profiles")
    .select("id,full_name,role,is_active").eq("id", user.id).maybeSingle();
  if (profileError) {
    const code = profileError.code ? ` (${profileError.code})` : "";
    return fail(`No se pudo consultar tu perfil PRI${code}. Comprueba tu conexión e inténtalo nuevamente.`);
  }
  if (!profile || profile.id !== user.id)
    return fail("Tu cuenta se autenticó, pero todavía no encontramos su perfil PRI. Espera unos segundos y reintenta; si persiste, soporte debe revisar la sincronización del perfil.");
  if (profile.is_active !== true)
    return fail("Tu perfil PRI está desactivado. Un administrador debe revisar el estado de la cuenta.");
  const platformRole = String(profile.role ?? "").trim().toLowerCase();
  if (!ROLE_LABELS[platformRole]) return fail("El rol de plataforma no es válido.");

  const principal: Principal = {
    user_id: user.id, email: user.email ?? "", full_name: profile.full_name || "Usuario PRI",
    platform_role: platformRole, role_label: ROLE_LABELS[platformRole],
    is_super_admin: platformRole === "super_admin", needs_organization_setup: false, organizations: [], branches: [],
    organization_roles: [], permissions_by_branch: {}, permissions_by_organization: {}, enabled_modules_by_organization: {},
  };
  if (principal.is_super_admin) {
    const organizations = await allRows<Organization>(
      "organizations", "id,name,slug,contact_email,is_active,deleted_at",
      q => q.is("deleted_at", null).order("id")
    );
    const branches = organizations.length ? await allRows<Branch>(
      "Supermarkets", "id,name,organization_id,contact_email,is_active",
      q => q.in("organization_id", organizations.map(o => o.id)).order("id")
    ) : [];
    principal.organizations = organizations;
    principal.branches = branches;
    const moduleRows = organizations.length ? await allRows<{organization_id:number;module_key:string;is_enabled:boolean}>(
      "organization_modules", "organization_id,module_key,is_enabled", q => q.in("organization_id", organizations.map(o => o.id))
    ) : [];
    for (const org of organizations) principal.enabled_modules_by_organization[String(org.id)] = [];
    for (const row of moduleRows) {
      if (!principal.enabled_modules_by_organization[String(row.organization_id)] || !["retail_core","foodtrace","pri_intelligence"].includes(row.module_key))
        return fail("La configuración de módulos contiene datos no válidos.");
      if (row.is_enabled === true) principal.enabled_modules_by_organization[String(row.organization_id)].push(row.module_key);
    }
    return principal;
  }

  const memberships = await allRows<{organization_id:number;role_id:number;is_active:boolean}>(
    "organization_members", "organization_id,role_id,is_active",
    q => q.eq("user_id", user.id).eq("is_active", true).order("organization_id").order("role_id"));
  if (!memberships.length) {
    // New self-registered accounts start as Owner and must create their
    // first organization. Keep employee here only for legacy onboarding
    // accounts created before the Owner-first signup migration.
    if (platformRole === "owner") {
      principal.role_label = "Owner";
      principal.needs_organization_setup = true;
      return principal;
    }
    return fail("No tienes una membresía activa en PRI.");
  }
  if (memberships.some(m => m.organization_id == null || m.role_id == null))
    return fail("Una membresía activa no tiene organización o rol válido.");

  const orgIds = [...new Set(memberships.map(m => m.organization_id))];
  const roleIds = [...new Set(memberships.map(m => m.role_id))];
  const [organizations, roles] = await Promise.all([
    allRows<Organization>("organizations", "id,name,slug,contact_email,is_active,deleted_at", q => q.in("id", orgIds).is("deleted_at", null).order("id")),
    allRows<{id:number;organization_id:number;name:string;slug:string}>(
      "roles", "id,organization_id,name,slug", q => q.in("id", roleIds).order("id")),
  ]);
  const activeOrganizations = organizations.filter(o => o.is_active === true);
  const activeOrgIds = new Set(activeOrganizations.map(o => o.id));
  const roleById = new Map(roles.map(r => [r.id, r]));
  for (const membership of memberships) {
    const role = roleById.get(membership.role_id);
    if (!role || role.organization_id !== membership.organization_id)
      return fail("No se pudo validar la correspondencia entre tu membresía y tu rol.");
  }
  const activeMemberships = memberships.filter(m => activeOrgIds.has(m.organization_id));
  if (!activeMemberships.length) return fail("No tienes organizaciones activas en PRI.");
  const roleByOrg = new Map<number, (typeof roles)[number]>();
  for (const m of activeMemberships) roleByOrg.set(m.organization_id, roleById.get(m.role_id)!);
  principal.organization_roles = [...roleByOrg.entries()].map(([organization_id, role]) => ({
    organization_id, organization_name: activeOrganizations.find(o => o.id === organization_id)?.name ?? "",
    role_id: role.id, role_name: role.name, role_slug: role.slug,
  }));
  // The profile role is only the platform/onboarding role. Once memberships
  // exist, expose the effective organization role instead of the technical
  // initial "employee" value.
  const effectiveRoleSlugs = [...new Set(principal.organization_roles.map(role => role.role_slug))];
  principal.role_label = effectiveRoleSlugs.length === 1
    ? (ROLE_LABELS[effectiveRoleSlugs[0]] ?? principal.organization_roles[0].role_name)
    : effectiveRoleSlugs.length > 1 ? "Acceso multi-organización" : principal.role_label;

  const [allBranches, access, rolePermissions] = await Promise.all([
    allRows<Branch>("Supermarkets", "id,name,organization_id,contact_email,is_active",
      q => q.eq("is_active", true).in("organization_id", [...activeOrgIds]).order("id")),
    allRows<{supermarket_id:number}>("user_supermarket_access", "supermarket_id",
      q => q.eq("user_id", user.id).eq("is_active", true).order("supermarket_id")),
    allRows<{role_id:number;permission_id:number}>("role_permissions", "role_id,permission_id",
      q => q.in("role_id", [...new Set(activeMemberships.map(m => m.role_id))]).order("role_id").order("permission_id")),
  ]);
  const ownerOrgIds = new Set([...roleByOrg.entries()].filter(([,r]) => r.slug === "owner").map(([id]) => id));
  const assignedBranchIds = new Set(access.map(a => a.supermarket_id));
  principal.organizations = activeOrganizations;
  principal.branches = allBranches.filter(b => ownerOrgIds.has(b.organization_id) || assignedBranchIds.has(b.id));

  const permissionIds = [...new Set(rolePermissions.map(p => p.permission_id))];
  const permissionRows = permissionIds.length
    ? await allRows<{id:number;permission_key:string}>("permissions", "id,permission_key", q => q.in("id", permissionIds).order("id"))
    : [];
  const permissionById = new Map(permissionRows.map(p => [p.id, p.permission_key]));
  const permissionsByRole = new Map<number, Set<string>>();
  for (const row of rolePermissions) {
    const key = permissionById.get(row.permission_id);
    if (key) {
      if (!permissionsByRole.has(row.role_id)) permissionsByRole.set(row.role_id, new Set());
      permissionsByRole.get(row.role_id)!.add(key);
    }
  }
  for (const org of activeOrganizations) {
    const role = roleByOrg.get(org.id);
    const keys = permissionsByRole.get(role?.id ?? -1) ?? new Set<string>();
    principal.permissions_by_organization[String(org.id)] = [...keys].filter(k => ORG_PERMISSIONS.has(k)).sort();
  }
  for (const branch of principal.branches) {
    const role = roleByOrg.get(branch.organization_id);
    const keys = permissionsByRole.get(role?.id ?? -1) ?? new Set<string>();
    principal.permissions_by_branch[String(branch.id)] = [...keys].filter(k => !ORG_PERMISSIONS.has(k)).sort();
  }
  const moduleRows = await allRows<{organization_id:number;module_key:string;is_enabled:boolean}>(
    "organization_modules", "organization_id,module_key,is_enabled", q => q.in("organization_id", [...activeOrgIds])
  );
  for (const org of activeOrganizations) principal.enabled_modules_by_organization[String(org.id)] = [];
  for (const row of moduleRows) {
    if (!principal.enabled_modules_by_organization[String(row.organization_id)] || !["retail_core","foodtrace","pri_intelligence"].includes(row.module_key))
      return fail("La configuración de módulos contiene datos no válidos.");
    if (row.is_enabled === true) principal.enabled_modules_by_organization[String(row.organization_id)].push(row.module_key);
  }
  return principal;
}

export function can(principal: Principal, permission: string, scope: {branchId?: number; organizationId?: number}): boolean {
  if (!principal || !permission || (scope.branchId != null && scope.organizationId != null)) return false;
  if (principal.is_super_admin) return true;
  if (scope.branchId != null) {
    if (!principal.branches.some(b => b.id === scope.branchId)) return false;
    return principal.permissions_by_branch[String(scope.branchId)]?.includes(permission) ?? false;
  }
  if (scope.organizationId != null) {
    if (!ORG_PERMISSIONS.has(permission) || !principal.organizations.some(o => o.id === scope.organizationId)) return false;
    return principal.permissions_by_organization[String(scope.organizationId)]?.includes(permission) ?? false;
  }
  return false;
}
