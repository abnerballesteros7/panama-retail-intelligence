import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, ClipboardList, FileSpreadsheet, RefreshCw, Upload, XCircle } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type ImportKind = "products" | "inventory" | "prices" | "daily_sales" | "individual_sales";
type ImportRow = { name: string; sku: string | null; barcode: string | null; brand: string | null; category: string | null; unit: string | null; price: number | null; stockQuantity: number | null; minimumStock: number | null; saleDate: string | null; quantity: number | null; amount: number | null; externalId: string | null; soldAt: string | null; unitPrice: number | null; discount: number | null; sourceRow: number; error?: string };
type ImportRecord = { id: number; file_name: string; import_type: string; status: string; rows_processed: number; rows_failed: number; error_details: Array<{ row: number; error: string }> | null; created_at: string };
type Tab = "files" | "pos" | "databases" | "api";

const aliases: Record<string, string[]> = {
  name: ["name", "nombre", "producto", "product", "descripcion", "descripción"],
  sku: ["sku", "codigo", "código", "codigo interno", "código interno", "item"],
  barcode: ["barcode", "ean", "upc", "codigo de barras", "código de barras"],
  brand: ["brand", "marca"],
  category: ["category", "categoria", "categoría", "familia"],
  unit: ["unit", "unidad", "uom"],
  price: ["price", "precio", "precio venta", "precio de venta", "sale price"],
  stockQuantity: ["stock", "existencia", "existencias", "cantidad", "stock quantity", "inventario inicial"],
  minimumStock: ["minimum stock", "stock minimo", "stock mínimo", "minimo", "mínimo"],
  saleDate: ["sale date", "fecha", "fecha venta", "fecha de venta"],
  quantity: ["quantity", "cantidad", "unidades", "cantidad vendida"],
  amount: ["amount", "total", "monto", "importe", "venta total"],
  externalId: ["ticket", "ticket id", "external id", "id venta", "numero de ticket", "número de ticket"],
  soldAt: ["sold at", "fecha hora", "fecha y hora", "timestamp"],
  unitPrice: ["unit price", "precio unitario", "precio"],
  discount: ["discount", "descuento"],
};

function normalize(value: string) {
  return value.replace(/^\uFEFF/, "").trim().toLocaleLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}
function parseCsv(text: string): string[][] {
  const first = text.split(/\r?\n/, 1)[0] ?? "";
  const delimiter = [",", ";", "\t"].sort((a, b) => first.split(b).length - first.split(a).length)[0];
  const rows: string[][] = [];
  let row: string[] = [], cell = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (ch === '"' && quoted && text[i + 1] === '"') { cell += '"'; i++; }
    else if (ch === '"') quoted = !quoted;
    else if (ch === delimiter && !quoted) { row.push(cell.trim()); cell = ""; }
    else if ((ch === "\n" || ch === "\r") && !quoted) {
      if (ch === "\r" && text[i + 1] === "\n") i++;
      row.push(cell.trim()); cell = "";
      if (row.some(value => value !== "")) rows.push(row);
      row = [];
    } else cell += ch;
  }
  row.push(cell.trim());
  if (row.some(value => value !== "")) rows.push(row);
  if (quoted) throw new Error("El archivo contiene comillas sin cerrar.");
  return rows;
}
function parseImportRows(text: string, kind: ImportKind): ImportRow[] {
  const matrix = parseCsv(text);
  if (matrix.length < 2) throw new Error("El CSV debe incluir encabezados y al menos una fila.");
  const headers = matrix[0].map(normalize);
  if (new Set(headers).size !== headers.length) throw new Error("Hay encabezados duplicados.");
  const columns = Object.fromEntries(Object.entries(aliases).map(([key, options]) => [key, headers.findIndex(header => options.includes(header))])) as Record<string, number>;
  const required: Record<ImportKind, string[]> = {
    products: ["name"], inventory: [], prices: [], daily_sales: ["saleDate","quantity","amount"],
    individual_sales: ["externalId","soldAt","quantity","unitPrice"],
  };
  const missing = required[kind].filter(key => columns[key] < 0);
  if (kind !== "products" && columns.sku < 0 && columns.barcode < 0) missing.push("sku o barcode");
  if (missing.length) throw new Error("Faltan columnas obligatorias: " + missing.join(", ") + ". Usa SKU o código de barras para identificar productos existentes.");
  if (kind === "inventory" && columns.barcode >= 0 && columns.sku < 0) required.inventory = ["barcode"];
  if (kind === "prices" && columns.barcode >= 0 && columns.sku < 0) required.prices = ["barcode"];
  if (matrix.length > 10001) throw new Error("El límite es de 10,000 filas por archivo.");
  return matrix.slice(1).map((cells,index) => {
    const value=(key:string)=>columns[key]>=0?(cells[columns[key]]??"").trim():"";
    const num=(key:string,label:string,decimals:number,positive=false):{value:number|null;error?:string}=>{
      const raw=value(key); if(!raw)return {value:null};
      const parsed=Number(raw.replace(",","."));
      if(!Number.isFinite(parsed)||parsed<0||(positive&&parsed===0))return {value:null,error:label+" debe ser un número válido."};
      if(Number(parsed.toFixed(decimals))!==parsed)return {value:null,error:label+" admite máximo "+decimals+" decimales."};
      return {value:parsed};
    };
    const price=["products","prices"].includes(kind)?num("price","Precio",2,true):{value:null};
    const stock=["products","inventory"].includes(kind)?num("stockQuantity","Existencia",3):{value:null};
    const minimum=["products","inventory"].includes(kind)?num("minimumStock","Stock mínimo",3):{value:null};
    const quantity=["daily_sales","individual_sales"].includes(kind)?num("quantity","Cantidad",3,kind==="individual_sales"):{value:null};
    const amount=kind==="daily_sales"?num("amount","Monto",2):{value:null};
    const unitPrice=kind==="individual_sales"?num("unitPrice","Precio unitario",2):{value:null};
    const discount=kind==="individual_sales"?num("discount","Descuento",2):{value:0};
    const saleDate=value("saleDate"), soldAt=value("soldAt");
    let rowError:string|undefined;
    if(kind==="products"&&!value("name"))rowError="Falta el nombre del producto.";
    if(kind!=="products"&&!value("sku")&&!value("barcode"))rowError="Indica SKU o código de barras.";
    if(kind==="inventory"&&!value("stockQuantity"))rowError="Falta la existencia (saldo absoluto).";
    if(kind==="prices"&&!value("price"))rowError="Falta el precio de venta.";
    if(kind==="daily_sales"&&(!saleDate||!value("quantity")||!value("amount")))rowError="Faltan fecha, cantidad o monto diario.";
    if(kind==="individual_sales"&&(!value("externalId")||!soldAt||!value("quantity")||!value("unitPrice")))rowError="Faltan ticket, fecha/hora, cantidad o precio unitario.";
    rowError=rowError||price.error||stock.error||minimum.error||quantity.error||amount.error||unitPrice.error||discount.error;
    if(minimum.value!=null&&stock.value==null)rowError=rowError||"El stock mínimo requiere existencia.";
    if(kind==="daily_sales"&&saleDate&&!/^\d{4}-\d{2}-\d{2}$/.test(saleDate))rowError="La fecha debe usar YYYY-MM-DD.";
    if(kind==="individual_sales"&&soldAt&&Number.isNaN(Date.parse(soldAt)))rowError="La fecha/hora del ticket no es válida.";
    return {name:value("name"),sku:value("sku")||null,barcode:value("barcode")||null,brand:value("brand")||null,category:value("category")||null,unit:value("unit")||null,price:price.value,stockQuantity:stock.value,minimumStock:minimum.value,saleDate:saleDate||null,quantity:quantity.value,amount:amount.value,externalId:value("externalId")||null,soldAt:soldAt||null,unitPrice:unitPrice.value,discount:discount.value??0,sourceRow:index+2,...(rowError?{error:rowError}:{})};
  }).filter(row=>row.name||row.sku||row.barcode||row.error);
}
function date(value: string) { return new Intl.DateTimeFormat("es-PA", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value)); }

export function ImportPage({ principal, branches }: { principal: Principal; branches: Branch[] }) {
  const readable = useMemo(() => principal.is_super_admin ? [] : branches.filter(branch => can(principal, "imports.read", { branchId: branch.id })), [branches, principal]);
  const writable = useMemo(() => principal.is_super_admin ? [] : branches.filter(branch => can(principal, "imports.create", { branchId: branch.id })), [branches, principal]);
  const [branchId, setBranchId] = useState(String(writable[0]?.id ?? readable[0]?.id ?? ""));
  const [tab, setTab] = useState<Tab>("files");
  const [importKind, setImportKind] = useState<ImportKind>("products");
  const [file, setFile] = useState<File | null>(null);
  const [rows, setRows] = useState<ImportRow[]>([]);
  const [history, setHistory] = useState<ImportRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const branch = branches.find(item => String(item.id) === branchId);
  const canWrite = writable.some(item => String(item.id) === branchId) && (importKind !== "products" || can(principal, "products.create", { branchId: Number(branchId) })) && (!["individual_sales","daily_sales"].includes(importKind) || can(principal, "sales.create", { branchId: Number(branchId) })) && (importKind !== "inventory" || can(principal, "inventory.update", { branchId: Number(branchId) })) && (importKind !== "prices" || can(principal, "prices.create", { branchId: Number(branchId) }));
  const selectedRows = rows.filter(row => !row.error);
  const missingPricePermission = (importKind === "prices" || selectedRows.some(row => row.price != null)) && !can(principal, "prices.create", { branchId: Number(branchId) });
  const missingInventoryPermission = (importKind === "inventory" || selectedRows.some(row => row.stockQuantity != null)) && !can(principal, "inventory.update", { branchId: Number(branchId) });
  const validRows = rows.filter(row => !row.error);
  const invalidRows = rows.filter(row => row.error);

  async function loadHistory() {
    if (!supabase || !readable.length) { setHistory([]); return; }
    setLoading(true);
    const result = await supabase.from("csv_imports")
      .select("id,file_name,import_type,status,rows_processed,rows_failed,error_details,created_at")
      .in("supermarket_id", readable.map(item => item.id))
      .order("created_at", { ascending: false }).limit(100);
    if (result.error) setError("No se pudo cargar el historial de importaciones autorizado.");
    else setHistory((result.data ?? []) as ImportRecord[]);
    setLoading(false);
  }
  useEffect(() => { void loadHistory(); }, [readable.map(item => item.id).join(",")]);

  async function inspect(selected: File | null) {
    setError(""); setNotice(""); setFile(selected); setRows([]);
    if (!selected) return;
    if (!selected.name.toLocaleLowerCase().endsWith(".csv")) { setError("Por ahora la importación operativa web acepta CSV UTF-8. XLSX y PDF quedan pendientes de integración y pruebas."); return; }
    if (selected.size > 10 * 1024 * 1024) { setError("El archivo supera el límite de 10 MB."); return; }
    try {
      const parsed = parseImportRows(await selected.text(), importKind);
      if (!parsed.length) throw new Error("No se encontraron filas con datos.");
      setRows(parsed);
      setNotice("Vista previa lista. Todavía no se ha escrito ningún dato.");
    } catch (e) { setError(e instanceof Error ? e.message : "No se pudo leer el archivo."); }
  }

  async function commit() {
    if (!supabase || !file || !branch || !canWrite || !validRows.length || saving) return;
    setSaving(true); setError(""); setNotice("");
    try {
      const digest = await globalThis.crypto.subtle.digest("SHA-256", await file.arrayBuffer());
      const fileHash = Array.from(new Uint8Array(digest)).map(value => value.toString(16).padStart(2,"0")).join("");
      const {data:authData}=await supabase.auth.getUser();
      if(!authData.user)throw new Error("La sesión expiró. Inicia sesión nuevamente.");
      const existing=await supabase.from("products").select("id,sku,barcode").eq("supermarket_id",branch.id).eq("is_active",true).limit(10000);
      if(existing.error)throw existing.error;
      const bySku=new Map((existing.data??[]).filter(p=>p.sku).map(p=>[String(p.sku).trim().toLocaleLowerCase(),Number(p.id)]));
      const byBarcode=new Map((existing.data??[]).filter(p=>p.barcode).map(p=>[String(p.barcode).replace(/\\s+/g,"").toLocaleLowerCase(),Number(p.id)]));
      const resolved=(row:ImportRow)=>{const skuId=row.sku?bySku.get(row.sku.trim().toLocaleLowerCase()):undefined;return skuId??(row.barcode?byBarcode.get(row.barcode.replace(/\\s+/g,"").toLocaleLowerCase()):undefined);};
      const dates=validRows.map(r=>r.saleDate).filter(Boolean).sort() as string[];
      const created=await supabase.from("csv_imports").insert({
        supermarket_id:branch.id,uploaded_by:authData.user.id,file_name:file.name,import_type:importKind,status:"processing",
        rows_processed:0,rows_failed:0,file_hash:fileHash,
        ...(importKind==="daily_sales"&&dates.length?{coverage_start:dates[0],coverage_end:dates[dates.length-1]}:{})
      }).select("id").single();
      if(created.error||!created.data)throw created.error??new Error("No se pudo iniciar la importación.");
      const importId=Number(created.data.id);
      let processed=0,failed=invalidRows.length;
      const rowErrors=invalidRows.map(row=>({row:row.sourceRow,error:row.error??"Fila inválida"}));
      const skippedRows=new Set<number>();
      const rejectDuplicateKeys=(keyFor:(row:ImportRow)=>string|undefined,message:string)=>{
        const groups=new Map<string,ImportRow[]>();
        for(const row of validRows){const key=keyFor(row);if(key)groups.set(key,[...(groups.get(key)??[]),row]);}
        for(const group of groups.values())if(group.length>1)for(const row of group){skippedRows.add(row.sourceRow);failed++;rowErrors.push({row:row.sourceRow,error:message});}
      };
      if(importKind==="inventory")rejectDuplicateKeys(row=>{const id=resolved(row);return id?String(id):undefined;},"No repitas el mismo producto en un archivo de saldo; usa una sola fila por producto.");
      if(importKind==="daily_sales")rejectDuplicateKeys(row=>{const id=resolved(row);return id&&row.saleDate?id+":"+row.saleDate:undefined;},"No repitas producto y fecha en ventas diarias dentro del mismo archivo.");
      if(importKind==="inventory"){
        const productIds=Array.from(new Set(validRows.filter(row=>!skippedRows.has(row.sourceRow)).map(resolved).filter((id):id is number=>Boolean(id))));
        const baseline=await supabase.rpc("pri_capture_csv_inventory_baseline",{p_import_id:importId,p_supermarket_id:branch.id,p_product_ids:productIds});
        if(baseline.error){await supabase.from("csv_imports").update({status:"failed",rows_processed:0,rows_failed:validRows.length+invalidRows.length,error_details:[...rowErrors,{row:0,error:"No se pudo capturar la línea base de inventario: "+baseline.error.message.slice(0,180)}]}).eq("id",importId).eq("supermarket_id",branch.id);throw new Error("No se pudo capturar la línea base del inventario. No se modificó ningún saldo.");}
      }
      const handleError=(row:ImportRow,message:string)=>{failed++;rowErrors.push({row:row.sourceRow,error:message.slice(0,240)});};
      if(importKind==="individual_sales"){
        const groups=new Map<string,ImportRow[]>();
        for(const row of validRows){if(skippedRows.has(row.sourceRow))continue;const id=row.externalId??"";groups.set(id,[...(groups.get(id)??[]),row]);}
        for(const [externalId,items] of groups){
          const missing=items.find(row=>!resolved(row));
          if(missing){for(const row of items)handleError(row,"SKU/código de barras no existe o no es único en esta sucursal.");continue;}
          const first=items[0];
          const result=await supabase.rpc("pri_import_sale_with_provenance",{
            p_import_id:importId,p_supermarket_id:branch.id,p_external_id:externalId,p_sold_at:new Date(first.soldAt!).toISOString(),p_source:"csv",
            p_items:items.map(row=>({product_id:resolved(row),quantity:row.quantity,unit_price:row.unitPrice,discount:row.discount??0,source_row_number:row.sourceRow}))
          });
          if(result.error)for(const row of items)handleError(row,result.error.message);else processed+=items.length;
        }
      } else {
        for(const row of validRows){
          if(skippedRows.has(row.sourceRow))continue;
          let result:any;
          if(importKind==="products"){
            result=row.price!=null||row.stockQuantity!=null||row.minimumStock!=null
              ? await supabase.rpc("pri_import_product_catalog_row",{p_import_id:importId,p_supermarket_id:branch.id,p_source_row_number:row.sourceRow,p_name:row.name,p_sku:row.sku,p_barcode:row.barcode,p_brand:row.brand,p_category:row.category,p_unit:row.unit,p_price:row.price,p_stock_quantity:row.stockQuantity,p_minimum_stock:row.minimumStock})
              : await supabase.rpc("pri_import_product_with_provenance",{p_import_id:importId,p_supermarket_id:branch.id,p_source_row_number:row.sourceRow,p_name:row.name,p_sku:row.sku,p_barcode:row.barcode,p_brand:row.brand,p_category:row.category,p_unit:row.unit});
          } else {
            const productId=resolved(row);
            if(!productId){handleError(row,"Producto no encontrado por SKU o código de barras en esta sucursal.");continue;}
            if(importKind==="inventory")result=await supabase.rpc("pri_import_inventory_snapshot",{p_import_id:importId,p_supermarket_id:branch.id,p_product_id:productId,p_stock_quantity:row.stockQuantity,p_minimum_stock:row.minimumStock??0,p_source_row_number:row.sourceRow});
            if(importKind==="prices")result=await supabase.rpc("pri_import_price_with_provenance",{p_import_id:importId,p_supermarket_id:branch.id,p_product_id:productId,p_price:row.price,p_source:"csv",p_source_row_number:row.sourceRow});
            if(importKind==="daily_sales")result=await supabase.rpc("pri_import_daily_sales_observation",{p_import_id:importId,p_supermarket_id:branch.id,p_product_id:productId,p_sale_date:row.saleDate,p_quantity_sold:row.quantity,p_total_amount:row.amount,p_source_row_number:row.sourceRow});
          }
          if(result?.error)handleError(row,result.error.message);else processed++;
        }
      }
      const status=failed===0?"completed":processed>0?"partial":"failed";
      const updated=await supabase.from("csv_imports").update({status,rows_processed:processed,rows_failed:failed,error_details:rowErrors}).eq("id",importId).eq("supermarket_id",branch.id);
      if(updated.error)throw new Error("Los registros se procesaron, pero no se pudo cerrar el historial. ID de importación: "+importId);
      setNotice("Importación #"+importId+" finalizada: "+processed+" filas registradas; "+failed+" con error.");
      setFile(null);setRows([]);await loadHistory();
    }catch(e){setError(e instanceof Error?e.message:"No se pudo completar la importación.");}
    finally{setSaving(false);}
  }

  if (!readable.length) return <section className="content import-page"><div className="welcome-row"><div><div className="eyebrow">DATOS · INTEGRACIONES</div><h1>Importaciones</h1><p>Centro de integración y carga de datos.</p></div></div><section className="panel"><h2>{principal.is_super_admin ? "Acceso comercial separado" : "Sin sucursales autorizadas"}</h2><p>{principal.is_super_admin ? "Super Admin administra la plataforma, pero no obtiene acceso a datos comerciales de clientes. Entra con una membresía de organización autorizada para importar." : "Tu rol necesita imports.read en al menos una sucursal."}</p></section></section>;

  return <section className="content import-page">
    <div className="welcome-row"><div><div className="eyebrow">DATOS · INTEGRACIONES</div><h1>Centro de Integración de Datos</h1><p>Importa información comercial y prepara conexiones con tus sistemas actuales.</p></div><div className="date-chip"><FileSpreadsheet size={15}/> {readable.length} sucursal(es) autorizadas</div></div>
    <div className="security-strip"><CheckCircle2 size={16}/><span>Sesión autenticada</span><b>·</b><span>RLS por sucursal</span><b>·</b><span>Registro de importaciones</span></div>
    <section className="panel import-section">
      <div className="panel-head"><div><h3>Alcance de los datos</h3><p>La sucursal seleccionada determina dónde se registrarán los productos.</p></div><button className="outline-btn" type="button" onClick={() => void loadHistory()} disabled={loading}><RefreshCw size={15}/> Actualizar</button></div>
      <select className="inventory-filter" value={branchId} onChange={event => { setBranchId(event.target.value); setFile(null); setRows([]); setError(""); setNotice(""); }}>
        {readable.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>
    </section>
    <nav className="integration-tabs" aria-label="Categorías de integración">
      {([["files","Archivos"],["pos","POS y ERP"],["databases","Bases de datos"],["api","API y webhooks"]] as [Tab,string][]).map(([key,label]) => <button key={key} type="button" className={tab === key ? "integration-tab active" : "integration-tab"} onClick={() => setTab(key)}>{label}</button>)}
    </nav>
    {error && <div className="error-banner" role="alert"><AlertTriangle size={16}/>{error}</div>}
    {notice && <div className="success-banner" role="status"><CheckCircle2 size={16}/>{notice}</div>}
    {tab === "files" ? <>
      <section className="panel import-section">
        <div className="panel-head"><div><h3>Importación de datos</h3><p>CSV UTF-8 · hasta 10 MB y 10,000 filas · la sucursal seleccionada define el alcance.</p></div><span className="inventory-state good">CSV</span></div>
        <label className="import-kind-label">Tipo de importación<select className="inventory-filter" value={importKind} onChange={event=>{setImportKind(event.target.value as ImportKind);setFile(null);setRows([]);setError("");setNotice("");}}><option value="products">Catálogo de productos</option><option value="inventory">Saldo de inventario</option><option value="prices">Historial de precios</option><option value="daily_sales">Ventas diarias por producto</option><option value="individual_sales">Tickets POS (detalle)</option></select></label><div className="import-dropzone"><Upload size={24}/><b>Selecciona un archivo CSV</b><span>{importKind==="products"?"Nombre, SKU, código de barras, marca, categoría, unidad, precio, existencia y stock mínimo.":importKind==="inventory"?"SKU o código de barras, existencia absoluta y stock mínimo opcional.":importKind==="prices"?"SKU o código de barras y precio de venta.":importKind==="daily_sales"?"SKU o código de barras, fecha YYYY-MM-DD, cantidad vendida y monto total.": "Ticket ID, fecha/hora, SKU o código de barras, cantidad, precio unitario y descuento opcional. Cada ticket puede tener varias líneas."}</span><input type="file" accept=".csv,text/csv" onChange={event => void inspect(event.target.files?.[0] ?? null)}/></div>
        {file && <div className="import-file-row"><FileSpreadsheet size={18}/><span><b>{file.name}</b><small>{(file.size / 1024).toFixed(1)} KB</small></span><button className="icon-btn" type="button" onClick={() => { setFile(null); setRows([]); }} aria-label="Quitar archivo"><XCircle size={17}/></button></div>}
        {rows.length > 0 && <><div className="import-summary"><span>{validRows.length} filas válidas</span><span>{invalidRows.length} filas con error</span></div><div className="products-table-wrap"><table className="products-table"><thead><tr><th>Fila</th><th>Producto</th><th>SKU</th><th>Código de barras</th><th>Fecha</th><th>Ticket</th><th>Cantidad</th><th>Monto</th><th>Precio</th><th>Existencia</th><th>Stock mínimo</th><th>Estado</th></tr></thead><tbody>{rows.slice(0,30).map(row => <tr key={row.sourceRow}><td>{row.sourceRow}</td><td>{row.name || "—"}</td><td>{row.sku || "—"}</td><td>{row.barcode || "—"}</td><td>{row.saleDate || row.soldAt || "—"}</td><td>{row.externalId || "—"}</td><td>{row.quantity ?? "—"}</td><td>{row.amount == null ? "—" : row.amount.toFixed(2)}</td><td>{row.price == null ? (row.unitPrice == null ? "—" : row.unitPrice.toFixed(2)) : row.price.toFixed(2)}</td><td>{row.stockQuantity == null ? "—" : row.stockQuantity}</td><td>{row.minimumStock == null ? "—" : row.minimumStock}</td><td>{row.error ? <span className="inventory-state empty">{row.error}</span> : <span className="inventory-state good">Válida</span>}</td></tr>)}</tbody></table></div>{rows.length > 30 && <p className="muted-note">Vista previa de las primeras 30 de {rows.length} filas.</p>}</>}
        <div className="import-actions"><button className="primary-btn" type="button" onClick={() => void commit()} disabled={!canWrite || saving || !validRows.length || missingPricePermission || missingInventoryPermission}>{saving ? "Procesando…" : "Confirmar importación"}</button>{!canWrite && <small>Tu rol no tiene todos los permisos requeridos para este tipo de importación.</small>}{missingPricePermission && <small>El archivo incluye precios y requiere prices.create en esta sucursal.</small>}{missingInventoryPermission && <small>El archivo incluye existencias y requiere inventory.update en esta sucursal.</small>}</div>
      </section>
      <section className="panel import-section"><div className="panel-head"><div><h3>Historial de importaciones</h3><p>Últimas 100 operaciones visibles para tu rol y sucursales.</p></div><ClipboardList size={19}/></div>{loading ? <div className="empty-products">Cargando historial…</div> : <div className="products-table-wrap"><table className="products-table"><thead><tr><th>Archivo</th><th>Tipo</th><th>Estado</th><th>Registradas</th><th>Con error</th><th>Fecha</th></tr></thead><tbody>{history.map(item => <tr key={item.id}><td>{item.file_name}</td><td>{item.import_type}</td><td>{item.status}</td><td>{item.rows_processed}</td><td>{item.rows_failed}{item.error_details?.length ? <details className="import-error-details"><summary>Ver errores</summary><ul>{item.error_details.slice(0,20).map((detail,index)=><li key={index}>Fila {detail.row}: {detail.error}</li>)}</ul>{item.error_details.length > 20 && <small>Se muestran 20 de {item.error_details.length} errores.</small>}</details> : null}</td><td>{date(item.created_at)}</td></tr>)}</tbody></table>{!history.length && <div className="empty-products">Aún no hay importaciones registradas.</div>}</div>}</section>
    </> : <section className="panel import-section"><div className="panel-head"><div><h3>{tab === "pos" ? "Conectores POS y ERP" : tab === "databases" ? "Conexiones a bases de datos" : "API, webhooks y sincronización"}</h3><p>Preparación técnica; no representa una conexión activa.</p></div><ClipboardList size={20}/></div>{(tab === "pos" ? ["Alegra POS","Odoo","SAP Business One","Microsoft Dynamics 365","POS propio"] : tab === "databases" ? ["PostgreSQL","MySQL / MariaDB","Microsoft SQL Server","Oracle Database"] : ["API REST autenticada","Webhooks con firma HMAC","SFTP","Importaciones programadas"]).map(item => <div className="connector-row" key={item}><span>{item}</span><span className="inventory-state low">Por integrar</span></div>)}<p className="muted-note">Cada conector requiere implementación específica, autorización del proveedor, secretos del lado servidor, pruebas de idempotencia y validación de aislamiento por organización. No introduzcas credenciales en esta pantalla.</p></section>}
  </section>;
}
