import { useEffect, useMemo, useState, type FormEvent } from "react";
import { Building2, CheckCircle2, Mail, MapPin, Pencil, Plus, RefreshCw, Save, ShieldCheck, Store, X } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type BranchForm = { name: string; email: string };
const emptyBranch: BranchForm = { name: "", email: "" };
const emailPattern = /^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/;
const makeSlug = (value: string) => value.trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

export function OwnerOrganizationCenter({ principal, selectedOrganizationId }: {
  principal: Principal;
  selectedOrganizationId?: number | "all";
}) {
  const ownerOrganizations = useMemo(() => principal.organizations.filter(org =>
    principal.organization_roles.some(role => role.organization_id === org.id && role.role_slug === "owner")
      && can(principal, "organization.manage", { organizationId: org.id })
  ), [principal]);
  const [organizationId, setOrganizationId] = useState<number>(() =>
    ownerOrganizations.find(org => org.id === selectedOrganizationId)?.id ?? ownerOrganizations[0]?.id ?? 0
  );
  const organization = ownerOrganizations.find(org => org.id === organizationId);
  const canManageBranches = !!organization && can(principal, "branches.manage", { organizationId });
  const [branches, setBranches] = useState<Branch[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [editingOrganization, setEditingOrganization] = useState(false);
  const [organizationName, setOrganizationName] = useState("");
  const [organizationEmail, setOrganizationEmail] = useState("");
  const [branchFormOpen, setBranchFormOpen] = useState(false);
  const [editingBranchId, setEditingBranchId] = useState<number | null>(null);
  const [branchForm, setBranchForm] = useState<BranchForm>(emptyBranch);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!organization) { setBranches([]); setLoading(false); return; }
    const currentOrganization = organization;
    setOrganizationName(currentOrganization.name);
    setOrganizationEmail(currentOrganization.contact_email ?? "");
    let cancelled = false;
    setLoading(true); setError(""); setNotice("");
    async function loadBranches() {
      if (!supabase) { setError("La conexión de PRI no está configurada."); setLoading(false); return; }
      const { data, error: queryError } = await supabase.from("Supermarkets")
        .select("id,name,organization_id,contact_email,is_active")
        .eq("organization_id", currentOrganization.id).order("id");
      if (cancelled) return;
      if (queryError) setError("No se pudieron cargar las sucursales. Comprueba tu conexión y permisos.");
      else setBranches((data ?? []) as Branch[]);
      setLoading(false);
    }
    void loadBranches();
    return () => { cancelled = true; };
  }, [organization?.id]);

  function validateEmail(value: string) {
    const clean = value.trim();
    return !clean || emailPattern.test(clean);
  }

  async function saveOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!organization || !supabase || saving) return;
    const name = organizationName.trim();
    const email = organizationEmail.trim().toLowerCase();
    if (name.length < 2 || name.length > 120) { setError("El nombre debe tener entre 2 y 120 caracteres."); return; }
    if (!validateEmail(email)) { setError("Escribe un correo de contacto válido."); return; }
    setSaving(true); setError(""); setNotice("");
    const { data, error: updateError } = await supabase.from("organizations")
      .update({ name, contact_email: email || null, updated_at: new Date().toISOString() })
      .eq("id", organization.id)
      .select("id,name,slug,contact_email,is_active").maybeSingle();
    if (updateError || !data) {
      setError("No se pudo actualizar la organización. La base de datos rechazó la operación o tu permiso no está disponible.");
    } else {
      setOrganizationName(data.name);
      setOrganizationEmail(data.contact_email ?? "");
      setEditingOrganization(false);
      setNotice("Los datos de la organización se actualizaron correctamente.");
    }
    setSaving(false);
  }

  function openCreateBranch() {
    setEditingBranchId(null); setBranchForm(emptyBranch); setBranchFormOpen(true); setError(""); setNotice("");
  }
  function openEditBranch(branch: Branch) {
    setEditingBranchId(branch.id);
    setBranchForm({ name: branch.name, email: branch.contact_email ?? "" });
    setBranchFormOpen(true); setError(""); setNotice("");
  }

  async function saveBranch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!organization || !supabase || !canManageBranches || saving) return;
    const name = branchForm.name.trim();
    const email = branchForm.email.trim().toLowerCase();
    if (name.length < 2 || name.length > 120) { setError("El nombre de la sucursal debe tener entre 2 y 120 caracteres."); return; }
    if (!validateEmail(email)) { setError("Escribe un correo de contacto válido."); return; }
    setSaving(true); setError(""); setNotice("");
    const result = editingBranchId === null
      ? await supabase.from("Supermarkets").insert({
          name, slug: makeSlug(name), organization_id: organization.id,
          contact_email: email || null, is_active: true,
        }).select("id,name,organization_id,contact_email,is_active").single()
      : await supabase.from("Supermarkets").update({
          name, contact_email: email || null, updated_at: new Date().toISOString(),
        }).eq("id", editingBranchId).eq("organization_id", organization.id)
          .select("id,name,organization_id,contact_email,is_active").single();
    if (result.error || !result.data) {
      setError(editingBranchId === null
        ? "No se pudo crear la sucursal. Comprueba que tienes permiso para administrar sucursales."
        : "No se pudo actualizar la sucursal. Comprueba que tienes permiso para administrar sucursales.");
    } else {
      setBranches(rows => editingBranchId === null
        ? [...rows, result.data as Branch].sort((a,b) => a.name.localeCompare(b.name, "es"))
        : rows.map(row => row.id === editingBranchId ? result.data as Branch : row).sort((a,b) => a.name.localeCompare(b.name, "es")));
      setBranchFormOpen(false); setEditingBranchId(null); setBranchForm(emptyBranch);
      setNotice(editingBranchId === null ? "Sucursal creada y vinculada a tu organización." : "Sucursal actualizada correctamente.");
    }
    setSaving(false);
  }

  if (!ownerOrganizations.length) return <div className="content admin-page">
    <section className="admin-panel admin-card-empty"><ShieldCheck size={24}/><h2>Administración no disponible</h2><p>Tu cuenta no tiene permisos Owner para administrar una organización en este espacio.</p></section>
  </div>;

  return <div className="content admin-page owner-organization-page">
    <div className="admin-page-heading">
      <div><div className="eyebrow">MI EMPRESA / ADMINISTRACIÓN</div><h1>Mi organización</h1><p>Administra los datos de tu empresa y las sucursales que forman parte de ella.</p></div>
      {ownerOrganizations.length > 1 && <label className="owner-org-picker"><span>Organización</span><select value={organizationId} onChange={event=>{setOrganizationId(Number(event.target.value));setBranchFormOpen(false);setEditingOrganization(false);}}>{ownerOrganizations.map(org=><option key={org.id} value={org.id}>{org.name}</option>)}</select></label>}
    </div>

    {error && <div className="admin-form-message error" role="alert">{error}</div>}
    {notice && <div className="admin-form-message success" role="status"><CheckCircle2 size={15}/>{notice}</div>}

    {organization && <>
      <div className="owner-org-summary-grid">
        <article className="owner-org-summary-card"><span className="owner-org-summary-icon"><Building2 size={18}/></span><div><small>Organización</small><strong>{organization.name}</strong><span>Espacio empresarial autorizado</span></div></article>
        <article className="owner-org-summary-card"><span className="owner-org-summary-icon"><Store size={18}/></span><div><small>Sucursales registradas</small><strong>{branches.length}</strong><span>{branches.filter(branch=>branch.is_active).length} activas</span></div></article>
        <article className="owner-org-summary-card"><span className="owner-org-summary-icon"><ShieldCheck size={18}/></span><div><small>Tu acceso</small><strong>Owner</strong><span>Solo dentro de esta organización</span></div></article>
      </div>

      <section className="admin-panel owner-org-profile-panel">
        <div className="admin-panel-head owner-org-profile-heading"><div><h2>Datos de la empresa</h2><p>Información de contacto visible para la administración de PRI.</p></div>
          {!editingOrganization && <button className="admin-secondary-action" onClick={()=>{setEditingOrganization(true);setError("");setNotice("");}}><Pencil size={15}/> Editar datos</button>}
        </div>
        {editingOrganization ? <form className="admin-create-form owner-org-form" onSubmit={saveOrganization}>
          <div className="admin-form-grid"><label>Nombre comercial<input required minLength={2} maxLength={120} value={organizationName} onChange={event=>setOrganizationName(event.target.value)}/></label><label>Correo de contacto<input type="email" maxLength={254} value={organizationEmail} onChange={event=>setOrganizationEmail(event.target.value)} placeholder="contacto@empresa.com"/></label><label>Identificador interno<input value={organization.slug ?? ""} disabled readOnly/><small>Este identificador es interno y no se modifica desde el panel Owner.</small></label></div>
          <div className="admin-heading-actions"><button type="button" className="admin-secondary-action" onClick={()=>{setEditingOrganization(false);setOrganizationName(organization.name);setOrganizationEmail(organization.contact_email ?? "");}}><X size={15}/> Cancelar</button><button className="admin-primary-action" disabled={saving}><Save size={15}/>{saving ? "Guardando…" : "Guardar cambios"}</button></div>
        </form> : <div className="owner-org-details owner-org-details-centered"><div><span>Nombre comercial</span><strong>{organization.name}</strong></div><div><span>Correo de contacto</span><strong><Mail size={16}/>{organization.contact_email || "No registrado"}</strong></div><div><span>Identificador</span><strong>{organization.slug || "No disponible"}</strong></div></div>}
      </section>

      <section className="admin-panel owner-branches-panel">
        <div className="admin-panel-head"><div><h2>Sucursales</h2><p>Registra y actualiza las ubicaciones operativas de tu empresa. El historial de cada sucursal se conserva.</p></div>
          {canManageBranches && <button className="admin-primary-action" onClick={openCreateBranch}><Plus size={16}/> Nueva sucursal</button>}
        </div>
        {branchFormOpen && <form className="admin-create-form owner-branch-form" onSubmit={saveBranch}>
          <div className="admin-form-heading"><div><h3>{editingBranchId === null ? "Registrar sucursal" : "Editar sucursal"}</h3><p>{editingBranchId === null ? "La sucursal quedará asociada a esta organización." : "Actualiza los datos de contacto de esta sucursal."}</p></div><button type="button" className="admin-back-button" onClick={()=>setBranchFormOpen(false)}><X size={15}/> Cancelar</button></div>
          <div className="admin-form-grid"><label>Nombre de la sucursal<input required minLength={2} maxLength={120} value={branchForm.name} onChange={event=>setBranchForm(current=>({...current,name:event.target.value}))} placeholder="Ej. Sucursal principal"/></label><label>Correo de contacto<input type="email" maxLength={254} value={branchForm.email} onChange={event=>setBranchForm(current=>({...current,email:event.target.value}))} placeholder="sucursal@empresa.com"/></label></div>
          <button className="admin-primary-action" disabled={saving}><Save size={15}/>{saving ? "Guardando…" : editingBranchId === null ? "Crear sucursal" : "Guardar cambios"}</button>
        </form>}
        {loading ? <div className="admin-card-empty"><RefreshCw size={17}/> Cargando sucursales…</div> : branches.length ? <div className="products-table-wrap"><table className="products-table owner-branches-table"><thead><tr><th>Sucursal</th><th>Correo de contacto</th><th>Estado</th><th>Acciones</th></tr></thead><tbody>{branches.map(branch=><tr key={branch.id}><td><strong>{branch.name}</strong><small className="owner-branch-id">ID #{branch.id}</small></td><td>{branch.contact_email || "No registrado"}</td><td><span className={branch.is_active ? "status-pill active" : "status-pill"}>{branch.is_active ? "Activa" : "Inactiva"}</span></td><td>{canManageBranches && branch.is_active && <button className="admin-secondary-action" onClick={()=>openEditBranch(branch)} disabled={saving}><Pencil size={14}/> Editar</button>}</td></tr>)}</tbody></table></div> : <div className="admin-card-empty"><MapPin size={22}/><h3>Aún no hay sucursales</h3><p>Registra la primera sucursal para comenzar a organizar la operación de tu empresa.</p>{canManageBranches && <button className="admin-primary-action" onClick={openCreateBranch}><Plus size={15}/> Registrar primera sucursal</button>}</div>}
        {!canManageBranches && <p className="footer-note"><ShieldCheck size={14}/> Tu cuenta puede consultar esta información, pero no tiene el permiso branches.manage para modificar sucursales.</p>}
      </section>
      <div className="footer-note"><ShieldCheck size={14}/> Los cambios se ejecutan con tu sesión autenticada y quedan sujetos a las políticas RLS de PRI. No puedes administrar otras organizaciones ni eliminar sucursales desde este panel.</div>
    </>}
  </div>;
}
