import { useEffect, useMemo, useState } from "react";
import { Database, FileSpreadsheet, RefreshCw, ShieldCheck, Store, UploadCloud, Webhook } from "lucide-react";
import { IntegrationRegistry } from "./IntegrationRegistry";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type ImportKind = "products" | "inventory" | "prices" | "daily_sales" | "individual_sales";
type HistoryRow = { id:number; file_name:string; import_type:string; status:string; rows_processed:number; rows_failed:number; created_at:string };
type Parsed = { headers:string[]; rows:string[][] };
const specs: Record<ImportKind,{label:string;required:string[];permission:string;description:string}> = {
 products:{label:"Catálogo de productos",required:["name"],permission:"products.create",description:"Una fila por producto. Precio y existencias iniciales son opcionales."},
 inventory:{label:"Existencias de inventario",required:["sku","stock_quantity"],permission:"inventory.update",description:"Actualiza el saldo por SKU mediante un movimiento de ajuste trazable."},
 prices:{label:"Historial de precios",required:["sku","price"],permission:"prices.create",description:"Agrega observaciones de precio sin borrar el historial anterior."},
 daily_sales:{label:"Ventas diarias por producto",required:["sku","sale_date","quantity_sold","total_amount"],permission:"sales.create",description:"Una fila por SKU y día. Declara el período completo cubierto por el archivo."},
 individual_sales:{label:"Tickets individuales",required:["external_id","sold_at","sku","quantity","unit_price"],permission:"sales.create",description:"Una fila por línea de ticket. Las líneas del mismo ticket se registran en una sola transacción."},
};
const aliases:Record<string,string> = {producto:"name",nombre:"name",nombre_del_producto:"name",nombre_producto:"name",codigo:"sku",codigo_producto:"sku",codigo_de_producto:"sku",codigo_barras:"barcode",codigo_de_barras:"barcode",marca:"brand",categoria:"category",unidad:"unit",precio:"price",precio_venta:"price",precio_de_venta:"price",pvp:"price",existencia:"stock_quantity",existencias:"stock_quantity",existencia_actual:"stock_quantity",stock:"stock_quantity",stock_actual:"stock_quantity",stock_minimo:"minimum_stock",cantidad:"quantity_sold",unidades_vendidas:"quantity_sold",fecha:"sale_date",fecha_venta:"sale_date",fecha_de_venta:"sale_date",ventas:"total_amount",monto:"total_amount",monto_total:"total_amount",importe_total:"total_amount",total:"total_amount",ticket:"external_id",factura:"external_id",numero_ticket:"external_id",numero_de_ticket:"external_id",id_ticket:"external_id",fecha_hora:"sold_at",fecha_y_hora:"sold_at",fecha_hora_venta:"sold_at",precio_unitario:"unit_price",cantidad_vendida:"quantity",descuento:"discount",origen:"source"};
function parseCsv(text:string):Parsed {
 const firstLine=text.split(/\r?\n/,1)[0]??"";
 const counts={",":0,";":0,"\t":0};let headerQuoted=false;
 for(let i=0;i<firstLine.length;i++){const c=firstLine[i];if(c==='"'&&firstLine[i+1]==='"'){i++;continue;}if(c==='"'){headerQuoted=!headerQuoted;continue;}if(!headerQuoted&&Object.prototype.hasOwnProperty.call(counts,c))counts[c as keyof typeof counts]++;}
 const delimiter=Object.entries(counts).sort((a,b)=>b[1]-a[1])[0]?.[0]??",";
 const rows:string[][]=[]; let row:string[]=[], cell="", quoted=false;
 for(let i=0;i<text.length;i++){const c=text[i]; if(quoted){if(c==='"'&&text[i+1]==='"'){cell+='"';i++;}else if(c==='"')quoted=false;else cell+=c;}else if(c==='"'){quoted=true;}else if(c===delimiter){row.push(cell);cell="";}else if(c==="\n"){row.push(cell.replace(/\r$/,""));if(row.some(v=>v.trim()))rows.push(row);row=[];cell="";}else cell+=c;}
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
 const [tab,setTab]=useState<"files"|"pos_erp"|"database"|"api_webhook">("files");
 const [parsed,setParsed]=useState<Parsed|null>(null);
 const [fileName,setFileName]=useState("");
 const [fileHash,setFileHash]=useState("");
 const [error,setError]=useState("");
 const [history,setHistory]=useState<HistoryRow[]>([]);
 const [loading,setLoading]=useState(false);
 const [historyError,setHistoryError]=useState("");
 const [saving,setSaving]=useState(false);
 const [result,setResult]=useState<{importId:number;processed:number;failed:number;status:string}|null>(null);
 const [coverageStart,setCoverageStart]=useState("");
 const [coverageEnd,setCoverageEnd]=useState("");
 useEffect(()=>{if(selectedBranchId!=="all")setBranchId(selectedBranchId);},[selectedBranchId]);
 const branch=branches.find(b=>b.id===branchId);
 const requiredPermissions = ["imports.create",specs[kind].permission,...(kind==="individual_sales"?["inventory.sale_post"]:[])];
 const permissions = branch ? requiredPermissions.every(p=>can(principal,p,{branchId:branch.id})) : false;
 const missing=useMemo(()=>specs[kind].required.filter(h=>!parsed?.headers.includes(h)),[kind,parsed]);
 const preview=useMemo(()=>parsed?.rows.slice(0,8)??[],[parsed]);
 async function loadHistory(id:number){
  if(!supabase)return;setLoading(true);setHistoryError("");
  try{const {data,error}=await supabase.from("csv_imports").select("id,file_name,import_type,status,rows_processed,rows_failed,created_at").eq("supermarket_id",id).order("created_at",{ascending:false}).limit(20);if(error)throw error;setHistory((data??[]) as HistoryRow[]);}
  catch{setHistory([]);setHistoryError("No se pudo consultar el historial. Verifica el permiso imports.read y las políticas RLS.");}
  finally{setLoading(false);}
 }
 useEffect(()=>{if(branchId)void loadHistory(branchId);else setHistory([]);},[branchId]);
 async function commitImport(){
  if(!supabase||!branch||!parsed||saving||missing.length||!permissions||!fileHash)return;
  setSaving(true);setError("");setResult(null);
  const validation:{source_row_number:number;status:"rejected"|"unknown";error_code:string}[]=[];
  const details:{row:number;error:string}[]=[];
  const prepared:{row:number;values:{name:string;sku:string|null;barcode:string|null;brand:string|null;category:string|null;unit:string|null;price:number|null;stock_quantity:number|null;minimum_stock:number|null}}[]=[];
  const parseNumber=(raw:string,label:string,allowZero:boolean,decimals:number):number|null=>{
   const value=raw.trim();if(!value)return null;
   const normalized=value.replace(/\s/g,"").replace(",",".");
   if(!/^-?\d+(\.\d+)?$/.test(normalized))throw new Error(label+" no es numérico.");
   const n=Number(normalized);if(!Number.isFinite(n)||n<(allowZero?0:Number.EPSILON)||n>999999999999.99||Number(normalized.split(".")[1]?.length??0)>decimals)throw new Error(label+" está fuera del rango permitido.");
   return n;
  };
  parsed.rows.forEach((cells,index)=>{
   const rowNumber=index+2;const raw=Object.fromEntries(parsed.headers.map((h,j)=>[h,(cells[j]??"").trim()]));
   try{
    const name=raw.name??"";if(!name||name.length>240)throw new Error("El nombre es obligatorio y debe tener máximo 240 caracteres.");
    const price=parseNumber(raw.price??"","Precio",false,2);
    const stock=parseNumber(raw.stock_quantity??"","Existencias",true,3);
    const minimum=parseNumber(raw.minimum_stock??"","Stock mínimo",true,3);
    if(minimum!==null&&stock===null)throw new Error("El stock mínimo requiere una columna de existencias.");
    if(price!==null&&!can(principal,"prices.create",{branchId:branch.id}))throw new Error("No tienes permiso prices.create para importar precios.");
    if(stock!==null&&!can(principal,"inventory.update",{branchId:branch.id}))throw new Error("No tienes permiso inventory.update para importar existencias.");
    prepared.push({row:rowNumber,values:{name,sku:raw.sku||null,barcode:raw.barcode||null,brand:raw.brand||null,category:raw.category||null,unit:raw.unit||null,price,stock_quantity:stock,minimum_stock:minimum}});
   }catch(e){validation.push({source_row_number:rowNumber,status:"rejected",error_code:"VALIDATION_ERROR"});details.push({row:rowNumber,error:e instanceof Error?e.message:"Fila no válida."});}
  });
  let importId:number|undefined;
  try{
   const {data:existing,error:existingError}=await supabase.from("csv_imports").select("id,status,rows_processed,rows_failed").eq("supermarket_id",branch.id).eq("import_type","products").eq("file_hash",fileHash).limit(1).maybeSingle();
   if(existingError)throw existingError;
   if(existing){
    if(existing.status==="completed"){setResult({importId:Number(existing.id),processed:Number(existing.rows_processed??0),failed:Number(existing.rows_failed??0),status:"duplicate"});return;}
    throw new Error("Este archivo ya tiene una importación "+existing.status+". No se repetirá para evitar duplicar movimientos. Requiere conciliación/recuperación de esa importación.");
   }
   const {data:log,error:logError}=await supabase.from("csv_imports").insert({supermarket_id:branch.id,uploaded_by:principal.user_id,file_name:fileName.slice(0,255),import_type:"products",status:"processing",rows_processed:0,rows_failed:validation.length,error_details:details.slice(0,100),file_hash:fileHash}).select("id").single();
   if(logError){
    const {data:race}=await supabase.from("csv_imports").select("id,status,rows_processed,rows_failed").eq("supermarket_id",branch.id).eq("import_type","products").eq("file_hash",fileHash).limit(1).maybeSingle();
    if(race?.status==="completed"){setResult({importId:Number(race.id),processed:Number(race.rows_processed??0),failed:Number(race.rows_failed??0),status:"duplicate"});return;}
    throw logError;
   }
   importId=Number(log.id);if(!Number.isSafeInteger(importId)||importId<=0)throw new Error("No se recibió un identificador válido para la importación.");
   let processed=0;
   for(const record of prepared){
    const v=record.values;
    const {data,error:rpcError}=await supabase.rpc("pri_import_product_catalog_row",{p_import_id:importId,p_supermarket_id:branch.id,p_source_row_number:record.row,p_name:v.name,p_sku:v.sku,p_barcode:v.barcode,p_brand:v.brand,p_category:v.category,p_unit:v.unit,p_price:v.price,p_stock_quantity:v.stock_quantity,p_minimum_stock:v.minimum_stock});
    if(!rpcError){
     const payload=(Array.isArray(data)?data[0]:data) as {accepted?:boolean}|null;
     if(payload?.accepted===true){processed++;continue;}
    }
    // Reconcile an uncertain response against the durable row ledger before deciding the outcome.
    const {data:ledger,error:ledgerError}=await supabase.from("csv_import_rows").select("status").eq("import_id",importId).eq("supermarket_id",branch.id).eq("source_row_number",record.row).maybeSingle();
    if(!ledgerError&&ledger?.status==="committed"){processed++;continue;}
    if(!ledgerError&&(!ledger||ledger.status==="rejected")){validation.push({source_row_number:record.row,status:"rejected",error_code:"WRITE_REJECTED"});details.push({row:record.row,error:"La base de datos rechazó la fila; no se confirmó ningún cambio para esa fila."});}
    else{validation.push({source_row_number:record.row,status:"unknown",error_code:"UNKNOWN_RPC_OUTCOME"});details.push({row:record.row,error:"No se pudo verificar el resultado de la fila. Requiere conciliación antes de repetirla."});}
   }
   if(validation.length){
    const {data:outcomeData,error:outcomeError}=await supabase.rpc("pri_record_import_row_outcomes",{p_import_id:importId,p_supermarket_id:branch.id,p_outcomes:validation});
    if(outcomeError)throw new Error("No se pudieron guardar los resultados de filas rechazadas/desconocidas. El registro queda en procesamiento para conciliación.");
    const outcome=(Array.isArray(outcomeData)?outcomeData[0]:outcomeData) as {accepted?:boolean}|null;
    if(outcome?.accepted!==true)throw new Error("La base de datos no confirmó el registro de resultados.");
   }
   const {data:ledgerRows,error:readError}=await supabase.from("csv_import_rows").select("status").eq("import_id",importId).eq("supermarket_id",branch.id);
   if(readError)throw new Error("No se pudo conciliar el ledger; la importación queda en procesamiento.");
   const committed=(ledgerRows??[]).filter(r=>r.status==="committed").length;
   const rejected=(ledgerRows??[]).filter(r=>r.status==="rejected").length;
   const unknown=(ledgerRows??[]).filter(r=>r.status==="unknown"||r.status==="pending"||r.status==="processing").length;
   const status=unknown>0?"processing":rejected>0?(committed>0?"partial":"failed"):"completed";
   const {error:updateError}=await supabase.from("csv_imports").update({status,rows_processed:committed,rows_failed:rejected,error_details:details.slice(0,100)}).eq("id",importId).eq("supermarket_id",branch.id);
   if(updateError)throw new Error("Los resultados están en el ledger, pero no se pudo actualizar el resumen de la importación.");
   setResult({importId,processed:committed,failed:rejected,status});
   setParsed(null);setFileName("");setFileHash("");await loadHistory(branch.id);
  }catch(e){setError(e instanceof Error?e.message:"No se pudo completar la importación.");if(importId)await loadHistory(branch.id);}
  finally{setSaving(false);}
 }
 async function chooseFile(file?:File){
  setError("");setParsed(null);setFileName("");setFileHash("");setResult(null);
  if(!file)return;
  if(!file.name.toLowerCase().endsWith(".csv")){setError("Por ahora el validador web acepta CSV UTF-8. XLSX se habilitará en la siguiente integración.");return;}
  if(file.size===0||file.size>10*1024*1024){setError("El archivo debe tener contenido y no superar 10 MB.");return;}
  try{const [rawText,buffer]=await Promise.all([file.text(),file.arrayBuffer()]);const text=rawText.includes("\uFFFD")?new TextDecoder("windows-1252").decode(buffer):rawText;const result=parseCsv(text);const digest=await crypto.subtle.digest("SHA-256",buffer);const hash=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");setParsed(result);setFileName(file.name);setFileHash(hash);}
  catch(e){setError(e instanceof Error?e.message:"No se pudo leer el archivo.");}
 }
 return <div className="content import-page">
  <div className="welcome-row"><div><div className="eyebrow">CENTRO DE DATOS</div><h1>Importar datos</h1><p>Prepara y valida archivos antes de incorporarlos al catálogo y a la operación de PRI.</p></div></div>
<nav className="pri-data-tabs" aria-label="Centro de datos">
<button className={tab==="files"?"active":""} onClick={()=>setTab("files")}><FileSpreadsheet size={16}/> Archivos</button>
<button className={tab==="pos_erp"?"active":""} onClick={()=>setTab("pos_erp")}><Store size={16}/> POS y ERP</button>
<button className={tab==="database"?"active":""} onClick={()=>setTab("database")}><Database size={16}/> Bases de datos</button>
<button className={tab==="api_webhook"?"active":""} onClick={()=>setTab("api_webhook")}><Webhook size={16}/> API y webhooks</button>
</nav>
{tab==="files" ? <>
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
   <label className="pri-import-drop"><UploadCloud size={26}/><b>Selecciona o arrastra un archivo CSV</b><span>{fileName||"CSV UTF-8/Windows-1252 · Separador automático · Encabezados en español o inglés"}</span><input type="file" accept=".csv,text/csv" onChange={e=>void chooseFile(e.target.files?.[0])}/></label>
   {error&&<div className="notice pri-import-error" role="alert">{error}</div>}
   {result&&<div className="notice pri-import-ok" role="status">Importación #{result.importId}: {result.processed} filas confirmadas, {result.failed} rechazadas. Estado: {result.status}.</div>}
   {parsed&&<div className="pri-import-validation"><div className="panel-head"><div><h3>3. Resultado de validación</h3><p>{parsed.rows.length.toLocaleString("es-PA")} filas detectadas · mostrando las primeras {preview.length}</p></div><span className={missing.length?"pri-status-warn":"pri-status-ok"}>{missing.length? "Faltan columnas":"Encabezados correctos"}</span></div>
    {missing.length>0?<p className="pri-import-error">Columnas obligatorias faltantes: {missing.join(", ")}</p>:<p className="pri-import-ok">La estructura contiene las columnas obligatorias. Aún falta validar cada valor y ejecutar las reglas transaccionales de la base de datos.</p>}
    <div className="pri-import-table"><table><thead><tr>{parsed.headers.map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{preview.map((r,i)=><tr key={i}>{r.map((v,j)=><td key={j}>{v||"—"}</td>)}</tr>)}</tbody></table></div>
    <p className="muted">La confirmación crea cada producto y sus datos opcionales mediante una operación atómica. Las filas quedan registradas en el ledger durable de importación.</p>
    <button className="primary-btn" disabled={!branch||!permissions||missing.length>0||saving} onClick={()=>void commitImport()}>{saving?"Procesando importación…":"Importar "+parsed.rows.length+" filas"}</button>
   </div>}
  </section>
  <section className="panel">
   <div className="panel-head"><div><h3>Historial de importaciones</h3><p>Últimos 20 registros de la sucursal seleccionada.</p></div><button className="outline-btn" disabled={!branchId||loading} onClick={()=>branchId&&void loadHistory(branchId)}><RefreshCw size={15}/> Actualizar</button></div>
   {historyError&&<p className="pri-import-error">{historyError}</p>}
   {!branchId?<p className="muted">Selecciona una sucursal para consultar su historial.</p>:loading?<p className="muted">Consultando historial…</p>:<div className="pri-import-table"><table><thead><tr><th>Archivo</th><th>Tipo</th><th>Estado</th><th>Procesadas</th><th>Con error</th><th>Fecha</th></tr></thead><tbody>{history.map(row=><tr key={row.id}><td>{row.file_name}</td><td>{specs[row.import_type as ImportKind]?.label??row.import_type}</td><td>{row.status}</td><td>{row.rows_processed??0}</td><td>{row.rows_failed??0}</td><td>{new Date(row.created_at).toLocaleString("es-PA")}</td></tr>)}{!history.length&&<tr><td colSpan={6}>No hay importaciones registradas en esta sucursal.</td></tr>}</tbody></table></div>}
  </section>
  </> : <IntegrationRegistry principal={principal} branch={branch} family={tab}/>}
 </div>;
}
