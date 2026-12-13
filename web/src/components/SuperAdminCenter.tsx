import { useMemo, useState, type FormEvent } from "react";
import { Activity, ArrowLeft, ArrowRight, Blocks, Building2, CheckCircle2, CircleX, Search, ShieldCheck, Store, Users } from "lucide-react";
import type { Organization, Branch } from "../lib/workspace";
import { supabase } from "../lib/supabase";

interface Props {
  section: string;
  organizations: Organization[];
  branches: Branch[];
  onNavigate: (section: string) => void;
}

const fmt = (value: number) => new Intl.NumberFormat("es-PA").format(value);

export function SuperAdminCenter({ section, organizations: initialOrganizations, branches: initialBranches, onNavigate }: Props) {
  const [organizationRows, setOrganizationRows] = useState(initialOrganizations);
  const [branchRows, setBranchRows] = useState(initialBranches);
  const [showOrganizationForm, setShowOrganizationForm] = useState(false);
  const [showBranchForm, setShowBranchForm] = useState(false);
  const [organizationNameInput, setOrganizationNameInput] = useState("");
  const [organizationSlugInput, setOrganizationSlugInput] = useState("");
  const [organizationEmailInput, setOrganizationEmailInput] = useState("");
  const [branchNameInput, setBranchNameInput] = useState("");
  const [branchEmailInput, setBranchEmailInput] = useState("");
  const [branchOrganizationInput, setBranchOrganizationInput] = useState("");
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const [formNotice, setFormNotice] = useState("");
  const organizations = organizationRows;
  const branches = branchRows;

  async function createOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!supabase) { setFormError("La conexión de PRI no está configurada."); return; }
    const name = organizationNameInput.trim();
    const slug = organizationSlugInput.trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    if (!name || !slug) { setFormError("Indica el nombre y un identificador válido."); return; }
    setSaving(true); setFormError(""); setFormNotice("");
    try {
      const { data, error } = await supabase.from("organizations").insert({ name, slug, contact_email: organizationEmailInput.trim() || null, is_active: true }).select("id,name,slug,contact_email,is_active").single();
      if (error) throw error;
      setOrganizationRows(current => [...current, data as Organization].sort((a,b) => a.name.localeCompare(b.name, "es")));
      setOrganizationNameInput(""); setOrganizationSlugInput(""); setOrganizationEmailInput(""); setShowOrganizationForm(false);
      setFormNotice("Organización creada. PRI inicializó sus módulos y roles predeterminados mediante los procesos configurados en la base de datos.");
    } catch (error) { setFormError(error instanceof Error ? error.message : "No se pudo crear la organización."); }
    finally { setSaving(false); }
  }

  async function createBranch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!supabase) { setFormError("La conexión de PRI no está configurada."); return; }
    const name = branchNameInput.trim(); const organizationId = Number(branchOrganizationInput);
    if (!name || !Number.isSafeInteger(organizationId) || !organizations.some(org => org.id === organizationId)) { setFormError("Selecciona una organización válida e indica el nombre de la sucursal."); return; }
    setSaving(true); setFormError(""); setFormNotice("");
    try {
      const { data, error } = await supabase.from("Supermarkets").insert({ name, organization_id: organizationId, contact_email: branchEmailInput.trim() || null, is_active: true }).select("id,name,organization_id,contact_email,is_active").single();
      if (error) throw error;
      setBranchRows(current => [...current, data as Branch].sort((a,b) => a.name.localeCompare(b.name, "es")));
      setBranchNameInput(""); setBranchEmailInput(""); setBranchOrganizationInput(""); setShowBranchForm(false);
      setFormNotice("Sucursal creada y asociada a la organización seleccionada.");
    } catch (error) { setFormError(error instanceof Error ? error.message : "No se pudo crear la sucursal."); }
    finally { setSaving(false); }
  }
  const [query, setQuery] = useState("");
  const [selectedOrganizationId, setSelectedOrganizationId] = useState<number | null>(null);
  const activeOrganizations = organizations.filter(item => item.is_active).length;
  const activeBranches = branches.filter(item => item.is_active).length;
  const organizationName = (id: number) => organizations.find(item => item.id === id)?.name ?? "Organización no encontrada";
  const normalizedQuery = query.trim().toLocaleLowerCase("es");
  const filteredOrganizations = useMemo(() => organizations.filter(item =>
    !normalizedQuery || [item.name, item.slug ?? "", item.contact_email ?? "", String(item.id)].some(value => value.toLocaleLowerCase("es").includes(normalizedQuery))
  ), [organizations, normalizedQuery]);
  const filteredBranches = useMemo(() => branches.filter(item =>
    !normalizedQuery || [item.name, organizationName(item.organization_id), item.contact_email ?? "", String(item.id)].some(value => value.toLocaleLowerCase("es").includes(normalizedQuery))
  ), [branches, organizations, normalizedQuery]);
  const selectedOrganization = organizations.find(item => item.id === selectedOrganizationId) ?? null;
  const selectedBranches = selectedOrganization ? branches.filter(item => item.organization_id === selectedOrganization.id) : [];

  if (section === "Organizaciones") return <div className="content admin-page">
    <div className="admin-page-heading"><div><div className="eyebrow">CENTRO DE CONTROL / DIRECTORIO</div><h1>{selectedOrganization ? selectedOrganization.name : "Organizaciones"}</h1><p>{selectedOrganization ? "Ficha de organización y sucursales asociadas." : "Selecciona una empresa para consultar su ficha y sus sucursales."}</p></div>{!selectedOrganization && <button className="admin-primary-action" onClick={() => {setShowOrganizationForm(value=>!value);setFormError("");setFormNotice("");}}><Building2 size={16}/> Crear organización</button>}</div>
{formError && <div className="admin-form-message error" role="alert">{formError}</div>}
{formNotice && <div className="admin-form-message success" role="status">{formNotice}</div>}
{showOrganizationForm && section === "Organizaciones" && <form className="admin-create-form" onSubmit={createOrganization}>
<div className="admin-form-heading"><div><h2>Nueva organización</h2><p>Registra una empresa en la plataforma PRI.</p></div><button type="button" className="admin-back-button" onClick={()=>setShowOrganizationForm(false)}>Cancelar</button></div>
<div className="admin-form-grid">
<label>Nombre de la organización<input required maxLength={120} value={organizationNameInput} onChange={e=>{setOrganizationNameInput(e.target.value);if(!organizationSlugInput)setOrganizationSlugInput(e.target.value);}} placeholder="Ej. Grupo Comercial"/></label>
<label>Identificador (slug)<input required maxLength={80} value={organizationSlugInput} onChange={e=>setOrganizationSlugInput(e.target.value)} placeholder="grupo-comercial"/></label>
<label>Correo de contacto<input type="email" maxLength={254} value={organizationEmailInput} onChange={e=>setOrganizationEmailInput(e.target.value)} placeholder="contacto@empresa.com"/></label>
</div><button className="admin-primary-action" disabled={saving}>{saving ? "Creando…" : "Crear organización"}</button></form>}
    {selectedOrganization ? <>
      <button className="admin-back-button" onClick={() => setSelectedOrganizationId(null)}><ArrowLeft size={16}/> Volver a organizaciones</button>
      <div className="admin-org-detail-grid">
        <article className="admin-detail-card"><span>Estado de organización</span><strong><i className={selectedOrganization.is_active ? "admin-state-dot active" : "admin-state-dot inactive"}/>{selectedOrganization.is_active ? "Activa" : "Inactiva"}</strong></article>
        <article className="admin-detail-card"><span>Sucursales registradas</span><strong>{fmt(selectedBranches.length)}</strong></article>
        <article className="admin-detail-card"><span>Identificador</span><strong>#{selectedOrganization.id}</strong></article>
        <article className="admin-detail-card"><span>Correo de contacto</span><strong className="admin-detail-email">{selectedOrganization.contact_email || "No registrado"}</strong></article>
      </div>
      <section className="admin-panel">
        <div className="admin-panel-head"><div><h2>Sucursales de {selectedOrganization.name}</h2><p>{fmt(selectedBranches.length)} sucursales asociadas</p></div></div>
        {selectedBranches.length ? <div className="admin-branch-grid">{selectedBranches.map(branch => <article className="admin-branch-card" key={branch.id}>
          <div className="admin-branch-card-top"><span className="admin-branch-icon"><Store size={20}/></span><span className={branch.is_active ? "admin-status active" : "admin-status inactive"}>{branch.is_active ? <CheckCircle2 size={13}/> : <CircleX size={13}/>} {branch.is_active ? "Activa" : "Inactiva"}</span></div>
          <h3>{branch.name}</h3><p>{selectedOrganization.name}</p><div className="admin-branch-meta"><span>Sucursal #{branch.id}</span><span>{branch.contact_email || "Sin correo registrado"}</span></div>
        </article>)}</div> : <div className="admin-card-empty"><Store size={26}/><b>Esta organización aún no tiene sucursales registradas.</b><span>Cuando se registren, aparecerán aquí.</span></div>}
      </section>
    </> : <>
      <div className="admin-stat-grid">
        <article className="admin-stat"><span>Total de organizaciones</span><strong>{fmt(organizations.length)}</strong></article>
        <article className="admin-stat"><span>Activas</span><strong>{fmt(activeOrganizations)}</strong></article>
        <article className="admin-stat"><span>Inactivas</span><strong>{fmt(organizations.length-activeOrganizations)}</strong></article>
      </div>
      <div className="admin-panel">
        <div className="admin-panel-head"><div><h2>Directorio de organizaciones</h2><p>{fmt(filteredOrganizations.length)} resultados · selecciona una tarjeta para abrirla</p></div><label className="admin-search"><Search size={16}/><input value={query} onChange={event=>setQuery(event.target.value)} placeholder="Buscar organización…"/></label></div>
        {filteredOrganizations.length ? <div className="admin-org-card-grid">{filteredOrganizations.map(org => {
          const orgBranches = branches.filter(branch => branch.organization_id === org.id);
          return <button className="admin-org-card" key={org.id} onClick={() => {setSelectedOrganizationId(org.id);setQuery("");}}>
            <div className="admin-org-card-top"><span className="admin-org-icon"><Building2 size={21}/></span><span className={org.is_active ? "admin-status active" : "admin-status inactive"}>{org.is_active ? "Activa" : "Inactiva"}</span></div>
            <h3>{org.name}</h3><span className="admin-org-card-slug">{org.slug || `Organización #${org.id}`}</span>
            <div className="admin-org-card-foot"><span><Store size={15}/>{fmt(orgBranches.length)} sucursales</span><span className="admin-card-open">Abrir ficha <ArrowRight size={15}/></span></div>
          </button>;
        })}</div> : <div className="admin-card-empty">No se encontraron organizaciones.</div>}
      </div>
    </>}
  </div>;

  if (section === "Sucursales") return <div className="content admin-page">
    <div className="admin-page-heading"><div><div className="eyebrow">CENTRO DE CONTROL / OPERACIONES</div><h1>Sucursales</h1><p>Vista global de las sucursales registradas en las organizaciones de PRI.</p></div><button className="admin-primary-action" onClick={() => {setShowBranchForm(value=>!value);setFormError("");setFormNotice("");}}><Store size={16}/> Crear sucursal</button></div>
{formError && <div className="admin-form-message error" role="alert">{formError}</div>}
{formNotice && <div className="admin-form-message success" role="status">{formNotice}</div>}
{showBranchForm && <form className="admin-create-form" onSubmit={createBranch}>
<div className="admin-form-heading"><div><h2>Nueva sucursal</h2><p>Asocia la sucursal a una organización existente.</p></div><button type="button" className="admin-back-button" onClick={()=>setShowBranchForm(false)}>Cancelar</button></div>
<div className="admin-form-grid">
<label>Organización<select required value={branchOrganizationInput} onChange={e=>setBranchOrganizationInput(e.target.value)}><option value="">Selecciona una organización</option>{organizations.filter(org=>org.is_active).map(org=><option key={org.id} value={org.id}>{org.name}</option>)}</select></label>
<label>Nombre de la sucursal<input required maxLength={120} value={branchNameInput} onChange={e=>setBranchNameInput(e.target.value)} placeholder="Ej. Sucursal central"/></label>
<label>Correo de contacto<input type="email" maxLength={254} value={branchEmailInput} onChange={e=>setBranchEmailInput(e.target.value)} placeholder="sucursal@empresa.com"/></label>
</div><button className="admin-primary-action" disabled={saving || !organizations.some(org=>org.is_active)}>{saving ? "Creando…" : "Crear sucursal"}</button>
{!organizations.some(org=>org.is_active) && <p className="admin-form-hint">Primero debes crear o activar una organización.</p>}</form>}
    <div className="admin-stat-grid">
      <article className="admin-stat"><span>Total de sucursales</span><strong>{fmt(branches.length)}</strong></article>
      <article className="admin-stat"><span>Activas</span><strong>{fmt(activeBranches)}</strong></article>
      <article className="admin-stat"><span>Inactivas</span><strong>{fmt(branches.length-activeBranches)}</strong></article>
    </div>
    <div className="admin-panel">
      <div className="admin-panel-head"><div><h2>Directorio de sucursales</h2><p>{fmt(filteredBranches.length)} resultados</p></div><label className="admin-search"><Search size={16}/><input value={query} onChange={event=>setQuery(event.target.value)} placeholder="Buscar sucursal u organización…"/></label></div>
      {filteredBranches.length ? <div className="admin-branch-grid">{filteredBranches.map(branch => <article className="admin-branch-card" key={branch.id}>
        <div className="admin-branch-card-top"><span className="admin-branch-icon"><Store size={21}/></span><span className={branch.is_active ? "admin-status active" : "admin-status inactive"}>{branch.is_active ? <CheckCircle2 size={13}/> : <CircleX size={13}/>} {branch.is_active ? "Activa" : "Inactiva"}</span></div>
        <h3>{branch.name}</h3><p>{organizationName(branch.organization_id)}</p>
        <div className="admin-branch-meta"><span>Sucursal #{branch.id}</span><span>{branch.contact_email || "Sin correo registrado"}</span></div>
      </article>)}</div> : <div className="admin-card-empty"><Store size={28}/><b>No hay sucursales que coincidan con la búsqueda.</b><span>Prueba con otro nombre o revisa las organizaciones registradas.</span></div>}
    </div>
  </div>;

  const comingSoon: Record<string, {description:string;icon: typeof Users}> = {
    "Usuarios y accesos": {description:"Administración global de cuentas, roles y asignaciones. Se conectará a los controles de acceso existentes antes de habilitar cambios.",icon:Users},
    "Módulos y licencias": {description:"Consulta y administración de módulos habilitados por organización. La vista de cambios requiere confirmaciones y auditoría.",icon:Blocks},
    "Auditoría": {description:"Historial administrativo y eventos de seguridad. Se incorporará con filtros y trazabilidad de origen.",icon:Activity},
    "Configuración global": {description:"Parámetros generales de la plataforma. Los cambios se habilitarán con validación y registro de auditoría.",icon:ShieldCheck},
  };
  const placeholder = comingSoon[section];
  if (placeholder) {
    const Icon = placeholder.icon;
    return <div className="content admin-page"><div className="admin-page-heading"><div><div className="eyebrow">CENTRO DE CONTROL</div><h1>{section}</h1><p>{placeholder.description}</p></div><span className="admin-readonly"><ShieldCheck size={15}/> Solo Super Admin</span></div><section className="admin-panel admin-coming"><Icon size={32}/><h2>Administración segura en preparación</h2><p>Esta sección todavía no ejecuta cambios. No se han modificado datos ni permisos.</p></section></div>;
  }

  return <div className="content admin-page">
    <div className="admin-page-heading"><div><div className="eyebrow">PRI / ADMINISTRACIÓN GLOBAL</div><h1>Centro de control</h1><p>Supervisa organizaciones, sucursales y el estado general de la plataforma.</p></div><span className="admin-readonly"><ShieldCheck size={15}/> Sesión Super Admin</span></div>
    <div className="admin-stat-grid">
      <article className="admin-stat"><span><Building2 size={15}/> Organizaciones</span><strong>{fmt(organizations.length)}</strong><small>{fmt(activeOrganizations)} activas</small></article>
      <article className="admin-stat"><span><Store size={15}/> Sucursales</span><strong>{fmt(branches.length)}</strong><small>{fmt(activeBranches)} activas</small></article>
      <article className="admin-stat"><span><Blocks size={15}/> Módulos habilitados</span><strong>—</strong><small>Consulta por organización</small></article>
      <article className="admin-stat"><span><Users size={15}/> Usuarios</span><strong>—</strong><small>Directorio global pendiente</small></article>
    </div>
    <div className="admin-shortcuts">
      <button onClick={()=>onNavigate("Organizaciones")}><Building2 size={19}/><span><b>Administrar organizaciones</b><small>Consultar empresas y sucursales asociadas</small></span></button>
      <button onClick={()=>onNavigate("Sucursales")}><Store size={19}/><span><b>Administrar sucursales</b><small>Consultar todas las ubicaciones registradas</small></span></button>
    </div>
    <section className="admin-panel"><div className="admin-panel-head"><div><h2>Organizaciones recientes</h2><p>Datos consultados desde Supabase</p></div></div><div className="admin-org-list">
      {organizations.slice(0,6).map(org=><div className="admin-org-row" key={org.id}><span className="admin-org-icon"><Building2 size={17}/></span><span className="admin-org-name"><b>{org.name}</b><small>{fmt(branches.filter(branch=>branch.organization_id===org.id).length)} sucursales</small></span><span className={org.is_active?"admin-status active":"admin-status inactive"}>{org.is_active?"Activa":"Inactiva"}</span></div>)}
      {!organizations.length && <p className="admin-empty">No hay organizaciones visibles para esta cuenta.</p>}
    </div></section>
  </div>;
}
