import { useEffect, useMemo, useState } from "react";
import { FileSpreadsheet, RefreshCw, ShieldCheck, UploadCloud } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type ImportKind = "products" | "inventory" | "prices" | "daily_sales" | "individual_sales";
type HistoryRow = { id:number; file_name:string; import_type:string; status:string; rows_processed:number; rows_failed:number; created_at:string };
type Parsed = { headers:string[]; rows:string[][] };
const specs: Record<ImportKind,{label:string;required:string[];permission:string;description:string}> = {
 products:{label:"Catálogo de productos",required:["name"],permission:"products.create",description:"Una fila por producto. Precio y existencias son opcionales."},
 inventory:{label:"Existencias",required:["sku","stock_quantity"],permission:"inventory.update",description:"Actualiza saldos de inventario por SKU."},
 prices:{label:"Historial de precios",required:["sku","price"],permission:"prices.create",description:"Agrega precios al historial sin borrar precios anteriores."},
 daily_sales:{label:"Ventas diarias",required:["sku","sale_date","quantity_sold","total_amount"],permission:"sales.create",description:"Observaciones diarias agregadas por producto."},
 individual_sales:{label:"Tickets individuales",required:["external_id","sold_at","sku","quantity","unit_price"],permission:"sales.create",description:"Una fila por producto vendido; las líneas del mismo ticket deben compartir fecha y ticket."},
};
const aliases:Record<string,string> = {producto:"name",nombre:"name",nombre_del_producto:"name",codigo:"sku",codigo_producto:"sku",codigo_de_barras:"barcode",codigo_barras:"barcode",marca:"brand",categoria:"category",unidad:"unit",precio:"price",precio_venta:"price",pvp:"price",existencia:"stock_quantity",existencias:"stock_quantity",stock:"stock_quantity",stock_actual:"stock_quantity",stock_minimo:"minimum_stock",cantidad:"quantity_sold",unidades_vendidas:"quantity_sold",fecha:"sale_date",fecha_venta:"sale_date",ventas:"total_amount",monto:"total_amount",total:"total_amount",ticket:"external_id",factura:"external_id",numero_ticket:"external_id",fecha_hora:"sold_at",precio_unitario:"unit_price",cantidad_vendida:"quantity",descuento:"discount"};
function parseCsv(text:string):Parsed {
 const rows:string[][]=[]; let row:string[]=[], cell="", quoted=false;
 for(let i=0;i<text.length;i++){const c=text[i]; if(quoted){if(c==='"'&&text[i+1]==='"'){cell+='"';i++;}else if(c==='"')quoted=false;else cell+=c;}else if(c==='"'){quoted=true;}else if(c===","){row.push(cell);cell="";}else if(c==="\n"){row.push(cell.replace(/\r$/,""));if(row.some(v=>v.trim()))rows.push(row);row=[];cell="";}else cell+=c;}
 if(quoted)throw new Error("El archivo contiene una comilla sin cerrar.");
 row.push(cell.replace(/\r$/,""));if(row.some(v=>v.trim()))rows.push(row);
 if(rows.length<2)throw new Error("El CSV debe incluir encabezados y al menos una fila.");
 const raw=rows.shift()!.map(v=>v.replace(/^\uFEFF/,"").trim());
 const headers=raw.map(v=>{const key=v.normalize("NFKD").toLocaleLowerCase().replace(/[\u0300-\u036f]/g,"").replace(/[\s-]+/g,"_").replace(/_+/g,"_").replace(/^_|_$/g,"");return aliases[key]??key;});
 if(new Set(headers).size!==headers.length)throw new Error("Hay columnas duplicadas después de normalizar los encabezados.");
 if(rows.length>10000)throw new Error("El archivo supera el límite de 10,000 filas.");
 if(rows.some(r=>r.length!==headers.length))throw new Error("Hay filas con una cantidad de columnas distinta a los encabezados.");
 return {headers,rows};
}
export function ImportsPage({principal,branches,selectedBranchId}:{principal:Principal;branches:Branch[];selectedBranchId:number|"all"}) {
 const [branchId,setBranchId]=useState<number|"">(selectedBranchId==="all"?"":selectedBranchId);
 const [kind,setKind]=useState<ImportKind>("products");
 const [parsed,setParsed]=useState<Parsed|null>(null);
 const [fileName,setFileName]=useState("");
 const [error,setError]=useState("");
 const [history,setHistory]=useState<HistoryRow[]>([]);
 const [loading,setLoading]=useState(false);
 const [historyError,setHistoryError]=useState("");
 useEffect(()=>{if(selectedBranchId!=="all")setBranchId(selectedBranchId);},[selectedBranchId]);
 const branch=branches.find(b=>b.id===branchId);
 const permissions = branch ? (["imports.create",specs[kind].permission] as string[]).every(p=>can(principal,p,{branchId:branch.id})) : false;
 const missing=useMemo(()=>specs[kind].required.filter(h=>!parsed?.headers.includes(h)),[kind,parsed]);
 const preview=useMemo(()=>parsed?.rows.slice(0,8)??[],[parsed]);
 async function loadHistory(id:number){
  if(!supabase)return;setLoading(true);setHistoryError("");
  try{const {data,error}=await supabase.from("csv_imports").select("id,file_name,import_type,status,rows_processed,rows_failed,created_at").eq("supermarket_id",id).order("created_at",{ascending:false}).limit(20);if(error)throw error;setHistory((data??[]) as HistoryRow[]);}
  catch{setHistory([]);setHistoryError("No se pudo consultar el historial. Verifica el permiso imports.read y las políticas RLS.");}
  finally{setLoading(false);}
 }
 useEffect(()=>{if(branchId)void loadHistory(branchId);else setHistory([]);},[branchId]);
 async function chooseFile(file?:File){
  setError("");setParsed(null);setFileName("");
  if(!file)return;
  if(!file.name.toLowerCase().endsWith(".csv")){setError("Por ahora el validador web acepta CSV UTF-8. XLSX se habilitará en la siguiente integración.");return;}
  if(file.size===0||file.size>10*1024*1024){setError("El archivo debe tener contenido y no superar 10 MB.");return;}
  try{const text=await file.text();const result=parseCsv(text);setParsed(result);setFileName(file.name);}
  catch(e){setError(e instanceof Error?e.message:"No se pudo leer el archivo.");}
 }
 return <div className="content import-page">
  <div className="welcome-row"><div><div className="eyebrow">CENTRO DE DATOS</div><h1>Importar datos</h1><p>Prepara y valida archivos antes de incorporarlos al catálogo y a la operación de PRI.</p></div></div>
  <section className="panel">
   <div className="panel-head"><div><h3>1. Alcance y tipo de importación</h3><p>Los archivos siempre se procesan dentro de una sucursal autorizada.</p></div><ShieldCheck size={20}/></div>
   <div className="pri-import-grid">
    <label>Sucursal<select value={branchId} onChange={e=>{setBranchId(e.target.value?Number(e.target.value):"");setParsed(null);setFileName("");}}><option value="">Selecciona una sucursal</option>{branches.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
    <label>Tipo de datos<select value={kind} onChange={e=>setKind(e.target.value as ImportKind)}>{Object.entries(specs).map(([key,value])=><option key={key} value={key}>{value.label}</option>)}</select></label>
   </div>
   <p className="muted">{specs[kind].description}</p>
   {branch&&!permissions&&<div className="notice">Tu rol no tiene los permisos necesarios para importar este tipo de datos en esta sucursal.</div>}
  </section>
  <section className="panel">
   <div className="panel-head"><div><h3>2. Archivo CSV</h3><p>Máximo 10 MB y 10,000 filas. No se envía el archivo a almacenamiento.</p></div><FileSpreadsheet size={20}/></div>
   <label className="pri-import-drop"><UploadCloud size={26}/><b>Selecciona o arrastra un archivo CSV</b><span>{fileName||"CSV UTF-8 · Separador coma · Encabezados en español o inglés"}</span><input type="file" accept=".csv,text/csv" onChange={e=>void chooseFile(e.target.files?.[0])}/></label>
   {error&&<div className="notice pri-import-error" role="alert">{error}</div>}
   {parsed&&<div className="pri-import-validation"><div className="panel-head"><div><h3>3. Resultado de validación</h3><p>{parsed.rows.length.toLocaleString("es-PA")} filas detectadas · mostrando las primeras {preview.length}</p></div><span className={missing.length?"pri-status-warn":"pri-status-ok"}>{missing.length? "Faltan columnas":"Encabezados correctos"}</span></div>
    {missing.length>0?<p className="pri-import-error">Columnas obligatorias faltantes: {missing.join(", ")}</p>:<p className="pri-import-ok">La estructura contiene las columnas obligatorias. Aún falta validar cada valor y ejecutar las reglas transaccionales de la base de datos.</p>}
    <div className="pri-import-table"><table><thead><tr>{parsed.headers.map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{preview.map((r,i)=><tr key={i}>{r.map((v,j)=><td key={j}>{v||"—"}</td>)}</tr>)}</tbody></table></div>
    <p className="muted">Esta etapa solo analiza el archivo en el navegador. No crea productos, no modifica inventario y no registra ventas.</p>
   </div>}
  </section>
  <section className="panel">
   <div className="panel-head"><div><h3>Historial de importaciones</h3><p>Últimos 20 registros de la sucursal seleccionada.</p></div><button className="outline-btn" disabled={!branchId||loading} onClick={()=>branchId&&void loadHistory(branchId)}><RefreshCw size={15}/> Actualizar</button></div>
   {historyError&&<p className="pri-import-error">{historyError}</p>}
   {!branchId?<p className="muted">Selecciona una sucursal para consultar su historial.</p>:loading?<p className="muted">Consultando historial…</p>:<div className="pri-import-table"><table><thead><tr><th>Archivo</th><th>Tipo</th><th>Estado</th><th>Procesadas</th><th>Con error</th><th>Fecha</th></tr></thead><tbody>{history.map(row=><tr key={row.id}><td>{row.file_name}</td><td>{specs[row.import_type as ImportKind]?.label??row.import_type}</td><td>{row.status}</td><td>{row.rows_processed??0}</td><td>{row.rows_failed??0}</td><td>{new Date(row.created_at).toLocaleString("es-PA")}</td></tr>)}{!history.length&&<tr><td colSpan={6}>No hay importaciones registradas en esta sucursal.</td></tr>}</tbody></table></div>}
  </section>
 </div>;
}
