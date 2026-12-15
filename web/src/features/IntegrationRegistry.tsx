import { useEffect, useState } from "react";
import { PlugZap, RefreshCw } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type Family = "pos_erp" | "database" | "api_webhook";
type Method = "file_export" | "api_rest" | "webhook_http" | "database_readonly" | "sftp" | "local_agent";
type Row = { id:number; provider_name:string; connection_method:string; data_scopes:string[]; sync_mode:string; status:string; created_at:string };
const scopes = [["products","Productos"],["inventory","Inventario"],["sales","Ventas"],["returns","Devoluciones y anulaciones"],["purchases","Compras"],["suppliers","Proveedores"],["customers","Clientes / puntos de venta"],["prices","Precios"],["lots","Lotes"],["expiry_dates","Vencimientos"]];
export function IntegrationRegistry({principal,branch,family}:{principal:Principal;branch:Branch|undefined;family:Family}) {
 const [provider,setProvider]=useState("");
 const [method,setMethod]=useState<Method>("api_rest");
 const [syncMode,setSyncMode]=useState("manual");
 const [selectedScopes,setSelectedScopes]=useState<string[]>(["products","inventory","sales"]);
 const [notes,setNotes]=useState("");
 const [rows,setRows]=useState<Row[]>([]);
 const [loading,setLoading]=useState(false);
 const [saving,setSaving]=useState(false);
 const [error,setError]=useState("");
 const [notice,setNotice]=useState("");
 const canRead=!!branch&&can(principal,"integrations.read",{branchId:branch.id});
 const canManage=!!branch&&can(principal,"integrations.manage",{branchId:branch.id});
 const providers=family==="pos_erp"?["POS propio / exportación","Alegra POS","Odoo","SAP Business One","Microsoft Dynamics 365","Softland","Shopify POS","Otro POS / ERP"]:family==="database"?["PostgreSQL","MySQL / MariaDB","Microsoft SQL Server","Oracle Database","Otra base de datos"]:["API REST","Webhooks HTTP","GraphQL","SFTP / FTPS","Agente local autorizado"];
 const methods: {value:Method;label:string}[]=family==="pos_erp"?[{value:"file_export",label:"Exportación de archivos"},{value:"api_rest",label:"API REST"},{value:"webhook_http",label:"Webhooks HTTP"},{value:"local_agent",label:"Agente local autorizado"}]:family==="database"?[{value:"database_readonly",label:"Conexión de solo lectura"},{value:"sftp",label:"SFTP / FTPS"}]:[{value:"api_rest",label:"API REST"},{value:"webhook_http",label:"Webhook HTTP"},{value:"sftp",label:"SFTP / FTPS"},{value:"local_agent",label:"Agente local autorizado"}];
 useEffect(()=>{setProvider(providers[0]);setMethod(methods[0].value);setNotes("");setNotice("");setError("");},[family]);
 async function load(){
  if(!supabase||!branch||!canRead){setRows([]);return;}
  setLoading(true);setError("");
  try{const {data,error}=await supabase.from("integration_connections").select("id,provider_name,connection_method,data_scopes,sync_mode,status,created_at").eq("branch_id",branch.id).order("created_at",{ascending:false}).limit(50);if(error)throw error;setRows((data??[]) as Row[]);}
  catch{setRows([]);setError("No se pudo consultar el registro. Verifica la migración y integrations.read.");}
  finally{setLoading(false);}
 }
 useEffect(()=>{void load();},[branch?.id,canRead]);
 function toggle(value:string){setSelectedScopes(current=>current.includes(value)?current.filter(x=>x!==value):[...current,value]);}
 async function submit(){
  if(!supabase||!branch||!canManage||!provider||!selectedScopes.length||saving)return;
  setSaving(true);setError("");setNotice("");
  try{
   const {error}=await supabase.from("integration_connections").insert({organization_id:branch.organization_id,branch_id:branch.id,provider_family:family,provider_name:provider,connection_method:method,data_scopes:selectedScopes,sync_mode:syncMode,notes:notes.trim()||null,created_by:principal.user_id});
   if(error)throw error;
   setNotice("Solicitud registrada. La conexión sigue pendiente hasta configurar credenciales en servidor y aprobar las pruebas de sincronización y conciliación.");
   setNotes("");await load();
  }catch{setError("No se pudo registrar la solicitud. Verifica la migración integration_connections y integrations.manage.");}
  finally{setSaving(false);}
 }
 const title=family==="pos_erp"?"POS y ERP":family==="database"?"Bases de datos":"API y webhooks";
 return <div className="pri-integration-layout">
  <section className="panel">
   <div className="panel-head"><div><h3>Registrar integración: {title}</h3><p>Registra el alcance técnico. Nunca introduzcas contraseñas, tokens ni claves secretas aquí.</p></div><PlugZap size={20}/></div>
   {!branch?<p className="muted">Selecciona una sucursal para configurar una solicitud.</p>:!canManage?<p className="muted">Tu rol puede consultar el registro, pero no crear solicitudes de integración en esta sucursal.</p>:<>
    <div className="pri-import-grid">
     <label>Proveedor o tecnología<select value={provider} onChange={e=>setProvider(e.target.value)}>{providers.map(v=><option key={v}>{v}</option>)}</select></label>
     <label>Método de conexión<select value={method} onChange={e=>setMethod(e.target.value as Method)}>{methods.map(v=><option key={v.value} value={v.value}>{v.label}</option>)}</select></label>
     <label>Frecuencia<select value={syncMode} onChange={e=>setSyncMode(e.target.value)}><option value="manual">Manual</option><option value="hourly">Cada hora</option><option value="daily">Diaria</option><option value="near_real_time">Casi en tiempo real (si el origen lo permite)</option></select></label>
    </div>
    <div className="pri-scope-checks"><b>Datos que se desean sincronizar</b>{scopes.map(([key,label])=><label key={key}><input type="checkbox" checked={selectedScopes.includes(key)} onChange={()=>toggle(key)}/>{label}</label>)}</div>
    <label className="pri-notes-label">Notas técnicas (sin credenciales)<textarea rows={3} maxLength={2000} value={notes} onChange={e=>setNotes(e.target.value)} placeholder="Versión del sistema, módulos disponibles, documentación API o restricciones de exportación…"/></label>
    <button className="primary-btn" disabled={saving||!provider||!selectedScopes.length} onClick={()=>void submit()}>{saving?"Registrando…":"Registrar solicitud de integración"}</button>
   </>}
   {error&&<p className="pri-import-error" role="alert">{error}</p>}{notice&&<p className="pri-import-ok" role="status">{notice}</p>}
   <p className="muted">Una solicitud no significa que el sistema esté conectado. PRI solo marcará una integración como activa después de autenticarla en servidor, validar el mapeo, sincronizar sin duplicados y conciliar saldos.</p>
  </section>
  <section className="panel">
   <div className="panel-head"><div><h3>Registro de conexiones</h3><p>Solicitudes y estado de esta sucursal.</p></div><button className="outline-btn" disabled={loading||!branch||!canRead} onClick={()=>void load()}><RefreshCw size={15}/> Actualizar</button></div>
   {!canRead?<p className="muted">Tu rol no tiene integrations.read o no hay una sucursal seleccionada.</p>:loading?<p className="muted">Consultando solicitudes…</p>:<div className="pri-import-table"><table><thead><tr><th>Sistema</th><th>Método</th><th>Datos</th><th>Frecuencia</th><th>Estado</th><th>Fecha</th></tr></thead><tbody>{rows.map(row=><tr key={row.id}><td>{row.provider_name}</td><td>{row.connection_method}</td><td>{row.data_scopes.join(", ")}</td><td>{row.sync_mode}</td><td>{row.status}</td><td>{new Date(row.created_at).toLocaleString("es-PA")}</td></tr>)}{!rows.length&&<tr><td colSpan={6}>No hay solicitudes registradas.</td></tr>}</tbody></table></div>}
  </section>
 </div>;
}
