import { useEffect, useState } from "react";
import { BrainCircuit, CreditCard, Eye, RefreshCw, ShieldCheck, Store } from "lucide-react";
import { supabase } from "../lib/supabase";
import type { Organization, Branch } from "../lib/workspace";

type Props = { section: string; organizations: Organization[]; branches: Branch[] };

const roleInfo = {
  owner: { label: "Owner", description: "Visión completa de la organización y sus sucursales autorizadas.", pages: ["Inicio", "Ventas", "Inventario", "Productos", "Importaciones", "Precios", "Reportes", "Organización", "Personal"] },
  manager: { label: "Manager", description: "Supervisión de la operación diaria y administración operativa.", pages: ["Inicio", "Ventas", "Inventario", "Productos", "Importaciones", "Precios", "Reportes"] },
  analyst: { label: "Analyst", description: "Consulta de indicadores y análisis empresarial, sin edición.", pages: ["Inicio", "Ventas", "Inventario", "Productos", "Importaciones", "Precios", "Reportes"] },
  employee: { label: "Employee", description: "Consulta de información operativa de su sucursal asignada.", pages: ["Inicio", "Ventas", "Inventario", "Productos"] },
} as const;

const sampleSales = [
  { date: "24 nov", sales: "$1,845.50", units: "312" },
  { date: "25 nov", sales: "$2,130.25", units: "354" },
  { date: "26 nov", sales: "$1,978.00", units: "329" },
  { date: "27 nov", sales: "$2,460.75", units: "401" },
];
const demoProducts = [
  ["DEMO-001", "Arroz especial 5 lb", "Abarrotes", "Activo"],
  ["DEMO-002", "Aceite vegetal 1 L", "Abarrotes", "Activo"],
  ["DEMO-003", "Leche entera 1 L", "Lácteos", "Activo"],
];

export function SuperAdminExtended({ section, organizations, branches }: Props) {
  const [role, setRole] = useState<keyof typeof roleInfo>("owner");
  const [page, setPage] = useState("Inicio");
  const [orgModules, setOrgModules] = useState<Array<{ organization_id: number; module_key: string; is_enabled: boolean }>>([]);
  const [aiModel, setAiModel] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!supabase) { setError("La conexión de PRI no está configurada."); setLoading(false); return; }
    let alive = true;
    async function load() {
      setLoading(true); setError("");
      const [modules, settings] = await Promise.all([
        supabase!.from("organization_modules").select("organization_id,module_key,is_enabled").order("organization_id"),
        supabase!.from("pri_ai_settings").select("model").eq("id", 1).maybeSingle(),
      ]);
      if (!alive) return;
      if (modules.error) setError("No se pudo consultar el estado de los módulos y licencias.");
      else setOrgModules((modules.data ?? []) as typeof orgModules);
      if (!settings.error) setAiModel(settings.data?.model ?? null);
      setLoading(false);
    }
    void load();
    return () => { alive = false; };
  }, []);

  const moduleLabel = (key: string) => ({ retail_core: "Retail Core", foodtrace: "FoodTrace", pri_intelligence: "PRI Intelligence" }[key] ?? key);
  const orgName = (id: number) => organizations.find(org => org.id === id)?.name ?? `Organización #${id}`;
  const info = roleInfo[role];
  const activeBranches = branches.filter(branch => branch.is_active);

  return <div className="content admin-page">
    <div className="admin-page-heading"><div><div className="eyebrow">CENTRO DE CONTROL / {section.toUpperCase()}</div><h1>{section}</h1><p>{section === "Vista previa del Workspace" ? "Explora una representación de la experiencia de cada rol, aislada de los datos reales de clientes." : section === "PRI AI" ? "Estado de configuración de la inteligencia asistida de PRI." : "Consulta el estado de los módulos habilitados por organización y las capacidades comerciales disponibles."}</p></div><span className="admin-readonly"><ShieldCheck size={15}/> Solo Super Admin</span></div>

    {section === "Vista previa del Workspace" && <>
      <div className="admin-panel">
        <div className="admin-panel-head"><div><h2><Eye size={17}/> Simulador de Workspace</h2><p>Todos los datos de esta vista son ficticios. No consulta ni modifica cuentas de clientes.</p></div></div>
        <div className="products-controls">
          <label className="products-active">Rol a simular <select value={role} onChange={e=>{const next=e.target.value as keyof typeof roleInfo;setRole(next);setPage("Inicio");}}>{Object.entries(roleInfo).map(([key,value])=><option key={key} value={key}>{value.label}</option>)}</select></label>
          <label className="products-active">Sucursal de muestra <select defaultValue="Sucursal Santiago"><option>Sucursal Santiago</option><option>Sucursal Chitré</option><option>Todas mis sucursales</option></select></label>
        </div>
        <div className="admin-stat-grid"><article className="admin-stat"><span>Ingresos del período · muestra</span><strong>$13,418.60</strong></article><article className="admin-stat"><span>Productos · muestra</span><strong>128</strong></article><article className="admin-stat"><span>Alertas de stock · muestra</span><strong>2</strong></article></div>
        <p className="admin-form-hint">{info.description}</p>
        <div className="admin-shortcuts">{info.pages.map(item=><button key={item} className={page===item?"selected":""} onClick={()=>setPage(item)}><Store size={16}/><span><b>{item}</b><small>Vista demostrativa</small></span></button>)}</div>
        <section className="admin-panel"><div className="admin-panel-head"><div><h2>{page} · {info.label}</h2><p>Supermercado Demo S.A. · información sintética</p></div><span className="admin-readonly">DEMO</span></div>
          {page==="Ventas" || page==="Reportes" ? <div className="products-table-wrap"><table className="products-table"><thead><tr><th>Fecha</th><th>Ingresos</th><th>Unidades</th></tr></thead><tbody>{sampleSales.map(row=><tr key={row.date}><td>{row.date}</td><td>{row.sales}</td><td>{row.units}</td></tr>)}</tbody></table></div>
          : page==="Productos" || page==="Inventario" ? <div className="products-table-wrap"><table className="products-table"><thead><tr><th>SKU</th><th>Producto</th><th>Categoría</th><th>Estado</th></tr></thead><tbody>{demoProducts.map(row=><tr key={row[0]}>{row.map((cell,i)=><td key={i}>{cell}</td>)}</tr>)}</tbody></table></div>
          : <div className="admin-card-empty">Esta sección está representada en el simulador. La vista no guarda cambios ni utiliza datos reales.</div>}
        </section>
      </div>
    </>}

    {section === "PRI AI" && <>
      <div className="admin-stat-grid"><article className="admin-stat"><span>Modelo configurado</span><strong>{loading ? "Consultando…" : aiModel ?? "No disponible"}</strong></article><article className="admin-stat"><span>Proveedor</span><strong>Cloudflare Workers AI</strong></article><article className="admin-stat"><span>Modo de datos</span><strong>Solo lectura</strong></article></div>
      {error && <div className="admin-form-message error">{error}</div>}
      <section className="admin-panel"><div className="admin-panel-head"><div><h2><BrainCircuit size={18}/> PRI AI · Estado del servicio</h2><p>La configuración se consulta desde Supabase con la sesión autenticada.</p></div><button className="admin-secondary-action" onClick={()=>window.location.reload()}><RefreshCw size={15}/> Actualizar</button></div>
        <div className="admin-card-empty"><b>La interfaz conversacional web aún no está conectada al orquestador seguro de PRI AI.</b><span>Esta pantalla no enviará prompts ni simulará respuestas. El asistente original depende de un servicio servidor que valida identidad, permisos, alcance y uso del modelo. La conexión deberá implementarse en Cloudflare Workers antes de habilitar el chat.</span></div>
      </section>
    </>}

    {section === "Suscripciones" && <>
      <div className="admin-stat-grid"><article className="admin-stat"><span>Organizaciones</span><strong>{organizations.length}</strong></article><article className="admin-stat"><span>Módulos registrados</span><strong>{orgModules.length}</strong></article><article className="admin-stat"><span>Facturación activa</span><strong>No configurada</strong></article></div>
      {error && <div className="admin-form-message error">{error}</div>}
      <section className="admin-panel"><div className="admin-panel-head"><div><h2><CreditCard size={18}/> Licencias y módulos contratados</h2><p>Estado real de entitlements. No se infieren planes, precios ni pagos.</p></div></div>
        {loading ? <div className="admin-card-empty">Consultando Supabase…</div> : <div className="products-table-wrap"><table className="products-table"><thead><tr><th>Organización</th><th>Módulo</th><th>Estado</th></tr></thead><tbody>{orgModules.map((item,index)=><tr key={item.organization_id+"-"+item.module_key+"-"+index}><td><b>{orgName(item.organization_id)}</b></td><td>{moduleLabel(item.module_key)}</td><td><span className={item.is_enabled?"status-pill active":"status-pill"}>{item.is_enabled?"Habilitado":"Deshabilitado"}</span></td></tr>)}</tbody></table>{!orgModules.length&&<div className="admin-card-empty">No hay licencias de módulos registradas.</div>}</div>}
      </section>
      <section className="admin-panel"><div className="admin-panel-head"><div><h2>Estado comercial</h2><p>Capacidades disponibles en la estructura actual de PRI.</p></div></div><div className="admin-card-empty"><b>Planes, cobros, facturas y pagos todavía no están implementados.</b><span>El proyecto conserva el diseño técnico para cuotas de PRI AI, pero no existe todavía un ledger de facturación ni una tabla de suscripciones. Por seguridad, esta sección muestra únicamente licencias reales y no inventa importes o estados de pago.</span></div></section>
    </>}
    <div className="footer-note"><ShieldCheck size={14}/> {section==="Vista previa del Workspace" ? "Datos ficticios y aislados; no se realizan escrituras." : "Información limitada a registros consultados desde la sesión autenticada."}</div>
  </div>;
}
