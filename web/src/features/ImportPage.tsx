import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, ClipboardList, FileSpreadsheet, RefreshCw, Upload, XCircle } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type ImportRow = { name: string; sku: string | null; barcode: string | null; brand: string | null; category: string | null; unit: string | null; price: number | null; stockQuantity: number | null; minimumStock: number | null; sourceRow: number; error?: string };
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
function parseProducts(text: string): ImportRow[] {
  const matrix = parseCsv(text);
  if (matrix.length < 2) throw new Error("El CSV debe incluir encabezados y al menos una fila.");
  const headers = matrix[0].map(normalize);
  if (new Set(headers).size !== headers.length) throw new Error("Hay encabezados duplicados.");
  const columns = Object.fromEntries(Object.entries(aliases).map(([key, options]) => [key, headers.findIndex(header => options.includes(header))])) as Record<string, number>;
  if (columns.name < 0) throw new Error("Falta la columna obligatoria Nombre / Producto.");
  if (matrix.length > 10001) throw new Error("El límite es de 10,000 productos por archivo.");
  return matrix.slice(1).map((cells, index) => {
    const value = (key: string) => columns[key] >= 0 ? (cells[columns[key]] ?? "").trim() : "";
    const name = value("name");
    const numeric = (key: string, label: string): { value: number | null; error?: string } => {
      const raw = value(key);
      if (!raw) return { value: null };
      const parsed = Number(raw.replace(",", "."));
      if (!Number.isFinite(parsed) || parsed < 0 || (key === "price" && parsed === 0)) return { value: null, error: label + " debe ser un número válido y no negativo." };
      const decimals = key === "price" ? 2 : 3;
      if (Number(parsed.toFixed(decimals)) !== parsed) return { value: null, error: label + " admite máximo " + decimals + " decimales." };
      return { value: parsed };
    };
    const price = numeric("price", "Precio");
    const stock = numeric("stockQuantity", "Existencia");
    const minimum = numeric("minimumStock", "Stock mínimo");
    const rowError = !name ? "Falta el nombre del producto." : price.error || stock.error || minimum.error || (minimum.value != null && stock.value == null ? "El stock mínimo requiere una existencia inicial." : undefined);
    return { name, sku: value("sku") || null, barcode: value("barcode") || null, brand: value("brand") || null, category: value("category") || null, unit: value("unit") || null, price: price.value, stockQuantity: stock.value, minimumStock: minimum.value, sourceRow: index + 2, ...(rowError ? { error: rowError } : {}) };
  }).filter(row => row.name || row.error);
}
function date(value: string) { return new Intl.DateTimeFormat("es-PA", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value)); }

export function ImportPage({ principal, branches }: { principal: Principal; branches: Branch[] }) {
  const readable = useMemo(() => principal.is_super_admin ? [] : branches.filter(branch => can(principal, "imports.read", { branchId: branch.id })), [branches, principal]);
  const writable = useMemo(() => principal.is_super_admin ? [] : branches.filter(branch => can(principal, "imports.create", { branchId: branch.id }) && can(principal, "products.create", { branchId: branch.id })), [branches, principal]);
  const [branchId, setBranchId] = useState(String(writable[0]?.id ?? readable[0]?.id ?? ""));
  const [tab, setTab] = useState<Tab>("files");
  const [file, setFile] = useState<File | null>(null);
  const [rows, setRows] = useState<ImportRow[]>([]);
  const [history, setHistory] = useState<ImportRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const branch = branches.find(item => String(item.id) === branchId);
  const canWrite = writable.some(item => String(item.id) === branchId);
  const selectedRows = rows.filter(row => !row.error);
  const missingPricePermission = selectedRows.some(row => row.price != null) && !can(principal, "prices.create", { branchId: Number(branchId) });
  const missingInventoryPermission = selectedRows.some(row => row.stockQuantity != null) && !can(principal, "inventory.update", { branchId: Number(branchId) });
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
      const parsed = parseProducts(await selected.text());
      if (!parsed.length) throw new Error("No se encontraron filas con datos.");
      setRows(parsed);
      setNotice("Vista previa lista. Todavía no se ha escrito ningún dato.");
    } catch (e) { setError(e instanceof Error ? e.message : "No se pudo leer el archivo."); }
  }

  async function commit() {
    if (!supabase || !file || !branch || !canWrite || !validRows.length || saving) return;
    setSaving(true); setError(""); setNotice("");
    let fileHash: string | null = null;
    try {
      if (globalThis.crypto?.subtle) {
        const digest = await globalThis.crypto.subtle.digest("SHA-256", await file.arrayBuffer());
        fileHash = Array.from(new Uint8Array(digest)).map(value => value.toString(16).padStart(2, "0")).join("");
      }
      const { data: authData } = await supabase.auth.getUser();
      if (!authData.user) throw new Error("La sesión expiró. Inicia sesión nuevamente.");
      const created = await supabase.from("csv_imports").insert({
        supermarket_id: branch.id, uploaded_by: authData.user.id, file_name: file.name,
        import_type: "products", status: "processing", rows_processed: 0, rows_failed: 0, file_hash: fileHash,
      }).select("id").single();
      if (created.error || !created.data) throw created.error ?? new Error("No se pudo iniciar la importación.");
      const importId = Number(created.data.id);
      let processed = 0, failed = invalidRows.length;
      const rowErrors = invalidRows.map(row => ({ row: row.sourceRow, error: row.error ?? "Fila inválida" }));
      for (const row of validRows) {
        const result = row.price != null || row.stockQuantity != null || row.minimumStock != null
          ? await supabase.rpc("pri_import_product_catalog_row", {
              p_import_id: importId, p_supermarket_id: branch.id, p_source_row_number: row.sourceRow,
              p_name: row.name, p_sku: row.sku, p_barcode: row.barcode, p_brand: row.brand,
              p_category: row.category, p_unit: row.unit, p_price: row.price,
              p_stock_quantity: row.stockQuantity, p_minimum_stock: row.minimumStock,
            })
          : await supabase.rpc("pri_import_product_with_provenance", {
              p_import_id: importId, p_supermarket_id: branch.id, p_source_row_number: row.sourceRow,
              p_name: row.name, p_sku: row.sku, p_barcode: row.barcode, p_brand: row.brand,
              p_category: row.category, p_unit: row.unit,
            });
        if (result.error) { failed++; rowErrors.push({ row: row.sourceRow, error: result.error.message.slice(0, 240) }); }
        else processed++;
      }
      const status = failed === 0 ? "completed" : processed > 0 ? "partial" : "failed";
      const updated = await supabase.from("csv_imports").update({ status, rows_processed: processed, rows_failed: failed, error_details: rowErrors }).eq("id", importId).eq("supermarket_id", branch.id);
      if (updated.error) throw new Error("Los registros se procesaron, pero no se pudo cerrar el historial. Conserva el ID de importación: " + importId);
      setNotice("Importación #" + importId + " finalizada: " + processed + " productos registrados; " + failed + " filas con error.");
      setFile(null); setRows([]);
      await loadHistory();
    } catch (e) { setError(e instanceof Error ? e.message : "No se pudo completar la importación."); }
    finally { setSaving(false); }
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
        <div className="panel-head"><div><h3>Importación de catálogo de productos</h3><p>CSV UTF-8 · hasta 10 MB y 10,000 filas · no se conserva el archivo.</p></div><span className="inventory-state good">Operativo</span></div>
        <div className="import-dropzone"><Upload size={24}/><b>Selecciona un archivo CSV</b><span>Columnas admitidas: Nombre, SKU, Código de barras, Marca, Categoría, Unidad, Precio, Existencia y Stock mínimo. Precio y existencias son opcionales y se registran en la misma transacción.</span><input type="file" accept=".csv,text/csv" onChange={event => void inspect(event.target.files?.[0] ?? null)}/></div>
        {file && <div className="import-file-row"><FileSpreadsheet size={18}/><span><b>{file.name}</b><small>{(file.size / 1024).toFixed(1)} KB</small></span><button className="icon-btn" type="button" onClick={() => { setFile(null); setRows([]); }} aria-label="Quitar archivo"><XCircle size={17}/></button></div>}
        {rows.length > 0 && <><div className="import-summary"><span>{validRows.length} filas válidas</span><span>{invalidRows.length} filas con error</span></div><div className="products-table-wrap"><table className="products-table"><thead><tr><th>Fila</th><th>Producto</th><th>SKU</th><th>Código de barras</th><th>Precio</th><th>Existencia inicial</th><th>Stock mínimo</th><th>Estado</th></tr></thead><tbody>{rows.slice(0,30).map(row => <tr key={row.sourceRow}><td>{row.sourceRow}</td><td>{row.name || "—"}</td><td>{row.sku || "—"}</td><td>{row.barcode || "—"}</td><td>{row.price == null ? "—" : row.price.toFixed(2)}</td><td>{row.stockQuantity == null ? "—" : row.stockQuantity}</td><td>{row.minimumStock == null ? "—" : row.minimumStock}</td><td>{row.error ? <span className="inventory-state empty">{row.error}</span> : <span className="inventory-state good">Válida</span>}</td></tr>)}</tbody></table></div>{rows.length > 30 && <p className="muted-note">Vista previa de las primeras 30 de {rows.length} filas.</p>}</>}
        <div className="import-actions"><button className="primary-btn" type="button" onClick={() => void commit()} disabled={!canWrite || saving || !validRows.length || missingPricePermission || missingInventoryPermission}>{saving ? "Procesando…" : "Confirmar importación"}</button>{!canWrite && <small>Tu rol necesita imports.create y products.create para importar.</small>}{missingPricePermission && <small>El archivo incluye precios y requiere prices.create en esta sucursal.</small>}{missingInventoryPermission && <small>El archivo incluye existencias y requiere inventory.update en esta sucursal.</small>}</div>
      </section>
      <section className="panel import-section"><div className="panel-head"><div><h3>Historial de importaciones</h3><p>Últimas 100 operaciones visibles para tu rol y sucursales.</p></div><ClipboardList size={19}/></div>{loading ? <div className="empty-products">Cargando historial…</div> : <div className="products-table-wrap"><table className="products-table"><thead><tr><th>Archivo</th><th>Tipo</th><th>Estado</th><th>Registradas</th><th>Con error</th><th>Fecha</th></tr></thead><tbody>{history.map(item => <tr key={item.id}><td>{item.file_name}</td><td>{item.import_type}</td><td>{item.status}</td><td>{item.rows_processed}</td><td>{item.rows_failed}{item.error_details?.length ? <details className="import-error-details"><summary>Ver errores</summary><ul>{item.error_details.slice(0,20).map((detail,index)=><li key={index}>Fila {detail.row}: {detail.error}</li>)}</ul>{item.error_details.length > 20 && <small>Se muestran 20 de {item.error_details.length} errores.</small>}</details> : null}</td><td>{date(item.created_at)}</td></tr>)}</tbody></table>{!history.length && <div className="empty-products">Aún no hay importaciones registradas.</div>}</div>}</section>
    </> : <section className="panel import-section"><div className="panel-head"><div><h3>{tab === "pos" ? "Conectores POS y ERP" : tab === "databases" ? "Conexiones a bases de datos" : "API, webhooks y sincronización"}</h3><p>Preparación técnica; no representa una conexión activa.</p></div><ClipboardList size={20}/></div>{(tab === "pos" ? ["Alegra POS","Odoo","SAP Business One","Microsoft Dynamics 365","POS propio"] : tab === "databases" ? ["PostgreSQL","MySQL / MariaDB","Microsoft SQL Server","Oracle Database"] : ["API REST autenticada","Webhooks con firma HMAC","SFTP","Importaciones programadas"]).map(item => <div className="connector-row" key={item}><span>{item}</span><span className="inventory-state low">Por integrar</span></div>)}<p className="muted-note">Cada conector requiere implementación específica, autorización del proveedor, secretos del lado servidor, pruebas de idempotencia y validación de aislamiento por organización. No introduzcas credenciales en esta pantalla.</p></section>}
  </section>;
}
