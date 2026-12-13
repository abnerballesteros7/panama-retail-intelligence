import { useEffect, useMemo, useState } from "react";
import { Activity, Blocks, RefreshCw, Search, ShieldCheck, Users, AlertCircle } from "lucide-react";
import { supabase } from "../lib/supabase";
import type { Organization, Branch } from "../lib/workspace";

type ProfileRow = { id: string; full_name: string | null; role: string | null; is_active: boolean; created_at: string };
type MembershipRow = { id: number; organization_id: number; user_id: string; role: string | null; role_id: number | null; is_active: boolean; created_at: string };
type ModuleRow = { organization_id: number; module_key: string; is_enabled: boolean; updated_at: string | null };
type AuditRow = { id: number; supermarket_id: number | null; user_id: string | null; action: string; table_name: string; record_id: string | null; created_at: string };
type PermissionRow = { id: number; permission_key: string; description: string | null };
type RoleRow = { id: number; organization_id: number; name: string; slug: string; is_system: boolean };

const dateTime = (value: string) => new Intl.DateTimeFormat("es-PA", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
const roleName = (role: string | null) => ({ super_admin: "Super Admin", owner: "Owner", manager: "Manager", analyst: "Analyst", employee: "Employee" }[String(role ?? "").toLowerCase()] ?? role ?? "Sin rol");
const moduleName = (key: string) => ({ retail_core: "Retail Core", foodtrace: "FoodTrace", pri_intelligence: "PRI Intelligence" }[key] ?? key);

export function SuperAdminDataCenter({ section, organizations, branches }: { section: string; organizations: Organization[]; branches: Branch[] }) {
  const [profiles, setProfiles] = useState<ProfileRow[]>([]);
  const [memberships, setMemberships] = useState<MembershipRow[]>([]);
  const [modules, setModules] = useState<ModuleRow[]>([]);
  const [audit, setAudit] = useState<AuditRow[]>([]);
  const [roles, setRoles] = useState<RoleRow[]>([]);
  const [permissions, setPermissions] = useState<PermissionRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [activeOnly, setActiveOnly] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    let alive = true;
    async function load() {
      if (!supabase) { setError("La conexión de PRI no está configurada."); setLoading(false); return; }
      setLoading(true); setError("");
      try {
        const [p, m, e, a, r, perm] = await Promise.all([
          supabase.from("profiles").select("id,full_name,role,is_active,created_at").order("created_at", { ascending: false }).limit(500),
          supabase.from("organization_members").select("id,organization_id,user_id,role,role_id,is_active,created_at").order("created_at", { ascending: false }).limit(1000),
          supabase.from("organization_modules").select("organization_id,module_key,is_enabled,updated_at").order("organization_id"),
          supabase.from("audit_logs").select("id,supermarket_id,user_id,action,table_name,record_id,created_at").order("created_at", { ascending: false }).limit(300),
          supabase.from("roles").select("id,organization_id,name,slug,is_system").order("organization_id").limit(1000),
          supabase.from("permissions").select("id,permission_key,description").order("permission_key").limit(500),
        ]);
        const failed = [p,m,e,a,r,perm].find(x => x.error);
        if (failed?.error) throw failed.error;
        if (!alive) return;
        setProfiles((p.data ?? []) as ProfileRow[]);
        setMemberships((m.data ?? []) as MembershipRow[]);
        setModules((e.data ?? []) as ModuleRow[]);
        setAudit((a.data ?? []) as AuditRow[]);
        setRoles((r.data ?? []) as RoleRow[]);
        setPermissions((perm.data ?? []) as PermissionRow[]);
      } catch (cause) {
        if (alive) setError(cause instanceof Error ? cause.message : "No se pudieron consultar los datos administrativos.");
      } finally { if (alive) setLoading(false); }
    }
    void load();
    return () => { alive = false; };
  }, [reload]);

  const orgName = (id: number) => organizations.find(x => x.id === id)?.name ?? "Organización #" + id;
  const branchName = (id: number | null) => id == null ? "Evento global" : branches.find(x => x.id === id)?.name ?? "Sucursal #" + id;
  const userName = (id: string | null) => id ? profiles.find(x => x.id === id)?.full_name || "Usuario " + id.slice(0,8) : "Sistema";
  const needle = query.trim().toLocaleLowerCase("es");
  const filteredProfiles = useMemo(() => profiles.filter(p => (!activeOnly || p.is_active) && (!needle || [p.full_name,p.role,p.id].some(v => String(v ?? "").toLocaleLowerCase("es").includes(needle)))), [profiles, activeOnly, needle]);
  const filteredMemberships = useMemo(() => memberships.filter(m => (!activeOnly || m.is_active) && (!needle || [userName(m.user_id),orgName(m.organization_id),m.role,String(m.user_id)].some(v => String(v ?? "").toLocaleLowerCase("es").includes(needle)))), [memberships, activeOnly, needle, profiles, organizations]);
  const filteredAudit = useMemo(() => audit.filter(a => !needle || [a.action,a.table_name,a.record_id,userName(a.user_id),branchName(a.supermarket_id)].some(v => String(v ?? "").toLocaleLowerCase("es").includes(needle))), [audit, needle, profiles, branches]);

  const heading = section === "Usuarios y accesos" ? "Usuarios y accesos" : section === "Módulos y licencias" ? "Módulos y licencias" : section === "Auditoría" ? "Auditoría" : "Configuración global";
  return <div className="content admin-page">
    <div className="admin-page-heading"><div><div className="eyebrow">CENTRO DE CONTROL / {heading.toUpperCase()}</div><h1>{heading}</h1><p>{section === "Usuarios y accesos" ? "Directorio de perfiles y membresías organizacionales, con estado y rol asignado." : section === "Módulos y licencias" ? "Entitlements registrados por organización. Esta vista refleja el estado guardado en Supabase." : section === "Auditoría" ? "Eventos recientes registrados en el historial de auditoría de PRI." : "Catálogo de roles y permisos definidos en la plataforma."}</p></div><button className="admin-primary-action" onClick={()=>setReload(v=>v+1)} disabled={loading}><RefreshCw size={15}/> Actualizar</button></div>
    {error && <div className="admin-form-message error" role="alert"><AlertCircle size={15}/>{error}</div>}
    {loading ? <section className="admin-panel admin-coming">Consultando datos administrativos protegidos…</section> : <>
      {section !== "Módulos y licencias" && section !== "Configuración global" && <div className="products-controls"><label className="products-search"><Search size={16}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Buscar en los registros…"/></label>{section === "Usuarios y accesos" && <label className="products-active"><input type="checkbox" checked={activeOnly} onChange={e=>setActiveOnly(e.target.checked)}/> Solo activos</label>}</div>}
      {section === "Usuarios y accesos" && <>
        <div className="admin-stat-grid"><article className="admin-stat"><span>Perfiles encontrados</span><strong>{profiles.length}</strong></article><article className="admin-stat"><span>Perfiles activos</span><strong>{profiles.filter(x=>x.is_active).length}</strong></article><article className="admin-stat"><span>Membresías activas</span><strong>{memberships.filter(x=>x.is_active).length}</strong></article></div>
        <section className="admin-panel"><div className="admin-panel-head"><div><h2>Directorio de usuarios</h2><p>{filteredProfiles.length} perfiles · máximo 500 más recientes</p></div></div><div className="products-table-wrap"><table className="products-table"><thead><tr><th>Usuario</th><th>Identificador</th><th>Rol de plataforma</th><th>Estado</th><th>Creado</th></tr></thead><tbody>{filteredProfiles.map(p=><tr key={p.id}><td><b>{p.full_name || "Sin nombre"}</b></td><td>{p.id.slice(0,8)}…</td><td>{roleName(p.role)}</td><td><span className={p.is_active?"status-pill active":"status-pill"}>{p.is_active?"Activo":"Inactivo"}</span></td><td>{dateTime(p.created_at)}</td></tr>)}</tbody></table></div>{!filteredProfiles.length&&<div className="admin-card-empty">No hay perfiles que coincidan con la búsqueda.</div>}</section>
        <section className="admin-panel"><div className="admin-panel-head"><div><h2>Membresías por organización</h2><p>{filteredMemberships.length} asignaciones encontradas</p></div></div><div className="products-table-wrap"><table className="products-table"><thead><tr><th>Usuario</th><th>Organización</th><th>Rol</th><th>Role ID</th><th>Estado</th></tr></thead><tbody>{filteredMemberships.map(m=><tr key={m.id}><td>{userName(m.user_id)}</td><td>{orgName(m.organization_id)}</td><td>{roleName(m.role)}</td><td>{m.role_id ?? "—"}</td><td><span className={m.is_active?"status-pill active":"status-pill"}>{m.is_active?"Activa":"Inactiva"}</span></td></tr>)}</tbody></table></div>{!filteredMemberships.length&&<div className="admin-card-empty">No hay membresías que coincidan.</div>}</section>
      </>}
      {section === "Módulos y licencias" && <section className="admin-panel"><div className="admin-panel-head"><div><h2>Entitlements por organización</h2><p>{modules.length} registros de módulos</p></div></div><div className="products-table-wrap"><table className="products-table"><thead><tr><th>Organización</th><th>Módulo</th><th>Estado</th><th>Última actualización</th></tr></thead><tbody>{modules.map((m,i)=><tr key={m.organization_id+"-"+m.module_key+"-"+i}><td><b>{orgName(m.organization_id)}</b></td><td>{moduleName(m.module_key)}</td><td><span className={m.is_enabled?"status-pill active":"status-pill"}>{m.is_enabled?"Habilitado":"Deshabilitado"}</span></td><td>{m.updated_at ? dateTime(m.updated_at) : "—"}</td></tr>)}</tbody></table></div>{!modules.length&&<div className="admin-card-empty">No hay registros de módulos para mostrar.</div>}</section>}
      {section === "Auditoría" && <section className="admin-panel"><div className="admin-panel-head"><div><h2>Eventos recientes</h2><p>{filteredAudit.length} eventos · máximo 300 más recientes</p></div></div><div className="products-table-wrap"><table className="products-table"><thead><tr><th>Fecha</th><th>Actor</th><th>Acción</th><th>Tabla</th><th>Registro</th><th>Alcance</th></tr></thead><tbody>{filteredAudit.map(a=><tr key={a.id}><td>{dateTime(a.created_at)}</td><td>{userName(a.user_id)}</td><td><b>{a.action}</b></td><td>{a.table_name}</td><td>{a.record_id ?? "—"}</td><td>{branchName(a.supermarket_id)}</td></tr>)}</tbody></table></div>{!filteredAudit.length&&<div className="admin-card-empty">No hay eventos que coincidan con la búsqueda.</div>}</section>}
      {section === "Configuración global" && <><div className="admin-stat-grid"><article className="admin-stat"><span>Roles definidos</span><strong>{roles.length}</strong></article><article className="admin-stat"><span>Permisos definidos</span><strong>{permissions.length}</strong></article><article className="admin-stat"><span>Organizaciones</span><strong>{organizations.length}</strong></article></div><section className="admin-panel"><div className="admin-panel-head"><div><h2>Catálogo de roles</h2><p>Roles registrados por organización; solo lectura.</p></div></div><div className="products-table-wrap"><table className="products-table"><thead><tr><th>Organización</th><th>Rol</th><th>Identificador</th><th>Tipo</th></tr></thead><tbody>{roles.map(r=><tr key={r.id}><td>{orgName(r.organization_id)}</td><td>{r.name}</td><td>{r.slug}</td><td>{r.is_system?"Sistema":"Personalizado"}</td></tr>)}</tbody></table></div></section><section className="admin-panel"><div className="admin-panel-head"><div><h2>Catálogo de permisos</h2><p>Definiciones disponibles para asignación mediante roles.</p></div></div><div className="products-table-wrap"><table className="products-table"><thead><tr><th>Permiso</th><th>Descripción</th></tr></thead><tbody>{permissions.map(p=><tr key={p.id}><td><b>{p.permission_key}</b></td><td>{p.description || "—"}</td></tr>)}</tbody></table></div></section></>}
    </>}
    <div className="footer-note"><ShieldCheck size={14}/> Vista de supervisión de solo lectura. Los cambios de cuentas, licencias y políticas requieren flujos administrativos auditados.</div>
  </div>;
}
