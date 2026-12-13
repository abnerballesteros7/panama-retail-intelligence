import { useMemo, useState } from "react";
import { Activity, Blocks, Building2, CheckCircle2, CircleX, Search, ShieldCheck, Store, Users } from "lucide-react";
import type { Organization, Branch } from "../lib/workspace";

interface Props {
  section: string;
  organizations: Organization[];
  branches: Branch[];
}

const fmt = (value: number) => new Intl.NumberFormat("es-PA").format(value);

export function SuperAdminCenter({ section, organizations, branches }: Props) {
  const [query, setQuery] = useState("");
  const activeOrganizations = organizations.filter(item => item.is_active).length;
  const activeBranches = branches.filter(item => item.is_active).length;
  const organizationName = (id: number) => organizations.find(item => item.id === id)?.name ?? "Organización no encontrada";
  const normalizedQuery = query.trim().toLocaleLowerCase("es");
  const filteredOrganizations = useMemo(() => organizations.filter(item =>
    !normalizedQuery || [item.name, item.slug ?? "", item.contact_email ?? "", String(item.id)].some(value => value.toLocaleLowerCase("es").includes(normalizedQuery))
  ), [organizations, normalizedQuery]);
  const filteredBranches = useMemo(() => branches.filter(item =>
    !normalizedQuery || [item.name, organizationName(item.organization_id), item.contact_email ?? "", String(item.id)].some(value => value.toLocaleLowerCase("es").includes(normalizedQuery))
  ), [branches, normalizedQuery]);

  if (section === "Organizaciones") return <div className="content admin-page">
    <div className="admin-page-heading"><div><div className="eyebrow">CENTRO DE CONTROL / DIRECTORIO</div><h1>Organizaciones</h1><p>Empresas registradas en PRI y su estado actual.</p></div><span className="admin-readonly"><ShieldCheck size={15}/> Vista administrativa</span></div>
    <div className="admin-stat-grid">
      <article className="admin-stat"><span>Total de organizaciones</span><strong>{fmt(organizations.length)}</strong></article>
      <article className="admin-stat"><span>Activas</span><strong>{fmt(activeOrganizations)}</strong></article>
      <article className="admin-stat"><span>Inactivas</span><strong>{fmt(organizations.length-activeOrganizations)}</strong></article>
    </div>
    <section className="admin-panel">
      <div className="admin-panel-head"><div><h2>Directorio de organizaciones</h2><p>{fmt(filteredOrganizations.length)} resultados</p></div><label className="admin-search"><Search size={16}/><input value={query} onChange={event=>setQuery(event.target.value)} placeholder="Buscar organización…"/></label></div>
      <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>Organización</th><th>Identificador</th><th>Correo de contacto</th><th>Sucursales</th><th>Estado</th></tr></thead><tbody>
        {filteredOrganizations.map(org=><tr key={org.id}><td><b>{org.name}</b><small>ID #{org.id}</small></td><td>{org.slug || "—"}</td><td>{org.contact_email || "—"}</td><td>{fmt(branches.filter(branch=>branch.organization_id===org.id).length)}</td><td><span className={org.is_active?"admin-status active":"admin-status inactive"}>{org.is_active?<CheckCircle2 size={14}/>:<CircleX size={14}/>} {org.is_active?"Activa":"Inactiva"}</span></td></tr>)}
        {!filteredOrganizations.length && <tr><td colSpan={5} className="admin-empty">No se encontraron organizaciones.</td></tr>}
      </tbody></table></div>
    </section>
  </div>;

  if (section === "Sucursales") return <div className="content admin-page">
    <div className="admin-page-heading"><div><div className="eyebrow">CENTRO DE CONTROL / OPERACIONES</div><h1>Sucursales</h1><p>Directorio global de sucursales y su organización propietaria.</p></div><span className="admin-readonly"><ShieldCheck size={15}/> Vista administrativa</span></div>
    <div className="admin-stat-grid">
      <article className="admin-stat"><span>Total de sucursales</span><strong>{fmt(branches.length)}</strong></article>
      <article className="admin-stat"><span>Activas</span><strong>{fmt(activeBranches)}</strong></article>
      <article className="admin-stat"><span>Inactivas</span><strong>{fmt(branches.length-activeBranches)}</strong></article>
    </div>
    <section className="admin-panel">
      <div className="admin-panel-head"><div><h2>Directorio de sucursales</h2><p>{fmt(filteredBranches.length)} resultados</p></div><label className="admin-search"><Search size={16}/><input value={query} onChange={event=>setQuery(event.target.value)} placeholder="Buscar sucursal u organización…"/></label></div>
      <div className="admin-table-wrap"><table className="admin-table"><thead><tr><th>Sucursal</th><th>Organización</th><th>Correo de contacto</th><th>ID</th><th>Estado</th></tr></thead><tbody>
        {filteredBranches.map(branch=><tr key={branch.id}><td><b>{branch.name}</b></td><td>{organizationName(branch.organization_id)}</td><td>{branch.contact_email || "—"}</td><td>#{branch.id}</td><td><span className={branch.is_active?"admin-status active":"admin-status inactive"}>{branch.is_active?<CheckCircle2 size={14}/>:<CircleX size={14}/>} {branch.is_active?"Activa":"Inactiva"}</span></td></tr>)}
        {!filteredBranches.length && <tr><td colSpan={5} className="admin-empty">No se encontraron sucursales.</td></tr>}
      </tbody></table></div>
    </section>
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
      <button onClick={()=>window.dispatchEvent(new CustomEvent("pri-admin-navigate",{detail:"Organizaciones"}))}><Building2 size={19}/><span><b>Administrar organizaciones</b><small>Consultar empresas y sucursales asociadas</small></span></button>
      <button onClick={()=>window.dispatchEvent(new CustomEvent("pri-admin-navigate",{detail:"Sucursales"}))}><Store size={19}/><span><b>Administrar sucursales</b><small>Consultar todas las ubicaciones registradas</small></span></button>
    </div>
    <section className="admin-panel"><div className="admin-panel-head"><div><h2>Organizaciones recientes</h2><p>Datos consultados desde Supabase</p></div></div><div className="admin-org-list">
      {organizations.slice(0,6).map(org=><div className="admin-org-row" key={org.id}><span className="admin-org-icon"><Building2 size={17}/></span><span className="admin-org-name"><b>{org.name}</b><small>{fmt(branches.filter(branch=>branch.organization_id===org.id).length)} sucursales</small></span><span className={org.is_active?"admin-status active":"admin-status inactive"}>{org.is_active?"Activa":"Inactiva"}</span></div>)}
      {!organizations.length && <p className="admin-empty">No hay organizaciones visibles para esta cuenta.</p>}
    </div></section>
  </div>;
}
