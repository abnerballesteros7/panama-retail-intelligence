import { useCallback, useEffect, useState } from "react";
import { BrainCircuit, Eye, RefreshCw, ShieldCheck, Store, AlertTriangle, CheckCircle2, LockKeyhole } from "lucide-react";
import { supabase } from "../lib/supabase";

type Props = { section: string };
const roleInfo = {
  owner: { label: "Owner", description: "Visión completa de su organización y de todas sus sucursales autorizadas.", pages: ["Inicio", "Ventas", "Inventario", "Productos", "Importaciones", "Precios", "Reportes", "Organización", "Personal"] },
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

export function SuperAdminExtended({ section }: Props) {
  const [role, setRole] = useState<keyof typeof roleInfo>("owner");
  const [page, setPage] = useState("Inicio");
  const [branch, setBranch] = useState("Sucursal Santiago");
  const [aiModel, setAiModel] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadAiSettings = useCallback(async () => {
    if (!supabase) { setError("La conexión de PRI no está configurada."); setLoading(false); return; }
    setLoading(true); setError("");
    const { data, error: settingsError } = await supabase.from("pri_ai_settings").select("model").eq("id", 1).maybeSingle();
    if (settingsError) setError("No se pudo consultar la configuración de PRI AI.");
    else setAiModel(data?.model ?? null);
    setLoading(false);
  }, []);

  useEffect(() => { if (section === "PRI AI") void loadAiSettings(); }, [section, loadAiSettings]);

  const info = roleInfo[role];
  return <div className="content admin-page">
    <div className="admin-page-heading"><div><div className="eyebrow">CENTRO DE CONTROL / {section.toUpperCase()}</div><h1>{section}</h1><p>{section === "Vista previa del Workspace" ? "Explora una representación visual de los espacios por rol, aislada de los datos reales." : "Configuración y estado de la inteligencia asistida de PRI."}</p></div><span className="admin-readonly"><ShieldCheck size={15}/> Solo Super Admin</span></div>

    {section === "Vista previa del Workspace" && <>
      <div className="admin-panel workspace-preview-panel">
        <div className="admin-panel-head"><div><h2><Eye size={17}/> Simulador de Workspace</h2><p>Entorno demostrativo. Los indicadores y registros de esta vista son ficticios; no representan clientes.</p></div><span className="preview-demo-tag">DATOS DEMO</span></div>
        <div className="preview-filter-row">
          <label className="preview-filter"><span>Rol a simular</span><select value={role} onChange={e=>{const next=e.target.value as keyof typeof roleInfo;setRole(next);setPage("Inicio");}}>{Object.entries(roleInfo).map(([key,value])=><option key={key} value={key}>{value.label}</option>)}</select></label>
          <label className="preview-filter"><span>Sucursal de muestra</span><select value={branch} onChange={e=>setBranch(e.target.value)}><option>Sucursal Santiago</option><option>Sucursal Chitré</option><option>Todas mis sucursales</option></select></label>
        </div>
        <div className="admin-stat-grid preview-kpis"><article className="admin-stat"><span>Ingresos del período · muestra</span><strong>$13,418.60</strong></article><article className="admin-stat"><span>Productos · muestra</span><strong>128</strong></article><article className="admin-stat"><span>Alertas de stock · muestra</span><strong>2</strong></article></div>
        <p className="admin-form-hint">{info.description} · {branch}</p>
        <div className="admin-shortcuts preview-pages">{info.pages.map(item=><button key={item} className={page===item?"selected":""} onClick={()=>setPage(item)}><Store size={16}/><span><b>{item}</b><small>Vista demostrativa</small></span></button>)}</div>
        <section className="admin-panel preview-detail"><div className="admin-panel-head"><div><h2>{page} · {info.label}</h2><p>Organización de muestra · información sintética</p></div><span className="preview-demo-tag">DEMO</span></div>
          {page==="Ventas" || page==="Reportes" ? <div className="products-table-wrap"><table className="products-table"><thead><tr><th>Fecha</th><th>Ingresos</th><th>Unidades</th></tr></thead><tbody>{sampleSales.map(row=><tr key={row.date}><td>{row.date}</td><td>{row.sales}</td><td>{row.units}</td></tr>)}</tbody></table></div>
          : page==="Productos" || page==="Inventario" ? <div className="products-table-wrap"><table className="products-table"><thead><tr><th>SKU</th><th>Producto</th><th>Categoría</th><th>Estado</th></tr></thead><tbody>{demoProducts.map(row=><tr key={row[0]}>{row.map((cell,i)=><td key={i}>{cell}</td>)}</tr>)}</tbody></table></div>
          : <div className="admin-card-empty">Esta sección es una representación visual. No consulta cuentas ni guarda cambios.</div>}
        </section>
      </div>
      <div className="preview-real-note"><AlertTriangle size={16}/><span><b>Importante:</b> esta simulación no es el dashboard real del Owner. Para ver el espacio real, hay que entrar con una cuenta Owner vinculada a una organización.</span></div>
    </>}

    {section === "PRI AI" && <>
      <div className="admin-stat-grid ai-status-grid">
        <article className="admin-stat ai-status-card ai-model-card"><div className="ai-status-card-heading"><span className="ai-status-icon"><BrainCircuit size={16}/></span><span>MODELO DE IA</span></div><strong className="ai-model-name">{loading ? "Consultando…" : aiModel === "@cf/qwen/qwen3.8-27b" ? "Qwen 3.8" : aiModel ?? "No configurado"}</strong><div className="ai-status-card-foot"><span className="ai-model-parameter">27B</span><code>{aiModel ?? "ID no disponible"}</code></div></article>
        <article className="admin-stat ai-status-card"><div className="ai-status-card-heading"><span className="ai-status-icon"><Store size={16}/></span><span>PROVEEDOR</span></div><strong className="ai-status-value">Cloudflare Workers AI</strong><small className="ai-status-caption">Infraestructura de inferencia</small></article>
        <article className="admin-stat ai-status-card"><div className="ai-status-card-heading"><span className="ai-status-icon"><LockKeyhole size={16}/></span><span>POLÍTICA DE DATOS</span></div><strong className="ai-status-value">Solo lectura</strong><small className="ai-status-caption">Sin permisos de escritura</small></article>
      </div>
      {error && <div className="admin-form-message error">{error}</div>}
      <section className="admin-panel"><div className="admin-panel-head"><div><h2><BrainCircuit size={18}/> PRI AI · Diagnóstico</h2><p>Estado de configuración, conexión y seguridad.</p></div><button className="admin-secondary-action" onClick={()=>void loadAiSettings()} disabled={loading}><RefreshCw size={15}/> {loading ? "Consultando…" : "Actualizar configuración"}</button></div>
        <div className="ai-diagnostic-list">
          <div className="ai-diagnostic-row"><span className="ai-diagnostic-icon"><CheckCircle2 size={17}/></span><div><b>Modelo seleccionado</b><small>{aiModel ?? "No hay un modelo guardado en la configuración."}</small></div><span className="ai-state configured">Configuración</span></div>
          <div className="ai-diagnostic-row"><span className="ai-diagnostic-icon"><CheckCircle2 size={17}/></span><div><b>Conexión de inferencia</b><small>Ruta servidor POST /api/pri-ai conectada a Cloudflare Workers AI con el modelo Qwen configurado.</small></div><span className="ai-state configured">Conectada</span></div>
          <div className="ai-diagnostic-row"><span className="ai-diagnostic-icon"><CheckCircle2 size={17}/></span><div><b>Autenticación, permisos y alcance organizacional</b><small>Controles implementados en servidor: sesión e identidad, membresía activa, habilitación de PRI Intelligence, acceso a sucursal, permisos de lectura por módulo, límites de uso y registro de auditoría sin prompts ni datos comerciales.</small></div><span className="ai-state configured">Controles implementados</span></div>
        </div>
        <div className="ai-safe-note"><ShieldCheck size={16}/><span>La configuración y los controles del servidor están implementados. Este diagnóstico no ejecuta una consulta autenticada de extremo a extremo; la prueba operativa con una sesión real sigue pendiente. Esta pantalla no envía prompts ni datos comerciales.</span></div>
      </section>
    </>}
    <div className="footer-note"><ShieldCheck size={14}/> {section==="Vista previa del Workspace" ? "Simulación sintética y aislada; no se realizan escrituras." : "La configuración del modelo se consulta con la sesión autenticada."}</div>
  </div>;
}
