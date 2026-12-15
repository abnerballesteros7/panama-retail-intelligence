import { useEffect, useMemo, useState, useRef, type FormEvent } from "react";
import { AlertCircle, Globe2, Mail, Pencil, Power, RefreshCw, Search, ShieldCheck, Trash2, UserPlus } from "lucide-react";
import { supabase } from "../lib/supabase";
import type { Principal } from "../lib/workspace";

type ManagedUser = {
  id: number; organization_id: number; user_id: string; role: string; role_id: number;
  is_active: boolean; created_at: string; email: string; branches: number[];
  profile: { id: string; full_name: string | null; role: string | null; is_active: boolean } | null;
};
type Role = { id: number; name: string; slug: string; is_system: boolean };
type GlobalUser = { user_id: string; email: string; full_name: string; role: string; is_active: boolean; created_at: string; organizations: { organization_id: number; organization_name: string; role: string; is_active: boolean }[] };
type Branch = { id: number; name: string; is_active: boolean };

export function UserAccessCenter({ principal, selectedOrganizationId }: { principal: Principal; selectedOrganizationId?: number | "all" }) {
  const ownerOrgIds = principal.organization_roles.filter(r => r.role_slug === "owner").map(r => r.organization_id);
  const availableOrganizations = principal.is_super_admin
    ? principal.organizations
    : principal.organizations.filter(o => ownerOrgIds.includes(o.id));
  const [organizationId, setOrganizationId] = useState<number>(() => availableOrganizations.find(o => o.id === selectedOrganizationId)?.id ?? availableOrganizations[0]?.id ?? 0);
  const [globalMode, setGlobalMode] = useState(principal.is_super_admin);
  const [globalUsers, setGlobalUsers] = useState<GlobalUser[]>([]);
  const [selectedGlobalIds, setSelectedGlobalIds] = useState<string[]>([]);
  const [users, setUsers] = useState<ManagedUser[]>([]);
  const [roles, setRoles] = useState<Role[]>([]);
  const [branches, setBranches] = useState<Branch[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [query, setQuery] = useState("");
  const [showInvite, setShowInvite] = useState(false);
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [roleId, setRoleId] = useState("");
  const [branchIds, setBranchIds] = useState<number[]>([]);
  const [editingUser, setEditingUser] = useState<ManagedUser | null>(null);
  const [editFullName, setEditFullName] = useState("");
  const [editRoleId, setEditRoleId] = useState("");
  const [editBranchIds, setEditBranchIds] = useState<number[]>([]);
  const loadRequestRef = useRef(0);

  const selectedOrganization = availableOrganizations.find(o => o.id === organizationId);
  const allowedRoles = useMemo(() => roles.filter(r => principal.is_super_admin
    ? ["owner", "manager", "analyst", "employee"].includes(r.slug)
    : ["manager", "analyst", "employee"].includes(r.slug)), [roles, principal.is_super_admin]);
  const selectedInviteRole = allowedRoles.find(r => String(r.id) === roleId);
  const selectedEditRole = roles.find(r => String(r.id) === editRoleId);
  const filteredUsers = useMemo(() => users.filter(u => [
    u.profile?.full_name ?? "", u.email, u.role, u.user_id,
  ].some(v => v.toLocaleLowerCase("es").includes(query.trim().toLocaleLowerCase("es")))), [users, query]);
  const filteredGlobalUsers = useMemo(() => globalUsers.filter(u => [u.full_name, u.email, u.role, u.user_id, ...u.organizations.map(o => o.organization_name)].some(v => (v ?? "").toLocaleLowerCase("es").includes(query.trim().toLocaleLowerCase("es")))), [globalUsers, query]);

  async function load() {
    const requestId = ++loadRequestRef.current;
    const requestedOrganizationId = organizationId;
    setUsers([]); setRoles([]); setBranches([]);
    setEditingUser(null);
    if (!supabase || !requestedOrganizationId) { setLoading(false); return; }
    setLoading(true); setError("");
    const { data, error: invokeError } = await supabase.functions.invoke("manage-organization-users", {
      body: { action: "list", organization_id: requestedOrganizationId },
    });
    if (requestId !== loadRequestRef.current) return;
    if (invokeError || data?.error) {
      setError(data?.error || invokeError?.message || "No se pudo cargar el directorio.");
    } else {
      setUsers((data.users ?? []) as ManagedUser[]);
      setRoles((data.roles ?? []) as Role[]);
      setBranches((data.branches ?? []) as Branch[]);
      setRoleId(String((data.roles ?? []).find((r: Role) => r.slug === "employee")?.id ?? ""));
    }
    setLoading(false);
  }
  async function loadGlobal() {
    if (!supabase) { setLoading(false); return; }
    setLoading(true); setError("");
    const { data, error: invokeError } = await supabase.functions.invoke("manage-organization-users", { body: { action: "global_list" } });
    if (invokeError || data?.error) setError(data?.error || invokeError?.message || "No se pudo cargar el directorio global.");
    else { setGlobalUsers((data.global_users ?? []) as GlobalUser[]); setSelectedGlobalIds([]); }
    setLoading(false);
  }

  async function runGlobalAction(body: Record<string, unknown>, success: string): Promise<boolean> {
    if (!supabase || saving) return false;
    setSaving(true); setError(""); setNotice("");
    const { data, error: invokeError } = await supabase.functions.invoke("manage-organization-users", { body });
    if (invokeError || data?.error) {
      setError(data?.error || invokeError?.message || "No se pudo completar la operación.");
      setSaving(false);
      return false;
    }
    setNotice(body.action === "bulk_delete_users" ? String(data?.message ?? success) : success);
    await loadGlobal();
    setSaving(false);
    return true;
  }

  async function inviteGlobal(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!fullName.trim() || !email.trim()) { setError("Completa nombre y correo electrónico."); return; }
    const success = await runGlobalAction({ action: "global_invite", full_name: fullName.trim(), email: email.trim() }, "Invitación enviada. La persona podrá activar su cuenta y configurar su acceso a PRI.");
    if (success) { setFullName(""); setEmail(""); setShowInvite(false); }
  }

  async function deleteGlobalUser(user: GlobalUser) {
    const typedEmail = window.prompt(`Para eliminar permanentemente esta cuenta, escribe su correo exacto:\\n\\n${user.email}`);
    if (typedEmail === null) return;
    if (typedEmail.trim().toLowerCase() !== user.email.trim().toLowerCase()) {
      setError("El correo no coincide. No se eliminó ninguna cuenta.");
      return;
    }
    await runGlobalAction({ action: "delete_user", user_id: user.user_id, confirm_email: typedEmail }, "Cuenta eliminada permanentemente. Sus membresías y accesos asociados fueron retirados; los datos empresariales se conservaron.");
  }


  async function deleteSelectedGlobalUsers() {
    const selected = filteredGlobalUsers.filter(u => selectedGlobalIds.includes(u.user_id));
    if (!selected.length) return;
    const eligible = selected.filter(u => u.user_id !== principal.user_id && !(u.role === "owner" && u.organizations.some(o => o.role === "owner")) && !(u.role === "super_admin" && globalUsers.filter(x => x.role === "super_admin" && x.is_active).length <= 1));
    if (eligible.length !== selected.length) {
      setError("La selección incluye tu cuenta, un Owner o el último Super Admin. Quita esas cuentas antes de continuar.");
      return;
    }
    const confirmation = window.prompt("Vas a eliminar permanentemente " + selected.length + " cuentas. Escribe exactamente: ELIMINAR " + selected.length + " CUENTAS");
    if (confirmation === null) return;
    if (confirmation.trim() !== "ELIMINAR " + selected.length + " CUENTAS") {
      setError("La confirmación no coincide. No se eliminó ninguna cuenta.");
      return;
    }
    const ok = await runGlobalAction({
      action: "bulk_delete_users",
      confirmation: confirmation.trim(),
      users: selected.map(u => ({ user_id: u.user_id, email: u.email })),
    }, selected.length + " cuenta(s) eliminada(s).");
    if (ok) setSelectedGlobalIds([]);
  }

  useEffect(() => { if (principal.is_super_admin && globalMode) void loadGlobal(); else void load(); }, [organizationId, globalMode]);

  async function runAction(body: Record<string, unknown>, success: string): Promise<boolean> {
    if (!supabase || saving) return false;
    setSaving(true); setError(""); setNotice("");
    const { data, error: invokeError } = await supabase.functions.invoke("manage-organization-users", { body: { ...body, organization_id: organizationId } });
    if (invokeError || data?.error) {
      setError(data?.error || invokeError?.message || "No se pudo completar la operación.");
      setSaving(false);
      return false;
    }
    const resolvedSuccess = data?.existing_user ? "La cuenta existente fue vinculada a esta organización y sus sucursales autorizadas." : success;
    setNotice(data?.audit_warning ? `${resolvedSuccess} Advertencia: ${data.audit_warning}` : resolvedSuccess);
    await load();
    setSaving(false);
    return true;
  }

  async function invite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!fullName.trim() || !email.trim() || !roleId) { setError("Completa nombre, correo y rol."); return; }
    if (selectedInviteRole?.slug !== "owner" && branchIds.length === 0) { setError("Asigna al menos una sucursal para este rol."); return; }
    const success = await runAction({ action: "invite", full_name: fullName.trim(), email: email.trim(), role_id: Number(roleId), branch_ids: branchIds },
      "Invitación enviada y usuario vinculado a la organización.");
    if (!success) return;
    setFullName(""); setEmail(""); setBranchIds([]); setShowInvite(false);
  }

  function beginEdit(user: ManagedUser) {
    setEditingUser(user);
    setEditFullName(user.profile?.full_name ?? "");
    setEditRoleId(String(user.role_id));
    setEditBranchIds(user.branches ?? []);
    setError(""); setNotice(""); setShowInvite(false);
  }

  async function saveUserEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editingUser) return;
    if (!editRoleId) { setError("Selecciona un rol."); return; }
    if (selectedEditRole?.slug !== "owner" && editBranchIds.length === 0) { setError("Asigna al menos una sucursal para este rol."); return; }
    const success = await runAction({
      action: "update_user",
      membership_id: editingUser.id,
      full_name: editFullName.trim(),
      role_id: Number(editRoleId),
      branch_ids: editBranchIds,
    }, "Datos y sucursales del usuario actualizados.");
    if (success) {
      setEditingUser(null);
      setEditFullName("");
      setEditRoleId("");
      setEditBranchIds([]);
    }
  }

  if (principal.is_super_admin && globalMode) {
    return <div className="content admin-page">
      <div className="admin-page-heading"><div><div className="eyebrow">CENTRO DE CONTROL / SUPER ADMIN</div><h1>Directorio global de usuarios</h1><p>Administra todas las cuentas de PRI, incluidas las que todavía no pertenecen a una organización.</p></div><div className="admin-heading-actions"><button className="admin-secondary-action" onClick={()=>{setGlobalMode(false);setShowInvite(false);setError("");setNotice("");}}><Globe2 size={15}/> Usuarios por organización</button><button className="admin-primary-action" onClick={()=>{setShowInvite(v=>!v);setError("");setNotice("");}}><UserPlus size={16}/>{showInvite ? "Cerrar formulario" : "Crear usuario"}</button></div></div>
      {error && <div className="admin-form-message error" role="alert"><AlertCircle size={15}/>{error}</div>}
      {notice && <div className="admin-form-message success" role="status"><ShieldCheck size={15}/>{notice}</div>}
      {showInvite && <form className="admin-create-form" onSubmit={inviteGlobal}>
        <div className="admin-form-heading"><div><h2>Crear cuenta mediante invitación</h2><p>PRI enviará un correo seguro para activar la cuenta y definir la contraseña. La cuenta podrá configurar su organización al entrar.</p></div></div>
        <div className="admin-form-grid"><label>Nombre completo<input required minLength={2} maxLength={120} value={fullName} onChange={e=>setFullName(e.target.value)} placeholder="Nombre y apellido"/></label><label>Correo electrónico<input required type="email" maxLength={254} value={email} onChange={e=>setEmail(e.target.value)} placeholder="usuario@empresa.com"/></label></div>
        <button className="admin-primary-action" disabled={saving}><Mail size={15}/>{saving ? "Enviando invitación…" : "Enviar invitación"}</button>
      </form>}
      <div className="admin-stat-grid"><article className="admin-stat"><span>Cuentas registradas</span><strong>{globalUsers.length}</strong></article><article className="admin-stat"><span>Cuentas activas</span><strong>{globalUsers.filter(u=>u.is_active).length}</strong></article><article className="admin-stat"><span>Sin organización</span><strong>{globalUsers.filter(u=>!u.organizations.length).length}</strong></article></div>
      <div className="products-controls"><label className="products-search"><Search size={16}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Buscar por nombre, correo, rol u organización…"/></label><button className="admin-secondary-action" onClick={()=>void loadGlobal()} disabled={loading}><RefreshCw size={15}/> Actualizar</button></div>
      <div className="admin-bulk-toolbar" style={{display:"flex",alignItems:"center",gap:"1rem",flexWrap:"wrap",padding:".8rem 0"}}>
        <label className="admin-bulk-select" style={{display:"flex",alignItems:"center",gap:".5rem"}}><input type="checkbox" checked={filteredGlobalUsers.length > 0 && filteredGlobalUsers.every(u => selectedGlobalIds.includes(u.user_id))} onChange={e => setSelectedGlobalIds(e.target.checked ? [...new Set([...selectedGlobalIds, ...filteredGlobalUsers.map(u => u.user_id)])] : selectedGlobalIds.filter(id => !filteredGlobalUsers.some(u => u.user_id === id)))}/> Seleccionar todos los resultados</label>
        <span>{selectedGlobalIds.length} seleccionados</span>
        <button className="admin-danger-action" disabled={saving || selectedGlobalIds.length === 0} onClick={()=>void deleteSelectedGlobalUsers()}><Trash2 size={14}/> Eliminar seleccionados</button>
      </div>
      <section className="admin-panel"><div className="admin-panel-head"><div><h2>Todas las cuentas</h2><p>{filteredGlobalUsers.length} resultados</p></div></div>
        {loading ? <div className="admin-card-empty">Cargando directorio global…</div> : filteredGlobalUsers.length ? <div className="products-table-wrap"><table className="products-table"><thead><tr><th>Seleccionar</th><th>Usuario</th><th>Correo</th><th>Rol de plataforma</th><th>Organizaciones</th><th>Estado</th><th>Acciones</th></tr></thead><tbody>{filteredGlobalUsers.map(u=><tr key={u.user_id}><td><input aria-label={"Seleccionar " + (u.full_name || u.email)} type="checkbox" checked={selectedGlobalIds.includes(u.user_id)} disabled={u.user_id === principal.user_id || (u.role === "owner" && u.organizations.some(o=>o.role==="owner")) || (u.role === "super_admin" && globalUsers.filter(x=>x.role==="super_admin" && x.is_active).length <= 1)} onChange={e=>setSelectedGlobalIds(ids=>e.target.checked?[...ids,u.user_id]:ids.filter(id=>id!==u.user_id))}/></td><td><b>{u.full_name || "Sin nombre"}</b><div className="admin-user-id">{u.user_id.slice(0,8)}…</div></td><td>{u.email || "Sin correo"}</td><td>{u.role === "super_admin" ? <span className="status-pill active">Super Admin</span> : u.role === "owner" ? "Owner" : u.role === "sin_perfil" ? "Sin perfil" : u.role}</td><td>{u.organizations.length ? u.organizations.map(o=>`${o.organization_name} (${o.role}${o.is_active ? "" : ", suspendido"})`).join(", ") : "Sin organización"}</td><td><span className={u.is_active ? "status-pill active" : "status-pill"}>{u.is_active ? "Activo" : "Suspendido"}</span></td><td>{u.user_id !== principal.user_id && <button className="admin-danger-action" disabled={saving || (u.role === "owner" && u.organizations.some(o=>o.role==="owner")) || (u.role === "super_admin" && globalUsers.filter(x=>x.role==="super_admin" && x.is_active).length <= 1)} title={u.role === "owner" && u.organizations.some(o=>o.role==="owner") ? "Transfiere la propiedad de sus organizaciones antes de eliminar esta cuenta." : "Eliminar cuenta permanentemente"} onClick={()=>void deleteGlobalUser(u)}><Trash2 size={14}/>Eliminar cuenta</button>}</td></tr>)}</tbody></table></div> : <div className="admin-card-empty">No hay cuentas que coincidan con la búsqueda.</div>}
      </section>
      <div className="footer-note"><ShieldCheck size={14}/> Solo Super Admin puede usar este directorio. La eliminación exige confirmar el correo y protege tu cuenta, el último Super Admin y las cuentas Owner.</div>
    </div>;
  }

  if (!availableOrganizations.length) return <div className="content admin-page"><section className="admin-panel admin-card-empty">No tienes permisos de Owner para administrar usuarios.</section></div>;

  return <div className="content admin-page">
    <div className="admin-page-heading"><div><div className="eyebrow">{principal.is_super_admin ? "CENTRO DE CONTROL / SEGURIDAD" : "ORGANIZACIÓN / ADMINISTRACIÓN"}</div><h1>Usuarios y accesos</h1><p>{principal.is_super_admin ? "Administra membresías y accesos de las organizaciones de PRI." : "Invita y administra colaboradores de tu organización. No puedes crear Owners ni Super Admins."}</p></div><div style={{display:"flex",gap:".6rem",flexWrap:"wrap"}}>{principal.is_super_admin && <button className="admin-secondary-action" onClick={()=>{setGlobalMode(true);setShowInvite(false);setError("");setNotice("");}}><Globe2 size={15}/> Directorio global</button>}<button className="admin-primary-action" onClick={()=>{setShowInvite(v=>!v);setEditingUser(null);setError("");setNotice("");}}><UserPlus size={16}/>{showInvite ? "Cerrar formulario" : "Invitar usuario"}</button></div></div>
    {availableOrganizations.length > 1 && <div className="scope-toolbar"><label>Organización<select value={organizationId} onChange={e=>{setOrganizationId(Number(e.target.value));setEditingUser(null);setShowInvite(false);}}>{availableOrganizations.map(o=><option key={o.id} value={o.id}>{o.name}</option>)}</select></label><span>Los cambios se limitan a la organización seleccionada.</span></div>}
    {error && <div className="admin-form-message error" role="alert"><AlertCircle size={15}/>{error}</div>}
    {notice && <div className="admin-form-message success" role="status"><ShieldCheck size={15}/>{notice}</div>}
    {editingUser && <form className="admin-create-form" onSubmit={saveUserEdit}>
      <div className="admin-form-heading"><div><h2>Editar usuario</h2><p>Actualiza el nombre y las sucursales autorizadas dentro de esta organización.</p></div><button type="button" className="admin-secondary-action" onClick={()=>setEditingUser(null)}>Cancelar</button></div>
      <div className="admin-form-grid">
        <label>Nombre completo<input required maxLength={120} value={editFullName} onChange={e=>setEditFullName(e.target.value)} /></label>
        <label>Rol<select required value={editRoleId} onChange={e=>{const nextId=e.target.value;setEditRoleId(nextId);if(roles.find(r=>String(r.id)===nextId)?.slug==="owner")setEditBranchIds([]);}}>{allowedRoles.map(r=><option key={r.id} value={r.id}>{r.name}</option>)}</select></label>
        {selectedEditRole?.slug === "owner" ? <p className="admin-form-hint">Owner tiene acceso a todas las sucursales de esta organización. La asignación individual no aplica.</p> : <fieldset className="admin-branch-picker"><legend>Sucursales asignadas</legend><span className="admin-branch-picker__hint">Selecciona una o varias sucursales. El acceso quedará limitado a tu selección.</span>{branches.filter(b=>b.is_active).length ? branches.filter(b=>b.is_active).map(b=><label key={b.id}><input type="checkbox" checked={editBranchIds.includes(b.id)} onChange={e=>setEditBranchIds(ids=>e.target.checked?[...ids,b.id]:ids.filter(id=>id!==b.id))}/>{b.name}</label>) : <span>Esta organización no tiene sucursales activas.</span>}</fieldset>}
      </div>
      <button className="admin-primary-action" disabled={saving}><ShieldCheck size={15}/>{saving ? "Guardando…" : "Guardar cambios"}</button>
    </form>}
    {showInvite && <form className="admin-create-form" onSubmit={invite}>
      <div className="admin-form-heading"><div><h2>Invitar colaborador</h2><p>Recibirá un correo para activar su cuenta y definir su contraseña.</p></div></div>
      <div className="admin-form-grid">
        <label>Nombre completo<input required maxLength={120} value={fullName} onChange={e=>setFullName(e.target.value)} placeholder="Nombre y apellido"/></label>
        <label>Correo electrónico<input required type="email" maxLength={254} value={email} onChange={e=>setEmail(e.target.value)} placeholder="usuario@empresa.com"/></label>
        <label>Rol<select required value={roleId} onChange={e=>{const nextId=e.target.value;setRoleId(nextId);if(allowedRoles.find(r=>String(r.id)===nextId)?.slug==="owner")setBranchIds([]);}}><option value="">Selecciona un rol</option>{allowedRoles.map(r=><option key={r.id} value={r.id}>{r.name}</option>)}</select></label>
        {selectedInviteRole?.slug === "owner" ? <p className="admin-form-hint">Owner tendrá acceso a todas las sucursales de esta organización.</p> : <fieldset className="admin-branch-picker"><legend>Sucursales asignadas</legend><span className="admin-branch-picker__hint">Selecciona una o varias sucursales. El acceso quedará limitado a tu selección.</span>{branches.filter(b=>b.is_active).length ? branches.filter(b=>b.is_active).map(b=><label key={b.id}><input type="checkbox" checked={branchIds.includes(b.id)} onChange={e=>setBranchIds(ids=>e.target.checked?[...ids,b.id]:ids.filter(id=>id!==b.id))}/>{b.name}</label>) : <span>Esta organización no tiene sucursales activas.</span>}</fieldset>}
      </div>
      <button className="admin-primary-action" disabled={saving || !roleId}><Mail size={15}/>{saving ? "Enviando…" : "Enviar invitación"}</button>
    </form>}
    <div className="admin-stat-grid"><article className="admin-stat"><span>Perfiles consultados</span><strong>{users.length}</strong></article><article className="admin-stat"><span>Membresías activas</span><strong>{users.filter(u=>u.id !== 0 && u.is_active && u.profile?.is_active).length}</strong></article><article className="admin-stat"><span>Usuarios suspendidos</span><strong>{users.filter(u=>u.id !== 0 && (!u.is_active || !u.profile?.is_active)).length}</strong></article></div>
    <div className="products-controls"><label className="products-search"><Search size={16}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Buscar por nombre, correo o rol…"/></label><button className="admin-secondary-action" onClick={()=>void load()} disabled={loading}><RefreshCw size={15}/> Actualizar</button></div>
    <section className="admin-panel"><div className="admin-panel-head"><div><h2>{selectedOrganization?.name ?? "Directorio"}</h2><p>{filteredUsers.length} usuarios en esta organización</p></div></div>
      {loading ? <div className="admin-card-empty">Cargando usuarios…</div> : filteredUsers.length ? <div className="products-table-wrap"><table className="products-table"><thead><tr><th>Usuario</th><th>Correo</th><th>Rol</th><th>Sucursales</th><th>Estado</th><th>Acciones</th></tr></thead><tbody>{filteredUsers.map(u=><tr key={u.user_id}><td><b>{u.profile?.full_name || "Sin nombre"}</b><div className="admin-user-id">{u.user_id.slice(0,8)}…</div></td><td>{u.email || "Correo no disponible"}</td><td>{u.id === 0 ? <span>Sin membresía</span> : (roles.find(r=>r.id===u.role_id)?.name ?? u.role)}</td><td>{u.id === 0 ? "Sin membresía" : u.branches.map(id=>branches.find(b=>b.id===id)?.name ?? "#"+id).join(", ") || "Todas / sin asignación"}</td><td><span className={u.is_active && u.profile?.is_active ? "status-pill active" : "status-pill"}>{u.is_active && u.profile?.is_active ? "Activo" : "Suspendido"}</span></td><td>{u.id !== 0 && u.profile?.is_active && (principal.is_super_admin || u.role !== "owner") && u.user_id !== principal.user_id && <button className="admin-secondary-action" disabled={saving} onClick={()=>beginEdit(u)}><Pencil size={14}/>Editar datos</button>}{!u.profile?.is_active && principal.is_super_admin ? <button className="admin-secondary-action" disabled={saving} onClick={()=>void runAction({action:"set_profile_active",user_id:u.user_id,is_active:true},"Cuenta global reactivada.")}><Power size={14}/>Reactivar cuenta</button> : <button className={u.is_active ? "admin-danger-action" : "admin-secondary-action"} disabled={saving || u.id === 0 || (!principal.is_super_admin && u.role==="owner") || !u.profile?.is_active} onClick={()=>{if(window.confirm(u.is_active ? "¿Suspender el acceso de este usuario a la organización?" : "¿Reactivar el acceso de este usuario?"))void runAction({action:"set_membership_active",membership_id:u.id,is_active:!u.is_active},u.is_active?"Acceso suspendido.":"Acceso reactivado.");}}><Power size={14}/>{u.is_active?"Suspender":"Reactivar"}</button>}{principal.is_super_admin && u.profile?.is_active && u.user_id !== principal.user_id && <button className="admin-danger-action" disabled={saving} onClick={()=>{if(window.confirm("¿Suspender globalmente esta cuenta? Perderá acceso a todas sus organizaciones, pero sus datos se conservarán."))void runAction({action:"set_profile_active",user_id:u.user_id,is_active:false},"Cuenta global suspendida.");}}><Power size={14}/>Suspender cuenta</button>}{principal.is_super_admin && u.profile?.is_active && <button className={u.profile.role === "super_admin" ? "admin-danger-action" : "admin-secondary-action"} disabled={saving || u.user_id === principal.user_id} onClick={()=>{const grant=u.profile?.role!=="super_admin";if(window.confirm(grant ? "¿Conceder privilegios globales de Super Admin a esta cuenta?" : "¿Retirar los privilegios globales de Super Admin de esta cuenta?"))void runAction({action:"set_platform_admin",user_id:u.user_id,enabled:grant},grant?"Privilegios de Super Admin concedidos.":"Privilegios de Super Admin retirados.");}}><ShieldCheck size={14}/>{u.profile.role === "super_admin" ? "Retirar Super Admin" : "Conceder Super Admin"}</button>}{u.id !== 0 && u.user_id !== principal.user_id && (principal.is_super_admin || u.role !== "owner") && <button className="admin-danger-action" disabled={saving} onClick={()=>{if(window.confirm("¿Retirar a este usuario de la organización? Se eliminarán solo su membresía y sus asignaciones de sucursal. Su perfil, cuenta de acceso y membresías en otras organizaciones se conservarán."))void runAction({action:"remove_member",membership_id:u.id},"Usuario retirado de esta organización. Su cuenta global y otras organizaciones se conservaron.");}}><Power size={14}/>Retirar de organización</button>}</td></tr>)}</tbody></table></div> : <div className="admin-card-empty">No hay usuarios que coincidan con la búsqueda.</div>}
    </section>
    <div className="footer-note"><ShieldCheck size={14}/> Los permisos se verifican en el servidor. Los Owners solo pueden administrar usuarios de su propia organización.</div>
  </div>;
}
