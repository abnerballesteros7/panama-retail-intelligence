import { useEffect, useMemo, useState, type FormEvent } from "react";
import { ArchiveRestore, ArrowLeft, ArrowRight, Blocks, Building2, CheckCircle2, CircleX, Pencil, Power, Search, ShieldCheck, Store, Trash2, Users, X, AlertTriangle } from "lucide-react";
import type { Organization, Branch, Principal } from "../lib/workspace";
import { UserAccessCenter } from "./UserAccessCenter";
import { supabase } from "../lib/supabase";
import { SuperAdminDataCenter } from "./SuperAdminDataCenter";

interface Props {
  section: string;
  organizations: Organization[];
  branches: Branch[];
  onNavigate: (section: string) => void;
  principal: Principal;
}

const fmt = (value: number) => new Intl.NumberFormat("es-PA").format(value);
const makeSlug = (value: string) => value.trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

export function SuperAdminCenter({ section, organizations: initialOrganizations, branches: initialBranches, onNavigate, principal }: Props) {
  const [organizationRows, setOrganizationRows] = useState(initialOrganizations);
  const [branchRows, setBranchRows] = useState(initialBranches);
  const [showOrganizationForm, setShowOrganizationForm] = useState(false);
  const [showBranchForm, setShowBranchForm] = useState(false);
  const [editingOrganizationId, setEditingOrganizationId] = useState<number | null>(null);
  const [editingBranchId, setEditingBranchId] = useState<number | null>(null);
  const [organizationNameInput, setOrganizationNameInput] = useState("");
  const [organizationSlugInput, setOrganizationSlugInput] = useState("");
  const [organizationEmailInput, setOrganizationEmailInput] = useState("");
  const [branchNameInput, setBranchNameInput] = useState("");
  const [branchEmailInput, setBranchEmailInput] = useState("");
  const [branchOrganizationInput, setBranchOrganizationInput] = useState("");
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const [formNotice, setFormNotice] = useState("");
  const [query, setQuery] = useState("");
  const [selectedOrganizationId, setSelectedOrganizationId] = useState<number | null>(null);
  const [archivedOrganizationRows, setArchivedOrganizationRows] = useState<Organization[]>([]);
  const [showArchivedOrganizations, setShowArchivedOrganizations] = useState(false);
  const [deletingOrganizationId, setDeletingOrganizationId] = useState<number | null>(null);

  useEffect(() => {
    if (section !== "Organizaciones" || !supabase) return;
    let cancelled = false;
    void (async () => {
      const { data, error } = await supabase.from("organizations")
        .select("id,name,slug,contact_email,is_active,deleted_at")
        .not("deleted_at", "is", null).order("deleted_at", { ascending: false });
      if (cancelled) return;
      if (error) setFormError("No se pudieron cargar las organizaciones archivadas.");
      else setArchivedOrganizationRows((data ?? []) as Organization[]);
    })();
    return () => { cancelled = true; };
  }, [section]);

  const organizations = organizationRows;
  const branches = branchRows;
  const activeOrganizations = organizations.filter(item => item.is_active).length;
  const activeBranches = branches.filter(item => item.is_active).length;
  const organizationName = (id: number) => organizations.find(item => item.id === id)?.name ?? "Organización no encontrada";
  const normalizedQuery = query.trim().toLocaleLowerCase("es");
  const directoryOrganizations = showArchivedOrganizations ? archivedOrganizationRows : organizations;
  const filteredOrganizations = useMemo(() => directoryOrganizations.filter(item =>
    !normalizedQuery || [item.name, item.slug ?? "", item.contact_email ?? "", String(item.id)].some(value => value.toLocaleLowerCase("es").includes(normalizedQuery))
  ), [directoryOrganizations, normalizedQuery]);
  const filteredBranches = useMemo(() => branches.filter(item =>
    !normalizedQuery || [item.name, organizationName(item.organization_id), item.contact_email ?? "", String(item.id)].some(value => value.toLocaleLowerCase("es").includes(normalizedQuery))
  ), [branches, organizations, normalizedQuery]);
  const selectedOrganization = organizations.find(item => item.id === selectedOrganizationId) ?? null;
  const selectedBranches = selectedOrganization ? branches.filter(item => item.organization_id === selectedOrganization.id) : [];

  function clearMessages() { setFormError(""); setFormNotice(""); }
  function openOrganizationCreate() {
    clearMessages(); setEditingOrganizationId(null); setOrganizationNameInput(""); setOrganizationSlugInput(""); setOrganizationEmailInput(""); setShowOrganizationForm(true);
  }
  function openOrganizationEdit(org: Organization) {
    clearMessages(); setEditingOrganizationId(org.id); setOrganizationNameInput(org.name); setOrganizationSlugInput(org.slug ?? ""); setOrganizationEmailInput(org.contact_email ?? ""); setShowOrganizationForm(true);
  }
  function openBranchCreate(organizationId?: number) {
    clearMessages(); setEditingBranchId(null); setBranchNameInput(""); setBranchEmailInput(""); setBranchOrganizationInput(organizationId ? String(organizationId) : ""); setShowBranchForm(true);
  }
  function openBranchEdit(branch: Branch) {
    clearMessages(); setEditingBranchId(branch.id); setBranchNameInput(branch.name); setBranchEmailInput(branch.contact_email ?? ""); setBranchOrganizationInput(String(branch.organization_id)); setShowBranchForm(true);
  }

  async function saveOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!supabase) { setFormError("La conexión de PRI no está configurada."); return; }
    const name = organizationNameInput.trim();
    const slug = makeSlug(organizationSlugInput);
    if (!name || !slug) { setFormError("Indica el nombre y un identificador válido."); return; }
    setSaving(true); clearMessages();
    try {
      if (editingOrganizationId !== null) {
        const { data, error } = await supabase.from("organizations")
          .update({ name, slug, contact_email: organizationEmailInput.trim() || null, updated_at: new Date().toISOString() })
          .eq("id", editingOrganizationId).select("id,name,slug,contact_email,is_active").single();
        if (error) throw error;
        setOrganizationRows(rows => rows.map(row => row.id === editingOrganizationId ? data as Organization : row).sort((a,b) => a.name.localeCompare(b.name, "es")));
        setFormNotice("Organización actualizada correctamente.");
      } else {
        const { data, error } = await supabase.from("organizations")
          .insert({ name, slug, contact_email: organizationEmailInput.trim() || null, is_active: true })
          .select("id,name,slug,contact_email,is_active").single();
        if (error) throw error;
        setOrganizationRows(rows => [...rows, data as Organization].sort((a,b) => a.name.localeCompare(b.name, "es")));
        setSelectedOrganizationId((data as Organization).id);
        setFormNotice("Organización creada. PRI inicializó sus módulos y roles predeterminados mediante los procesos configurados en la base de datos.");
      }
      setShowOrganizationForm(false); setEditingOrganizationId(null);
    } catch (error) { setFormError(error instanceof Error ? error.message : "No se pudo guardar la organización."); }
    finally { setSaving(false); }
  }

  async function saveBranch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!supabase) { setFormError("La conexión de PRI no está configurada."); return; }
    const name = branchNameInput.trim();
    const organizationId = Number(branchOrganizationInput);
    if (!name || !Number.isSafeInteger(organizationId) || !organizations.some(org => org.id === organizationId)) {
      setFormError("Selecciona una organización válida e indica el nombre de la sucursal."); return;
    }
    setSaving(true); clearMessages();
    try {
      if (editingBranchId !== null) {
        const { data, error } = await supabase.from("Supermarkets")
          .update({ name, contact_email: branchEmailInput.trim() || null, updated_at: new Date().toISOString() })
          .eq("id", editingBranchId).select("id,name,organization_id,contact_email,is_active").single();
        if (error) throw error;
        setBranchRows(rows => rows.map(row => row.id === editingBranchId ? data as Branch : row).sort((a,b) => a.name.localeCompare(b.name, "es")));
        setFormNotice("Sucursal actualizada correctamente.");
      } else {
        const { data, error } = await supabase.from("Supermarkets")
          .insert({ name, organization_id: organizationId, contact_email: branchEmailInput.trim() || null, is_active: true })
          .select("id,name,organization_id,contact_email,is_active").single();
        if (error) throw error;
        setBranchRows(rows => [...rows, data as Branch].sort((a,b) => a.name.localeCompare(b.name, "es")));
        setFormNotice("Sucursal creada y asociada a la organización seleccionada.");
      }
      setShowBranchForm(false); setEditingBranchId(null);
    } catch (error) { setFormError(error instanceof Error ? error.message : "No se pudo guardar la sucursal."); }
    finally { setSaving(false); }
  }

  async function toggleOrganization(org: Organization) {
    if (!supabase || saving) return;
    const nextActive = !org.is_active;
    const confirmation = nextActive
      ? `¿Reactivar la organización “${org.name}”?`
      : `¿Suspender “${org.name}”? Sus usuarios perderán acceso operativo mientras esté inactiva. No se eliminarán datos.`;
    if (!window.confirm(confirmation)) return;
    setSaving(true); clearMessages();
    try {
      const { data, error } = await supabase.from("organizations")
        .update({ is_active: nextActive, updated_at: new Date().toISOString() })
        .eq("id", org.id).select("id,name,slug,contact_email,is_active").single();
      if (error) throw error;
      setOrganizationRows(rows => rows.map(row => row.id === org.id ? data as Organization : row));
      setFormNotice(nextActive ? "Organización reactivada." : "Organización suspendida. Sus datos se conservaron.");
    } catch (error) { setFormError(error instanceof Error ? error.message : "No se pudo cambiar el estado de la organización."); }
    finally { setSaving(false); }
  }

  async function archiveOrganization(org: Organization) {
    if (!supabase || saving) return;
    const typedName = window.prompt(
      `Para archivar “${org.name}”, escribe el nombre exacto de la organización. Sus datos e historial se conservarán y podrás restaurarla después.`
    );
    if (typedName === null) return;
    setSaving(true); clearMessages();
    try {
      const { error } = await supabase.rpc("pri_set_organization_archived", {
        p_organization_id: org.id, p_archived: true, p_confirmation_name: typedName,
      });
      if (error) throw error;
      setOrganizationRows(rows => rows.filter(row => row.id !== org.id));
      setBranchRows(rows => rows.filter(row => row.organization_id !== org.id));
      setSelectedOrganizationId(null);
      setFormNotice(`“${org.name}” fue archivada. No se eliminaron sucursales, usuarios ni datos comerciales.`);
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "No se pudo archivar la organización.");
    } finally { setSaving(false); }
  }

  async function permanentlyDeleteOrganization(org: Organization) {
    if (!supabase || saving || deletingOrganizationId !== null) return;
    setSaving(true); setDeletingOrganizationId(org.id); clearMessages();
    try {
      const { data: preview, error: previewError } = await supabase.rpc("pri_preview_organization_permanent_deletion", {
        p_organization_id: org.id,
      });
      if (previewError) throw previewError;
      const counts = preview as Record<string, unknown>;
      const summary = Object.entries(counts)
        .filter(([key, value]) => !["organization_id", "organization_name", "archived"].includes(key) && typeof value === "number" && value > 0)
        .map(([key, value]) => `• ${key}: ${fmt(value as number)}`)
        .join("\\n");
      const detail = summary || "No se encontraron registros operativos asociados.";
      if (!window.confirm(
        `BORRADO IRREVERSIBLE\\n\\nOrganización: ${org.name}\\n\\nSe eliminarán los datos operativos de la organización, sucursales, usuarios de la organización, ventas, catálogo, inventario, importaciones y FoodTrace. Las cuentas personales y el registro de seguridad se conservarán.\\n\\nResumen detectado:\\n${detail}\\n\\n¿Continuar con la primera confirmación?`
      )) return;
      const typedName = window.prompt(`Escribe el nombre exacto para confirmar: ${org.name}`);
      if (typedName === null) return;
      const phrase = window.prompt('Última confirmación: escribe exactamente ELIMINAR PARA SIEMPRE');
      if (phrase === null) return;
      const { error } = await supabase.rpc("pri_permanently_delete_organization", {
        p_organization_id: org.id,
        p_confirmation_name: typedName,
        p_confirmation_phrase: phrase,
      });
      if (error) throw error;
      setArchivedOrganizationRows(rows => rows.filter(row => row.id !== org.id));
      setOrganizationRows(rows => rows.filter(row => row.id !== org.id));
      setBranchRows(rows => rows.filter(row => row.organization_id !== org.id));
      setSelectedOrganizationId(null);
      setFormNotice(`“${org.name}” y sus datos operativos fueron eliminados permanentemente. Las cuentas personales y el registro de seguridad se conservaron.`);
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "No se pudo eliminar permanentemente la organización.");
    } finally { setSaving(false); setDeletingOrganizationId(null); }
  }

  async function restoreOrganization(org: Organization) {
    if (!supabase || saving) return;
    if (!window.confirm(`¿Restaurar “${org.name}”? La organización volverá al directorio, pero permanecerá suspendida hasta que la reactives.`)) return;
    setSaving(true); clearMessages();
    try {
      const { error } = await supabase.rpc("pri_set_organization_archived", {
        p_organization_id: org.id, p_archived: false, p_confirmation_name: org.name,
      });
      if (error) throw error;
      setArchivedOrganizationRows(rows => rows.filter(row => row.id !== org.id));
      setOrganizationRows(rows => [...rows, { ...org, is_active: false, deleted_at: null }].sort((a,b) => a.name.localeCompare(b.name, "es")));
      const { data: restoredBranches, error: branchesError } = await supabase.from("Supermarkets")
        .select("id,name,organization_id,contact_email,is_active").eq("organization_id", org.id).order("id");
      if (!branchesError) {
        setBranchRows(rows => [...rows.filter(row => row.organization_id !== org.id), ...((restoredBranches ?? []) as Branch[])]);
      }
      setShowArchivedOrganizations(false);
      setFormNotice(`“${org.name}” fue restaurada y quedó suspendida. Puedes reactivarla desde su ficha.`);
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "No se pudo restaurar la organización.");
    } finally { setSaving(false); }
  }

  async function toggleBranch(branch: Branch) {
    if (!supabase || saving) return;
    const nextActive = !branch.is_active;
    const confirmation = nextActive
      ? `¿Reactivar la sucursal “${branch.name}”?`
      : `¿Suspender “${branch.name}”? No se eliminarán sus ventas, inventario ni historial.`;
    if (!window.confirm(confirmation)) return;
    setSaving(true); clearMessages();
    try {
      const { data, error } = await supabase.from("Supermarkets")
        .update({ is_active: nextActive, updated_at: new Date().toISOString() })
        .eq("id", branch.id).select("id,name,organization_id,contact_email,is_active").single();
      if (error) throw error;
      setBranchRows(rows => rows.map(row => row.id === branch.id ? data as Branch : row));
      setFormNotice(nextActive ? "Sucursal reactivada." : "Sucursal suspendida. Sus datos se conservaron.");
    } catch (error) { setFormError(error instanceof Error ? error.message : "No se pudo cambiar el estado de la sucursal."); }
    finally { setSaving(false); }
  }

  const organizationForm = showOrganizationForm && section === "Organizaciones" && <form className="admin-create-form" onSubmit={saveOrganization}>
    <div className="admin-form-heading"><div><h2>{editingOrganizationId !== null ? "Editar organización" : "Nueva organización"}</h2><p>{editingOrganizationId !== null ? "Actualiza los datos generales de la empresa." : "Registra una empresa en la plataforma PRI."}</p></div><button type="button" className="admin-back-button" onClick={()=>setShowOrganizationForm(false)}><X size={15}/> Cancelar</button></div>
    <div className="admin-form-grid">
      <label>Nombre de la organización<input required maxLength={120} value={organizationNameInput} onChange={e=>{setOrganizationNameInput(e.target.value);if(editingOrganizationId===null&&!organizationSlugInput)setOrganizationSlugInput(e.target.value);}} placeholder="Ej. Grupo Comercial"/></label>
      <label>Identificador (slug)<input required maxLength={80} value={organizationSlugInput} onChange={e=>setOrganizationSlugInput(e.target.value)} placeholder="grupo-comercial"/></label>
      <label>Correo de contacto<input type="email" maxLength={254} value={organizationEmailInput} onChange={e=>setOrganizationEmailInput(e.target.value)} placeholder="contacto@empresa.com"/></label>
    </div><button className="admin-primary-action" disabled={saving}>{saving ? "Guardando…" : editingOrganizationId !== null ? "Guardar cambios" : "Crear organización"}</button>
  </form>;

  const branchForm = showBranchForm && (section === "Sucursales" || (section === "Organizaciones" && selectedOrganization !== null)) && <form className="admin-create-form" onSubmit={saveBranch}>
    <div className="admin-form-heading"><div><h2>{editingBranchId !== null ? "Editar sucursal" : "Nueva sucursal"}</h2><p>{editingBranchId !== null ? "Actualiza el nombre y correo de contacto." : "Asocia la sucursal a una organización existente."}</p></div><button type="button" className="admin-back-button" onClick={()=>setShowBranchForm(false)}><X size={15}/> Cancelar</button></div>
    <div className="admin-form-grid">
      {editingBranchId === null && <label>Organización<select required value={branchOrganizationInput} onChange={e=>setBranchOrganizationInput(e.target.value)}><option value="">Selecciona una organización</option>{organizations.filter(org=>org.is_active).map(org=><option key={org.id} value={org.id}>{org.name}</option>)}</select></label>}
      {editingBranchId !== null && <label>Organización<input value={organizationName(Number(branchOrganizationInput))} disabled readOnly/></label>}
      <label>Nombre de la sucursal<input required maxLength={120} value={branchNameInput} onChange={e=>setBranchNameInput(e.target.value)} placeholder="Ej. Sucursal central"/></label>
      <label>Correo de contacto<input type="email" maxLength={254} value={branchEmailInput} onChange={e=>setBranchEmailInput(e.target.value)} placeholder="sucursal@empresa.com"/></label>
    </div><button className="admin-primary-action" disabled={saving || (editingBranchId===null && !organizations.some(org=>org.is_active))}>{saving ? "Guardando…" : editingBranchId !== null ? "Guardar cambios" : "Crear sucursal"}</button>
    {editingBranchId===null && !organizations.some(org=>org.is_active) && <p className="admin-form-hint">Primero debes crear o activar una organización.</p>}
  </form>;

  if (section === "Organizaciones") return <div className="content admin-page">
    <div className="admin-page-heading"><div><div className="eyebrow">CENTRO DE CONTROL / DIRECTORIO</div><h1>{selectedOrganization ? selectedOrganization.name : "Organizaciones"}</h1><p>{selectedOrganization ? "Ficha de organización y sucursales asociadas." : "Selecciona una empresa para consultar y administrar su ficha y sucursales."}</p></div>{!selectedOrganization && <div className="admin-detail-actions"><button className="admin-secondary-action" onClick={()=>{setShowArchivedOrganizations(value=>!value);setQuery("");clearMessages();}}><ArchiveRestore size={15}/>{showArchivedOrganizations ? "Ver activas" : `Archivadas (${archivedOrganizationRows.length})`}</button>{!showArchivedOrganizations && <button className="admin-primary-action" onClick={openOrganizationCreate}><Building2 size={16}/> Crear organización</button>}</div>}</div>
    {formError && <div className="admin-form-message error" role="alert">{formError}</div>}
    {formNotice && <div className="admin-form-message success" role="status">{formNotice}</div>}
    {organizationForm}
    {selectedOrganization ? <>
      <div className="admin-detail-actions"><button className="admin-back-button" onClick={() => {setSelectedOrganizationId(null);setShowOrganizationForm(false);}}><ArrowLeft size={16}/> Volver a organizaciones</button><div><button className="admin-secondary-action" onClick={()=>openOrganizationEdit(selectedOrganization)} disabled={saving}><Pencil size={15}/> Editar</button><button className={selectedOrganization.is_active ? "admin-danger-action" : "admin-secondary-action"} onClick={()=>void toggleOrganization(selectedOrganization)} disabled={saving}><Power size={15}/>{selectedOrganization.is_active ? "Suspender" : "Reactivar"}</button><button className="admin-danger-action" onClick={()=>void archiveOrganization(selectedOrganization)} disabled={saving}><Trash2 size={14}/> Eliminar</button></div></div>
      <div className="admin-org-detail-grid">
        <article className="admin-detail-card"><span>Estado de organización</span><strong><i className={selectedOrganization.is_active ? "admin-state-dot active" : "admin-state-dot inactive"}/>{selectedOrganization.is_active ? "Activa" : "Suspendida"}</strong></article>
        <article className="admin-detail-card"><span>Sucursales registradas</span><strong>{fmt(selectedBranches.length)}</strong></article>
        <article className="admin-detail-card"><span>Identificador</span><strong>#{selectedOrganization.id}</strong></article>
        <article className="admin-detail-card"><span>Correo de contacto</span><strong className="admin-detail-email">{selectedOrganization.contact_email || "No registrado"}</strong></article>
      </div>
      {branchForm}
      <section className="admin-panel">
        <div className="admin-panel-head"><div><h2>Sucursales de {selectedOrganization.name}</h2><p>{fmt(selectedBranches.length)} sucursales asociadas</p></div><button className="admin-primary-action" onClick={()=>openBranchCreate(selectedOrganization.id)}><Store size={15}/> Nueva sucursal</button></div>
        {selectedBranches.length ? <div className="admin-branch-grid">{selectedBranches.map(branch => <article className="admin-branch-card" key={branch.id}>
          <div className="admin-branch-card-top"><span className="admin-branch-icon"><Store size={20}/></span><span className={branch.is_active ? "admin-status active" : "admin-status inactive"}>{branch.is_active ? <CheckCircle2 size={13}/> : <CircleX size={13}/>} {branch.is_active ? "Activa" : "Suspendida"}</span></div>
          <h3>{branch.name}</h3><p>{selectedOrganization.name}</p><div className="admin-branch-meta"><span>Sucursal #{branch.id}</span><span>{branch.contact_email || "Sin correo registrado"}</span></div>
          <div className="admin-card-actions"><button className="admin-secondary-action" onClick={()=>openBranchEdit(branch)} disabled={saving}><Pencil size={14}/> Editar</button><button className={branch.is_active ? "admin-danger-action" : "admin-secondary-action"} onClick={()=>void toggleBranch(branch)} disabled={saving}><Power size={14}/>{branch.is_active ? "Suspender" : "Reactivar"}</button></div>
        </article>)}</div> : <div className="admin-card-empty"><Store size={26}/><b>Esta organización aún no tiene sucursales registradas.</b><span>Cuando se registren, aparecerán aquí.</span></div>}
      </section>
    </> : <>
      <div className="admin-stat-grid"><article className="admin-stat"><span>Organizaciones en directorio</span><strong>{fmt(organizations.length)}</strong></article><article className="admin-stat"><span>Activas</span><strong>{fmt(activeOrganizations)}</strong></article><article className="admin-stat"><span>Suspendidas</span><strong>{fmt(organizations.length-activeOrganizations)}</strong></article><article className="admin-stat"><span>Archivadas</span><strong>{fmt(archivedOrganizationRows.length)}</strong></article></div>
      <div className="admin-panel">
        <div className="admin-panel-head"><div><h2>Directorio de organizaciones</h2><p>{fmt(filteredOrganizations.length)} resultados · selecciona una tarjeta para abrirla</p></div><label className="admin-search"><Search size={16}/><input value={query} onChange={event=>setQuery(event.target.value)} placeholder="Buscar organización…"/></label></div>
        {filteredOrganizations.length ? showArchivedOrganizations
          ? <div className="admin-branch-grid">{filteredOrganizations.map(org => <article className="admin-branch-card" key={org.id}>
              <div className="admin-branch-card-top"><span className="admin-branch-icon"><Building2 size={20}/></span><span className="admin-status inactive">Archivada</span></div>
              <h3>{org.name}</h3><p>{org.slug || `Organización #${org.id}`}</p>
              <div className="admin-branch-meta"><span>Archivada el {org.deleted_at ? new Date(org.deleted_at).toLocaleDateString("es-PA") : "—"}</span><span>#{org.id}</span></div>
              <div className="admin-card-actions"><button className="admin-secondary-action" onClick={()=>void restoreOrganization(org)} disabled={saving}><ArchiveRestore size={14}/> Restaurar</button><button className="admin-danger-action" onClick={()=>void permanentlyDeleteOrganization(org)} disabled={saving || deletingOrganizationId !== null}><AlertTriangle size={14}/>{deletingOrganizationId === org.id ? "Eliminando…" : "Eliminar para siempre"}</button></div>
            </article>)}</div>
          : <div className="admin-org-card-grid">{filteredOrganizations.map(org => {
              const orgBranches = branches.filter(branch => branch.organization_id === org.id);
              return <button className="admin-org-card" key={org.id} onClick={() => {setSelectedOrganizationId(org.id);setQuery("");clearMessages();}}>
                <div className="admin-org-card-top"><span className="admin-org-icon"><Building2 size={21}/></span><span className={org.is_active ? "admin-status active" : "admin-status inactive"}>{org.is_active ? "Activa" : "Suspendida"}</span></div>
                <h3>{org.name}</h3><span className="admin-org-card-slug">{org.slug || `Organización #${org.id}`}</span>
                <div className="admin-org-card-foot"><span><Store size={15}/>{fmt(orgBranches.length)} sucursales</span><span className="admin-card-open">Abrir ficha <ArrowRight size={15}/></span></div>
              </button>;
            })}</div> : <div className="admin-card-empty">{showArchivedOrganizations ? "No hay organizaciones archivadas." : "No se encontraron organizaciones."}</div>}
      </div>
    </>}
  </div>;

  if (section === "Sucursales") return <div className="content admin-page">
    <div className="admin-page-heading"><div><div className="eyebrow">CENTRO DE CONTROL / OPERACIONES</div><h1>Sucursales</h1><p>Vista global y administración de las sucursales registradas en PRI.</p></div><button className="admin-primary-action" onClick={()=>openBranchCreate()}><Store size={16}/> Crear sucursal</button></div>
    {formError && <div className="admin-form-message error" role="alert">{formError}</div>}
    {formNotice && <div className="admin-form-message success" role="status">{formNotice}</div>}
    {branchForm}
    <div className="admin-stat-grid"><article className="admin-stat"><span>Total de sucursales</span><strong>{fmt(branches.length)}</strong></article><article className="admin-stat"><span>Activas</span><strong>{fmt(activeBranches)}</strong></article><article className="admin-stat"><span>Suspendidas</span><strong>{fmt(branches.length-activeBranches)}</strong></article></div>
    <div className="admin-panel">
      <div className="admin-panel-head"><div><h2>Directorio de sucursales</h2><p>{fmt(filteredBranches.length)} resultados</p></div><label className="admin-search"><Search size={16}/><input value={query} onChange={e=>setQuery(e.target.value)} placeholder="Buscar sucursal u organización…"/></label></div>
      {filteredBranches.length ? <div className="admin-branch-grid">{filteredBranches.map(branch => <article className="admin-branch-card" key={branch.id}>
        <div className="admin-branch-card-top"><span className="admin-branch-icon"><Store size={21}/></span><span className={branch.is_active ? "admin-status active" : "admin-status inactive"}>{branch.is_active ? <CheckCircle2 size={13}/> : <CircleX size={13}/>} {branch.is_active ? "Activa" : "Suspendida"}</span></div>
        <h3>{branch.name}</h3><p>{organizationName(branch.organization_id)}</p><div className="admin-branch-meta"><span>Sucursal #{branch.id}</span><span>{branch.contact_email || "Sin correo registrado"}</span></div>
        <div className="admin-card-actions"><button className="admin-secondary-action" onClick={()=>openBranchEdit(branch)} disabled={saving}><Pencil size={14}/> Editar</button><button className={branch.is_active ? "admin-danger-action" : "admin-secondary-action"} onClick={()=>void toggleBranch(branch)} disabled={saving}><Power size={14}/>{branch.is_active ? "Suspender" : "Reactivar"}</button></div>
      </article>)}</div> : <div className="admin-card-empty"><Store size={28}/><b>No hay sucursales que coincidan con la búsqueda.</b><span>Prueba con otro nombre o revisa las organizaciones registradas.</span></div>}
    </div>
  </div>;

  if (section === "Usuarios y accesos") return <UserAccessCenter principal={principal}/>;

  if (["Módulos y licencias", "Auditoría", "Configuración global"].includes(section)) {
    return <SuperAdminDataCenter section={section} organizations={organizations} branches={branches}/>;
  }

  return <div className="content admin-page">
    <div className="admin-page-heading"><div><div className="eyebrow">PRI / ADMINISTRACIÓN GLOBAL</div><h1>Centro de control</h1><p>Supervisa organizaciones, sucursales y el estado general de la plataforma.</p></div><span className="admin-readonly"><ShieldCheck size={15}/> Sesión Super Admin</span></div>
    <div className="admin-stat-grid"><article className="admin-stat"><span><Building2 size={15}/> Organizaciones</span><strong>{fmt(organizations.length)}</strong><small>{fmt(activeOrganizations)} activas</small></article><article className="admin-stat"><span><Store size={15}/> Sucursales</span><strong>{fmt(branches.length)}</strong><small>{fmt(activeBranches)} activas</small></article><article className="admin-stat"><span><Blocks size={15}/> Módulos habilitados</span><strong>—</strong><small>Consulta por organización</small></article><article className="admin-stat"><span><Users size={15}/> Usuarios</span><strong>—</strong><small>Directorio global pendiente</small></article></div>
    <div className="admin-shortcuts"><button onClick={()=>onNavigate("Organizaciones")}><Building2 size={19}/><span><b>Administrar organizaciones</b><small>Consultar y editar empresas y sucursales</small></span></button><button onClick={()=>onNavigate("Sucursales")}><Store size={19}/><span><b>Administrar sucursales</b><small>Administrar todas las ubicaciones registradas</small></span></button></div>
    <section className="admin-panel"><div className="admin-panel-head"><div><h2>Organizaciones recientes</h2><p>Datos consultados desde Supabase</p></div></div><div className="admin-org-list">
      {organizations.slice(0,6).map(org=><div className="admin-org-row" key={org.id}><span className="admin-org-icon"><Building2 size={17}/></span><span className="admin-org-name"><b>{org.name}</b><small>{fmt(branches.filter(branch=>branch.organization_id===org.id).length)} sucursales</small></span><span className={org.is_active?"admin-status active":"admin-status inactive"}>{org.is_active?"Activa":"Suspendida"}</span></div>)}
      {!organizations.length && <p className="admin-empty">No hay organizaciones visibles para esta cuenta.</p>}
    </div></section>
  </div>;
}
