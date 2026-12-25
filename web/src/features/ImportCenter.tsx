import { useEffect, useMemo, useState } from "react";
import { AlertCircle, CheckCircle2, Download, FileUp, ShieldCheck, X, Package as PackageIcon, Warehouse as WarehouseIcon, ChevronDown, Building2 } from "lucide-react";
import type { Branch, Principal } from "../lib/workspace";
import { can } from "../lib/workspace";
import { supabase, supabaseConfigured } from "../lib/supabase";

type ImportRow = {
  line: number;
  sku: string;
  barcode: string;
  name: string;
  brand: string;
  category: string;
  unit: string;
  cost: number | null;
  price: number | null;
  stock: number | null;
  minimum: number | null;
  errors: string[];
};

const MAX_FILE_BYTES = 20 * 1024 * 1024;
const MAX_ROWS = 100000;
const IMPORT_BATCH_SIZE = 250;
const PRODUCT_TEMPLATE = "sku,barcode,name,brand,category,unit,cost_price,sale_price\nSKU-001,7450000000012,Producto de ejemplo,Marca,Categoría,unidad,1.25,2.50\n";
const INVENTORY_TEMPLATE = "sku,barcode,stock_quantity,minimum_stock\nSKU-001,7450000000012,100,10\n";

function parseCsvLine(line: string, delimiter: string): string[] {
  const cells: string[] = [];
  let value = "";
  let quoted = false;
  for (let i = 0; i < line.length; i++) {
    const char = line[i];
    if (char === '"') {
      if (quoted && line[i + 1] === '"') { value += '"'; i++; }
      else quoted = !quoted;
    } else if (char === delimiter && !quoted) {
      cells.push(value.trim()); value = "";
    } else value += char;
  }
  cells.push(value.trim());
  return cells;
}

function normalizeHeader(value: string): string {
  return value.trim().toLocaleLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[\s-]+/g, "_");
}

function numberOrNull(value: string): number | null {
  if (!value.trim()) return null;
  const parsed = Number(value.trim().replace(",", "."));
  return Number.isFinite(parsed) ? parsed : Number.NaN;
}

function readCsv(text: string, mode: "products" | "inventory"): { rows: ImportRow[]; errors: string[] } {
  const lines = text.replace(/^\uFEFF/, "").split(/\r?\n/).filter(line => line.trim().length > 0);
  if (!lines.length) return { rows: [], errors: ["El archivo está vacío."] };
  const first = lines[0];
  const delimiter = [",", ";", "\t"].sort((a, b) => parseCsvLine(first, b).length - parseCsvLine(first, a).length)[0];
  const headers = parseCsvLine(first, delimiter).map(normalizeHeader);
  const aliases: Record<string, string[]> = {
    sku: ["sku", "codigo_sku", "codigo_producto"], barcode: ["barcode", "codigo_de_barras", "ean", "upc"],
    name: ["name", "nombre", "producto", "descripcion"], brand: ["brand", "marca"],
    category: ["category", "categoria"], unit: ["unit", "unidad"],
    cost_price: ["cost_price", "costo", "precio_costo"], sale_price: ["sale_price", "precio_venta", "precio"],
    stock_quantity: ["stock_quantity", "existencia", "stock", "cantidad"],
    minimum_stock: ["minimum_stock", "stock_minimo", "minimo"],
  };
  const index: Record<string, number> = {};
  for (const [field, names] of Object.entries(aliases)) index[field] = headers.findIndex(h => names.includes(h));
  const requiredMissing = (mode === "products" ? ["sku", "name", "sale_price"] : ["sku", "stock_quantity"]).filter(field => index[field] < 0);
  if (requiredMissing.length) return { rows: [], errors: [`Faltan columnas obligatorias: ${requiredMissing.join(", ")}.`] };
  if (new Set(headers).size !== headers.length) return { rows: [], errors: ["Hay encabezados duplicados. Corrige los nombres de columnas y vuelve a cargar el archivo."] };
  const rowLimit = mode === "inventory" ? 10000 : MAX_ROWS;
  if (lines.length - 1 > rowLimit) return { rows: [], errors: [`El archivo supera el máximo de ${rowLimit.toLocaleString("es-PA")} filas para esta modalidad.`] };
  const rows: ImportRow[] = lines.slice(1).map((line, offset) => {
    const cells = parseCsvLine(line, delimiter);
    const get = (field: string) => index[field] >= 0 ? (cells[index[field]] ?? "") : "";
    const cost = numberOrNull(get("cost_price"));
    const price = numberOrNull(get("sale_price"));
    const stock = numberOrNull(get("stock_quantity"));
    const minimum = numberOrNull(get("minimum_stock"));
    const row: ImportRow = {
      line: offset + 2, sku: get("sku"), barcode: get("barcode"), name: get("name"),
      brand: get("brand"), category: get("category"), unit: get("unit") || "unidad",
      cost, price, stock, minimum, errors: [],
    };
    if (!row.sku) row.errors.push("SKU vacío");
    if (mode === "products" && !row.name) row.errors.push("Nombre vacío");
    for (const [label, value] of [["Costo", cost], ["Precio", price], ["Existencia", stock], ["Stock mínimo", minimum]] as const) {
      if (Number.isNaN(value)) row.errors.push(`${label}: número inválido`);
      else if (value !== null && value < 0) row.errors.push(`${label}: no puede ser negativo`);
    }
    if (mode === "products" && row.price === null) row.errors.push("Precio de venta requerido");
    if (mode === "inventory" && row.stock === null) row.errors.push("Existencia requerida");
    return row;
  });
  const seenSku = new Set<string>();
  const seenBarcode = new Set<string>();
  for (const row of rows) {
    const sku = row.sku.toLocaleLowerCase();
    const barcode = row.barcode.trim();
    if (sku && seenSku.has(sku)) row.errors.push("SKU duplicado dentro del archivo");
    if (sku) seenSku.add(sku);
    if (barcode && seenBarcode.has(barcode)) row.errors.push("Código de barras duplicado dentro del archivo");
    if (barcode) seenBarcode.add(barcode);
  }
  return { rows, errors: [] };
}

export function ImportCenter({ principal, branches, selectedBranchId }: {
  principal: Principal; branches: Branch[]; selectedBranchId: number | "all";
}) {
  const [mode, setMode] = useState<"products" | "inventory">("products");
  const writableBranches = useMemo(() => branches.filter(branch =>
    can(principal, "imports.read", { branchId: branch.id }) &&
    can(principal, "imports.create", { branchId: branch.id }) &&
    can(principal, "inventory.update", { branchId: branch.id }) &&
    (mode === "products"
      ? can(principal, "products.create", { branchId: branch.id }) && can(principal, "prices.create", { branchId: branch.id })
      : can(principal, "inventory.update", { branchId: branch.id }))
  ), [principal, branches, mode]);
  const initialBranch = selectedBranchId !== "all" && writableBranches.some(b => b.id === selectedBranchId)
    ? String(selectedBranchId) : String(writableBranches[0]?.id ?? "");
  const [branchId, setBranchId] = useState(initialBranch);
  useEffect(() => { if (!writableBranches.some(branch => String(branch.id) === branchId)) setBranchId(initialBranch); }, [writableBranches, branchId, initialBranch]);
  const [fileName, setFileName] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [importProgress, setImportProgress] = useState(0);
  const [importProcessed, setImportProcessed] = useState(0);
  const [importFailed, setImportFailed] = useState(0);
  const [importJobId, setImportJobId] = useState("");
  const [importStatus, setImportStatus] = useState("");
  const [importMessage, setImportMessage] = useState("");
  const [rows, setRows] = useState<ImportRow[]>([]);
  const [fileErrors, setFileErrors] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const invalidCount = rows.filter(row => row.errors.length).length;
  const validCount = rows.length - invalidCount;

  async function handleFile(file?: File) {
    setRows([]); setFileErrors([]); setFileName(""); setSelectedFile(null);
    setImportProgress(0); setImportProcessed(0); setImportFailed(0); setImportJobId(""); setImportStatus(""); setImportMessage("");
    if (!file) return;
    if (!file.name.toLocaleLowerCase().endsWith(".csv")) {
      setFileErrors(["En esta primera etapa se admite CSV UTF-8. La lectura de Excel y la importación histórica se incorporarán en la siguiente fase."]);
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setFileErrors(["El archivo supera el límite de 20 MB. Divídelo en archivos más pequeños."]);
      return;
    }
    setBusy(true);
    try {
      const parsed = readCsv(await file.text(), mode);
      setFileName(file.name); setSelectedFile(file); setRows(parsed.rows); setFileErrors(parsed.errors);
      if (!parsed.errors.length && !parsed.rows.length) setFileErrors(["No se encontraron filas de datos para validar."]);
    } catch {
      setFileErrors(["No se pudo leer el archivo. Comprueba que sea un CSV UTF-8 válido."]);
    } finally { setBusy(false); }
  }

  async function startCatalogImport() {
    if (mode !== "products" || !selectedFile || !branchId || !supabaseConfigured || !supabase || busy || invalidCount > 0 || !rows.length || importStatus === "completed") return;
    const supermarketId = Number(branchId);
    if (!Number.isSafeInteger(supermarketId) || supermarketId <= 0) {
      setFileErrors(["La sucursal seleccionada no es válida."]);
      return;
    }
    setBusy(true);
    setFileErrors([]);
    setImportProgress(0);
    setImportProcessed(0);
    setImportFailed(0);
    setImportMessage("Calculando la huella del archivo y preparando el trabajo seguro...");
    try {
      const digest = await crypto.subtle.digest("SHA-256", await selectedFile.arrayBuffer());
      const fileHash = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("");
      const { data: createdJob, error: createError } = await supabase.rpc("pri_create_catalog_import_job", {
        p_supermarket_id: supermarketId,
        p_file_name: selectedFile.name,
        p_file_size_bytes: selectedFile.size,
        p_file_sha256: fileHash,
      });
      if (createError) throw createError;
      if (!createdJob) throw new Error("El servidor no devolvió el identificador del trabajo.");
      const currentJobId = String(createdJob);
      setImportJobId(currentJobId);
      const { data: existingJob } = await supabase.from("pri_catalog_import_jobs")
        .select("status,rows_processed,rows_failed")
        .eq("id", currentJobId)
        .maybeSingle();
      if (existingJob && !["processing", "pending"].includes(String(existingJob.status))) {
        setImportProcessed(Number(existingJob.rows_processed ?? 0));
        setImportFailed(Number(existingJob.rows_failed ?? 0));
        setImportProgress(100);
        setImportStatus(String(existingJob.status));
        setImportMessage("Este archivo ya tiene un trabajo finalizado en esta sucursal. No se volverán a insertar sus filas.");
        return;
      }
      setImportMessage("Procesando el catálogo por lotes. Puedes reintentar con el mismo archivo si la conexión se interrumpe.");
      let processed = 0;
      let failed = 0;
      for (let offset = 0; offset < rows.length; offset += IMPORT_BATCH_SIZE) {
        const batch = rows.slice(offset, offset + IMPORT_BATCH_SIZE).map(row => ({
          source_row_number: row.line,
          sku: row.sku,
          barcode: row.barcode || null,
          name: row.name,
          brand: row.brand || null,
          category: row.category || null,
          unit: row.unit || "unidad",
          cost_price: row.cost === null ? null : String(row.cost),
          sale_price: String(row.price),
          stock_quantity: row.stock === null ? "0" : String(row.stock),
          minimum_stock: row.minimum === null ? "0" : String(row.minimum),
        }));
        const { data, error } = await supabase.rpc("pri_process_catalog_import_batch", {
          p_job_id: currentJobId,
          p_rows: batch,
        });
        if (error) throw error;
        const summary = (data ?? {}) as { rows_processed?: number; rows_failed?: number; processed?: number; failed?: number };
        processed = summary.rows_processed ?? processed + (summary.processed ?? 0);
        failed = summary.rows_failed ?? failed + (summary.failed ?? 0);
        setImportProcessed(processed);
        setImportFailed(failed);
        setImportProgress(Math.min(99, Math.round(((offset + batch.length) / rows.length) * 99)));
      }
      const { data: finalized, error: finalizeError } = await supabase.rpc("pri_finalize_catalog_import_job", {
        p_job_id: currentJobId,
        p_total_rows: rows.length,
      });
      if (finalizeError) throw finalizeError;
      const result = (finalized ?? {}) as { processed?: number; failed?: number; status?: string };
      processed = result.processed ?? processed;
      failed = result.failed ?? failed;
      setImportProcessed(processed);
      setImportFailed(failed);
      setImportProgress(100);
      setImportStatus(result.status ?? (failed ? "partial" : "completed"));
      setImportMessage("Importación del catálogo finalizada. Los resultados quedaron registrados en PRI.");
    } catch (error) {
      setFileErrors([error instanceof Error ? error.message : "No se pudo completar la importación."]);
      setImportMessage("El trabajo permanece protegido por huella de archivo e idempotencia por fila. Reintenta con el mismo archivo para continuar sin duplicar registros.");
    } finally {
      setBusy(false);
    }
  }

  async function startInventoryImport() {
    if (mode !== "inventory" || !selectedFile || !branchId || !supabaseConfigured || !supabase || busy || invalidCount > 0 || !rows.length || !!importStatus) return;
    const supermarketId = Number(branchId);
    if (!Number.isSafeInteger(supermarketId) || supermarketId <= 0 || rows.length > 10000) {
      setFileErrors(["Selecciona una sucursal válida y un archivo de hasta 10.000 filas."]); return;
    }
    setBusy(true); setFileErrors([]); setImportProgress(0); setImportProcessed(0); setImportFailed(0);
    setImportMessage("Preparando el inventario y verificando que el archivo no se haya aplicado antes.");
    let currentImportId: number | null = null;
    try {
      const digest = await crypto.subtle.digest("SHA-256", await selectedFile.arrayBuffer());
      const fileHash = Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("");
      const { data: existing, error: lookupError } = await supabase.from("csv_imports")
        .select("id,status,rows_processed,rows_failed")
        .eq("supermarket_id", supermarketId).eq("import_type", "inventory").eq("file_hash", fileHash).maybeSingle();
      if (lookupError) throw lookupError;
      if (existing) {
        currentImportId = Number(existing.id); setImportJobId(String(existing.id));
        setImportProcessed(Number(existing.rows_processed ?? 0)); setImportFailed(Number(existing.rows_failed ?? 0));
        setImportProgress(100); setImportStatus(String(existing.status));
        setImportMessage(existing.status === "completed"
          ? "Este archivo ya fue aplicado en esta sucursal. No se volverán a modificar las existencias."
          : "Este archivo ya tiene un intento previo. PRI bloquea su repetición automática para evitar sobrescribir cambios posteriores; requiere conciliación.");
        return;
      }
      const { data: created, error: createError } = await supabase.from("csv_imports").insert({
        supermarket_id: supermarketId, uploaded_by: principal.user_id, file_name: selectedFile.name.slice(0,255),
        import_type: "inventory", status: "processing", rows_processed: 0, rows_failed: 0, file_hash: fileHash,
      }).select("id").single();
      if (createError) {
        const { data: raced } = await supabase.from("csv_imports").select("id,status,rows_processed,rows_failed")
          .eq("supermarket_id", supermarketId).eq("import_type", "inventory").eq("file_hash", fileHash).maybeSingle();
        if (raced) {
          setImportJobId(String(raced.id)); setImportStatus(String(raced.status)); setImportProgress(100);
          setImportMessage("Otro intento registró este archivo primero. PRI no repetirá su aplicación."); return;
        }
        throw createError;
      }
      currentImportId = Number(created.id); setImportJobId(String(currentImportId));
      setImportMessage("Validando los SKU contra el catálogo de esta sucursal...");
      const { data: catalog, error: catalogError } = await supabase.from("products")
        .select("id,sku").eq("supermarket_id", supermarketId).limit(50000);
      if (catalogError) throw catalogError;
      const productBySku = new Map<string,number>();
      for (const product of catalog ?? []) {
        const key = String(product.sku ?? "").trim().toLocaleLowerCase();
        if (!key || productBySku.has(key)) throw new Error("El catálogo contiene SKU duplicados; se detuvo la importación para evitar asignar existencias al producto equivocado.");
        productBySku.set(key,Number(product.id));
      }
      const matched = rows.map(row=>({row,productId:productBySku.get(row.sku.trim().toLocaleLowerCase())??null}));
      const productIds = [...new Set(matched.flatMap(item=>item.productId?[item.productId]:[]))].sort((a,b)=>a-b);
      if (productIds.length) {
        const args={p_import_id:currentImportId,p_supermarket_id:supermarketId,p_product_ids:productIds};
        let baseline=await supabase.rpc("pri_capture_csv_inventory_baseline",args);
        if (baseline.error) baseline=await supabase.rpc("pri_capture_csv_inventory_baseline",args);
        if (baseline.error || !(baseline.data as {accepted?:boolean}|null)?.accepted) throw baseline.error??new Error("PRI no confirmó la línea base de inventario.");
      }
      setImportMessage("Aplicando saldos con control de concurrencia e idempotencia por fila...");
      const outcomes:Array<{source_row_number:number;status:"rejected"|"unknown";error_code:string}>=[];
      const details:string[]=[];
      for(let index=0;index<matched.length;index++){
        const item=matched[index];
        if(!item.productId){
          outcomes.push({source_row_number:item.row.line,status:"rejected",error_code:"MISSING_PRODUCT"});
          details.push("Fila "+item.row.line+": SKU no encontrado en esta sucursal.");
        } else {
          const args={p_import_id:currentImportId,p_supermarket_id:supermarketId,p_product_id:item.productId,
            p_stock_quantity:item.row.stock??0,p_minimum_stock:item.row.minimum??0,p_source_row_number:item.row.line};
          let result=await supabase.rpc("pri_import_inventory_snapshot",args);
          if(result.error) result=await supabase.rpc("pri_import_inventory_snapshot",args);
          if(result.error || !(result.data as {accepted?:boolean}|null)?.accepted){
            const {data:ledger}=await supabase.from("csv_import_rows").select("status,target_table,target_record_id")
              .eq("import_id",currentImportId).eq("supermarket_id",supermarketId).eq("source_row_number",item.row.line).maybeSingle();
            if(ledger?.status==="committed"&&ledger.target_table==="inventory"&&Number(ledger.target_record_id)>0) {
              // The server committed the snapshot even though the response was lost.
            } else if(ledger?.status==="rejected") {
              outcomes.push({source_row_number:item.row.line,status:"rejected",error_code:"WRITE_REJECTED"});
            } else {
              const code=String((result.error as {code?:string}|null)?.code??"");
              const rejected=["22023","42501","23503","55000","22003"].includes(code);
              outcomes.push({source_row_number:item.row.line,status:rejected?"rejected":"unknown",error_code:rejected?"WRITE_REJECTED":"UNKNOWN_RPC_OUTCOME"});
              if(!rejected) details.push("Fila "+item.row.line+": resultado no confirmado; requiere conciliación.");
            }
          }
        }
        if((index+1)%10===0||index===matched.length-1) setImportProgress(Math.min(95,Math.round((index+1)/matched.length*95)));
      }
      if(outcomes.length){
        const {data:recorded,error:outcomeError}=await supabase.rpc("pri_record_import_row_outcomes",{
          p_import_id:currentImportId,p_supermarket_id:supermarketId,p_outcomes:outcomes,
        });
        if(outcomeError||!(recorded as {accepted?:boolean}|null)?.accepted) throw outcomeError??new Error("No se pudieron registrar los resultados de las filas.");
      }
      const {data:ledgerRows,error:ledgerError}=await supabase.from("csv_import_rows")
        .select("source_row_number,status,target_table,target_record_id").eq("import_id",currentImportId)
        .eq("supermarket_id",supermarketId).order("source_row_number").limit(10000);
      if(ledgerError) throw ledgerError;
      const ledgerByRow=new Map<number,{status:string;target_table:string|null;target_record_id:number|null}>();
      for(const entry of ledgerRows??[]) ledgerByRow.set(Number(entry.source_row_number),entry as {status:string;target_table:string|null;target_record_id:number|null});
      let committed=0,rejected=0,unresolved=0;
      for(const row of rows){
        const entry=ledgerByRow.get(row.line);
        if(entry?.status==="committed"&&entry.target_table==="inventory"&&Number(entry.target_record_id)>0) committed++;
        else if(entry?.status==="rejected") rejected++;
        else unresolved++;
      }
      const status=unresolved>0?"processing":committed>0&&rejected>0?"partial":committed>0?"completed":rejected>0?"failed":"processing";
      const {error:updateError}=await supabase.from("csv_imports").update({
        status,rows_processed:committed,rows_failed:rejected,error_details:details.length?details.slice(0,100).map(error=>({error})):null,
      }).eq("id",currentImportId).eq("supermarket_id",supermarketId);
      if(updateError) throw updateError;
      setImportProcessed(committed);setImportFailed(rejected);setImportProgress(status==="processing"?95:100);setImportStatus(status);
      setImportMessage(status==="processing"?"Hay filas cuyo resultado no pudo confirmarse. No vuelvas a cargar el archivo; requiere conciliación."
        :status==="partial"?"Inventario aplicado parcialmente. Los rechazos quedaron registrados; revisa el resultado antes de preparar otro archivo."
        :status==="completed"?"Inventario actualizado. Cada ajuste quedó registrado en el historial de movimientos."
        :"No se aplicaron ajustes válidos. Revisa los SKU y los permisos de la sucursal.");
    } catch(error) {
      setFileErrors([error instanceof Error?error.message:"No se pudo completar la importación de inventario."]);
      setImportMessage(currentImportId?"El trabajo conserva su registro. No repitas el archivo hasta revisar su estado y conciliación."
        :"No se creó ningún trabajo de importación.");
    } finally {setBusy(false);}
  }

  function downloadTemplate() {
    const blob = new Blob([mode === "products" ? PRODUCT_TEMPLATE : INVENTORY_TEMPLATE], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url; anchor.download = mode === "products" ? "plantilla_productos_pri.csv" : "plantilla_inventario_pri.csv"; anchor.click();
    URL.revokeObjectURL(url);
  }

  return <div className="content import-page">
    <div className="welcome-row"><div><div className="eyebrow">OPERACIONES · CENTRO DE DATOS</div><h1>Importar datos</h1><p>Prepara catálogos y existencias de tus sucursales con validación antes de incorporarlos a PRI.</p></div></div>
    <div className="security-strip"><ShieldCheck size={17}/><span>Sesión autenticada</span><b>·</b><span>Validación local</span><b>·</b><span>Alcance por sucursal</span></div>
    <section className={`import-workspace panel import-workspace--${mode}`}>
      <div className="import-workspace-head"><div><span className="import-step">01 · PREPARAR</span><h2>Prepara la información que vas a incorporar</h2><p>Productos e inventario son operaciones independientes conectadas al catálogo central de PRI.</p></div></div>
      <div className="import-mode-switch" role="tablist" aria-label="Tipo de importación">
        <button type="button" role="tab" aria-selected={mode === "products"} className={mode === "products" ? "active" : ""} onClick={()=>{setMode("products");setRows([]);setFileName("");setSelectedFile(null);setFileErrors([]);setImportProgress(0);setImportProcessed(0);setImportFailed(0);setImportJobId("");setImportStatus("");setImportMessage("");}}><span className="import-mode-icon"><PackageIcon size={21}/></span><span><strong>Productos</strong><small>Crear o actualizar catálogo maestro</small></span></button>
        <button type="button" role="tab" aria-selected={mode === "inventory"} className={mode === "inventory" ? "active" : ""} onClick={()=>{setMode("inventory");setRows([]);setFileName("");setSelectedFile(null);setFileErrors([]);setImportProgress(0);setImportProcessed(0);setImportFailed(0);setImportJobId("");setImportStatus("");setImportMessage("");}}><span className="import-mode-icon"><WarehouseIcon size={21}/></span><span><strong>Inventario</strong><small>Cargar existencias por sucursal</small></span></button>
      </div>
      <div className={`import-mode-intro import-mode-intro--${mode}`}>
        <div className="import-mode-intro__icon">{mode === "products" ? <PackageIcon size={25}/> : <WarehouseIcon size={25}/>}</div>
        <div>
          <span className="import-step">{mode === "products" ? "GESTIÓN DEL CATÁLOGO" : "CONTROL DE EXISTENCIAS"}</span>
          <h2>{mode === "products" ? "Incorporar productos al catálogo maestro" : "Actualizar inventario de una sucursal"}</h2>
          <p>{mode === "products" ? "Registra productos nuevos o actualiza su información comercial. Cada SKU y código de barras se valida para evitar duplicados." : "Carga saldos por SKU para la sucursal seleccionada. PRI contrasta cada producto con el catálogo existente y no crea artículos nuevos."}</p>
        </div>
      </div>
      <div className="import-process-steps">
        {(mode === "products" ? [
          ["01","Identidad","SKU, código de barras y nombre"],
          ["02","Clasificación","Marca, categoría y unidad"],
          ["03","Datos comerciales","Costo y precio de venta"],
        ] : [
          ["01","Ubicación","Sucursal donde se aplicará el saldo"],
          ["02","Identificación","SKU de un producto ya registrado"],
          ["03","Existencias","Cantidad disponible y stock mínimo"],
        ]).map(([number,title,detail])=><div className="import-process-step" key={number}><span>{number}</span><div><strong>{title}</strong><small>{detail}</small></div></div>)}
      </div>
      <div className="import-workspace-head import-template-row"><div><span className="import-step">{mode === "products" ? "ARCHIVO DEL CATÁLOGO" : "ARCHIVO DE EXISTENCIAS"}</span><p>{mode === "products" ? "Descarga la estructura para productos y datos comerciales." : "Descarga la estructura de saldos para productos existentes."}</p></div><button type="button" className="outline-btn" onClick={downloadTemplate}><Download size={16}/> {mode === "products" ? "Plantilla de productos" : "Plantilla de inventario"}</button></div>
      <div className="import-branch-field"><label className="import-field-label" htmlFor="pri-import-branch">{mode === "products" ? "Sucursal de referencia para permisos" : "Sucursal donde se actualizará el inventario"}</label><div className="import-branch-control"><Building2 size={18}/><select id="pri-import-branch" value={branchId} onChange={e=>setBranchId(e.target.value)}>{writableBranches.map(branch=><option key={branch.id} value={branch.id}>{branch.name}</option>)}</select><ChevronDown size={16}/></div><small>{mode === "products" ? "El acceso al catálogo se valida según tu alcance autorizado." : "Las cantidades se aplicarán únicamente a esta sucursal; no afectan las demás ubicaciones."}</small></div>
      <div className={`import-dropzone ${dragActive ? "drag-active" : ""}`} onDragOver={e=>{e.preventDefault();setDragActive(true);}} onDragLeave={()=>setDragActive(false)} onDrop={e=>{e.preventDefault();setDragActive(false);void handleFile(e.dataTransfer.files?.[0]);}}><div className="import-upload-icon"><FileUp size={24}/></div><strong>{busy ? "Leyendo archivo…" : fileName || (mode === "products" ? "Arrastra el catálogo de productos aquí" : "Arrastra el archivo de existencias aquí")}</strong><span>{mode === "products" ? "CSV de catálogo · SKU, nombre, marca, categoría y precios" : "CSV de inventario · SKU existente, existencia y stock mínimo"} · Hasta 20 MB · 100.000 filas</span><label className="import-file-button" htmlFor="pri-import-file">{fileName ? "Cambiar archivo" : "Seleccionar archivo"}</label><input id="pri-import-file" type="file" accept=".csv,text/csv" disabled={busy || !branchId} onChange={e=>void handleFile(e.target.files?.[0])}/></div>
      {fileErrors.map((error,i)=><div className="error-banner" role="alert" key={i}><AlertCircle size={16}/>{error}</div>)}
      {rows.length > 0 && <div className="import-validation">
        <div className="import-summary"><div><small>FILAS LEÍDAS</small><strong>{rows.length.toLocaleString("es-PA")}</strong></div><div><small>VÁLIDAS</small><strong className="import-good">{validCount.toLocaleString("es-PA")}</strong></div><div><small>CON ERRORES</small><strong className={invalidCount ? "import-bad" : "import-good"}>{invalidCount.toLocaleString("es-PA")}</strong></div></div>
        <div className="import-validation-title"><h3>{mode === "products" ? "Revisión del catálogo antes de incorporarlo" : "Revisión de saldos antes de actualizar existencias"}</h3><span>{Math.min(rows.length, 100)} de {rows.length.toLocaleString("es-PA")} filas</span></div>
        <div className="import-preview-scroll"><table><thead><tr><th>Línea</th><th>SKU</th>{mode === "products" ? <><th>Producto</th><th>Marca</th><th>Categoría</th><th>Código de barras</th><th>Costo</th><th>Precio de venta</th></> : <><th>Código de barras</th><th>Existencia nueva</th><th>Stock mínimo</th></>}<th>Resultado</th></tr></thead><tbody>
          {rows.slice(0,100).map(row=><tr key={row.line}><td>{row.line}</td><td>{row.sku || "—"}</td>{mode === "products" ? <><td>{row.name || "—"}</td><td>{row.brand || "—"}</td><td>{row.category || "—"}</td><td>{row.barcode || "—"}</td><td>{row.cost ?? "—"}</td><td>{row.price ?? "—"}</td></> : <><td>{row.barcode || "—"}</td><td>{row.stock ?? "—"}</td><td>{row.minimum ?? "—"}</td></>}<td>{row.errors.length ? <span className="import-row-error" title={row.errors.join("; ")}><AlertCircle size={14}/>{row.errors.join("; ")}</span> : <span className="import-row-valid"><CheckCircle2 size={14}/> Válida</span>}</td></tr>)}
        </tbody></table></div>
        <button type="button" className="outline-btn" onClick={()=>{setRows([]);setFileName("");setSelectedFile(null);setFileErrors([]);setImportProgress(0);setImportProcessed(0);setImportFailed(0);setImportJobId("");setImportStatus("");setImportMessage("");}}><X size={15}/> Quitar archivo</button>
        <div className="import-validation">
          <div className="import-validation-title"><h3>{mode === "products" ? "Incorporación segura al catálogo" : "Actualización segura de existencias"}</h3><span>{importStatus || "Lista para iniciar"}</span></div>
          <button type="button" className="primary-btn" disabled={busy || !selectedFile || invalidCount > 0 || !branchId || !!importStatus} onClick={() => void (mode === "products" ? startCatalogImport() : startInventoryImport())}>
            {busy ? "Procesando importación..." : importStatus ? "Importación finalizada" : "Iniciar importación"}
          </button>
          {importMessage && <p>{importMessage}</p>}
          {importJobId && <p>Trabajo: {importJobId}</p>}
          {(importProgress > 0 || importStatus) && <div className="import-summary">
            <div><small>PROGRESO</small><strong>{importProgress}%</strong></div>
            <div><small>PROCESADAS</small><strong className="import-good">{importProcessed.toLocaleString("es-PA")}</strong></div>
            <div><small>RECHAZADAS</small><strong className={importFailed ? "import-bad" : "import-good"}>{importFailed.toLocaleString("es-PA")}</strong></div>
          </div>}
        </div>
      </div>}
      {!writableBranches.length && <div className="notice">Tu cuenta no tiene una sucursal con todos los permisos necesarios para preparar una importación de catálogo e inventario.</div>}
    </section>
    <section className="import-next-stage">
      <div><span className="import-step">SIGUIENTE ETAPA</span><h2>{mode === "products" ? "Confirmación e incorporación al catálogo maestro" : "Confirmación y actualización de existencias"}</h2><p>{mode === "products" ? "Los productos se incorporan mediante trabajos persistentes, lotes transaccionales, validación de permisos y protección idempotente por archivo y fila." : "Las existencias se aplican como snapshots absolutos, con línea base, control de concurrencia y ledger idempotente por fila."}</p></div>
      <span className="import-stage-status">Procesamiento backend protegido</span>
    </section>
  </div>;
}

