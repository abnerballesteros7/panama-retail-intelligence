import { useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Search, RefreshCw, Package, AlertCircle, Plus, X, ShieldCheck, Camera, ScanLine } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type Product = {
  id: number; supermarket_id: number; sku: string | null; barcode: string | null;
  name: string; brand: string | null; category: string | null; unit: string | null;
  cost_price: number | null; sale_price: number | null;
  stock_quantity: number | null; minimum_stock: number | null;
  is_active: boolean; created_at: string; updated_at: string;
};

const money = (value: number | null) => value == null
  ? "—" : new Intl.NumberFormat("es-PA", { style: "currency", currency: "USD" }).format(value);
const quantity = (value: number) => new Intl.NumberFormat("es-PA", { maximumFractionDigits: 3 }).format(value);

type BarcodeDetectorLike = { detect(source: HTMLVideoElement): Promise<Array<{ rawValue: string }>>; };
type BarcodeDetectorConstructor = { new (options?: { formats?: string[] }): BarcodeDetectorLike; getSupportedFormats(): Promise<string[]>; };

export function ProductsPage({ principal, branches }: { principal: Principal; branches: Branch[] }) {
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [search, setSearch] = useState("");
  const [activeOnly, setActiveOnly] = useState(true);
  const [page, setPage] = useState(0);
  const [showCreate, setShowCreate] = useState(false);
  const [branchId, setBranchId] = useState(String(branches[0]?.id ?? ""));
  const [sku, setSku] = useState("");
  const [barcode, setBarcode] = useState("");
  const [name, setName] = useState("");
  const [brand, setBrand] = useState("");
  const [category, setCategory] = useState("");
  const [unit, setUnit] = useState("unidad");
  const [costPrice, setCostPrice] = useState("");
  const [salePrice, setSalePrice] = useState("");
  const [initialStock, setInitialStock] = useState("0");
  const [minimumStock, setMinimumStock] = useState("0");
  const [scanInput, setScanInput] = useState("");
  const [cameraOpen, setCameraOpen] = useState(false);
  const [scannerError, setScannerError] = useState("");
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const pageSize = 50;

  function resolveScannedBarcode(raw: string) {
    const code = raw.trim();
    if (!code) return;
    setScanInput(code);
    setScannerError("");
    const targetBranch = Number(branchId);
    const match = products.find(product => product.supermarket_id === targetBranch
      && String(product.barcode ?? "").trim().toLocaleLowerCase() === code.toLocaleLowerCase());
    if (match) {
      setSearch(code);
      setPage(0);
      setNotice("Producto encontrado: " + match.name + ". Sucursal: " + (branchNames.get(targetBranch) ?? targetBranch) + ".");
      setShowCreate(false);
      return;
    }
    if (!writable.some(branch => branch.id === targetBranch)) {
      setScannerError("El código no está registrado en esta sucursal y tu rol no tiene permisos para crear productos aquí.");
      return;
    }
    setBarcode(code);
    setShowCreate(true);
    setNotice("Código no encontrado en esta sucursal. Completa los datos para registrar el producto.");
  }

  useEffect(() => {
    if (!cameraOpen) return;
    let stopped = false;
    let stream: MediaStream | undefined;
    let timer: number | undefined;
    async function startCamera() {
      const Detector = (window as Window & { BarcodeDetector?: BarcodeDetectorConstructor }).BarcodeDetector;
      if (!Detector) {
        setScannerError("Este navegador no ofrece lectura de códigos por cámara. Usa un lector USB/Bluetooth o escribe el código.");
        setCameraOpen(false);
        return;
      }
      if (!navigator.mediaDevices?.getUserMedia) {
        setScannerError("La cámara requiere HTTPS y permisos del navegador. Usa un lector USB/Bluetooth si no está disponible.");
        setCameraOpen(false);
        return;
      }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: "environment" } }, audio: false });
        if (stopped || !videoRef.current) {
          stream.getTracks().forEach(track => track.stop());
          return;
        }
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
        const supported = await Detector.getSupportedFormats();
        const formats = ["ean_13", "ean_8", "upc_a", "upc_e", "code_128"].filter(format => supported.includes(format));
        if (!formats.length) throw new Error("No supported retail barcode formats");
        const detector = new Detector({ formats });
        const scan = async () => {
          if (stopped || !videoRef.current) return;
          try {
            const codes = await detector.detect(videoRef.current);
            const value = codes.find(code => code.rawValue?.trim())?.rawValue;
            if (value) {
              resolveScannedBarcode(value);
              setCameraOpen(false);
              return;
            }
          } catch {
            setScannerError("No se pudo leer el código. Ajusta la iluminación y vuelve a intentarlo.");
          }
          if (!stopped) timer = window.setTimeout(() => void scan(), 180);
        };
        void scan();
      } catch {
        setScannerError("No se pudo acceder a la cámara. Revisa los permisos del navegador.");
        setCameraOpen(false);
      }
    }
    void startCamera();
    return () => {
      stopped = true;
      if (timer !== undefined) window.clearTimeout(timer);
      stream?.getTracks().forEach(track => track.stop());
      if (videoRef.current) videoRef.current.srcObject = null;
    };
  }, [cameraOpen, products, branchId, writable, branchNames]);
  const readable = useMemo(() => branches.filter(b => can(principal, "products.read", { branchId: b.id })), [branches, principal]);
  const writable = useMemo(() => branches.filter(b => can(principal, "products.create", { branchId: b.id })
    && can(principal, "inventory.update", { branchId: b.id })
    && can(principal, "prices.create", { branchId: b.id })), [branches, principal]);
  const priceReadable = useMemo(() => branches.filter(b => can(principal, "prices.read", { branchId: b.id })), [branches, principal]);
  const stockReadable = useMemo(() => branches.filter(b => can(principal, "inventory.read", { branchId: b.id })), [branches, principal]);
  const stockReadableIds = useMemo(() => new Set(stockReadable.map(b => b.id)), [stockReadable]);
  const priceReadableIds = useMemo(() => new Set(priceReadable.map(b => b.id)), [priceReadable]);
  const branchNames = useMemo(() => new Map(branches.map(b => [b.id, b.name])), [branches]);

  async function load() {
    setLoading(true); setError("");
    if (!supabase) { setError("La conexión de PRI no está configurada."); setLoading(false); return; }
    if (!readable.length) { setProducts([]); setLoading(false); return; }
    const ids = readable.map(b => b.id);
    const rows: Product[] = [];
    let queryError: Error | null = null;
    for (let from = 0; from < 50000; from += 1000) {
      const result = await supabase.from("products")
        .select("id,supermarket_id,sku,barcode,name,brand,category,unit,is_active,created_at,updated_at")
        .in("supermarket_id", ids).order("name", { ascending: true }).range(from, from + 999);
      if (result.error) { queryError = result.error; break; }
      const batch = (result.data ?? []) as Omit<Product, "sale_price" | "cost_price" | "stock_quantity" | "minimum_stock">[];
      rows.push(...batch.map(p => ({ ...p, cost_price: null, sale_price: null, stock_quantity: null, minimum_stock: null })));
      if (batch.length < 1000) break;
    }
    if (queryError) { setError("No se pudo consultar el catálogo autorizado. Revisa tu conexión y permisos."); setProducts([]); setLoading(false); return; }
    const stockIds = stockReadable.map(b => b.id);
    const stockMap = new Map<string, { quantity: number; minimum: number }>();
    if (stockIds.length) {
      const stockResult = await supabase.from("inventory").select("product_id,supermarket_id,stock_quantity,minimum_stock").in("supermarket_id", stockIds).limit(50000);
      if (stockResult.error) { setError("No se pudieron consultar las existencias autorizadas. Revisa el permiso inventory.read."); setProducts([]); setLoading(false); return; }
      for (const row of stockResult.data ?? []) stockMap.set(String(row.supermarket_id) + ":" + String(row.product_id), { quantity: Number(row.stock_quantity), minimum: Number(row.minimum_stock) });
    }
    const priceIds = priceReadable.map(b => b.id);
    const latest = new Map<string, number>();
    const costs = new Map<string, number>();
    if (priceIds.length) {
      const [priceResult, costResult] = await Promise.all([
        supabase.from("price_history").select("product_id,supermarket_id,price,recorded_at")
          .in("supermarket_id", priceIds).order("recorded_at", { ascending: false }).limit(50000),
        supabase.from("products").select("id,supermarket_id,cost_price").in("supermarket_id", priceIds).limit(50000),
      ]);
      if (priceResult.error || costResult.error) {
        setError("No se pudieron consultar los precios autorizados. Revisa el permiso prices.read.");
        setProducts([]); setLoading(false); return;
      }
      for (const row of priceResult.data ?? []) {
        const key = String(row.supermarket_id) + ":" + String(row.product_id);
        if (!latest.has(key)) latest.set(key, Number(row.price));
      }
      for (const row of costResult.data ?? []) costs.set(String(row.supermarket_id) + ":" + String(row.id), Number(row.cost_price));
    }
    setProducts(rows.map(p => ({ ...p,
      cost_price: costs.get(p.supermarket_id + ":" + p.id) ?? null,
      sale_price: latest.get(p.supermarket_id + ":" + p.id) ?? null,
      stock_quantity: stockMap.get(p.supermarket_id + ":" + p.id)?.quantity ?? null,
      minimum_stock: stockMap.get(p.supermarket_id + ":" + p.id)?.minimum ?? null,
    })));
    setLoading(false);
  }

  useEffect(() => { void load(); }, [readable, priceReadable, stockReadable]);
  useEffect(() => {
    if (!writable.some(b => String(b.id) === branchId)) setBranchId(String(writable[0]?.id ?? ""));
  }, [writable, branchId]);

  const filtered = useMemo(() => {
    const needle = search.trim().toLocaleLowerCase();
    return products.filter(p => (!activeOnly || p.is_active) && (!needle || [p.name,p.sku,p.barcode,p.brand,p.category].some(v => String(v ?? "").toLocaleLowerCase().includes(needle))));
  }, [products, search, activeOnly]);
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const visible = filtered.slice(page * pageSize, (page + 1) * pageSize);

  async function createProduct(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setNotice("");
    const targetBranch = Number(branchId);
    const cost = costPrice.trim() ? Number(costPrice) : null;
    const sale = Number(salePrice);
    const stock = Number(initialStock);
    const minimum = Number(minimumStock);
    if (!targetBranch || !writable.some(b => b.id === targetBranch)) { setError("Selecciona una sucursal autorizada para crear productos."); return; }
    if (!name.trim() || !salePrice.trim() || !Number.isFinite(sale) || sale < 0) { setError("El nombre y un precio de venta válido son obligatorios."); return; }
    if ((cost != null && (!Number.isFinite(cost) || cost < 0)) || !Number.isFinite(stock) || stock < 0 || !Number.isFinite(minimum) || minimum < 0) { setError("Verifica costo, existencias y stock mínimo. No se permiten valores negativos."); return; }
    if (!supabase || saving) return;
    setSaving(true);
    const { error: rpcError } = await supabase.rpc("pri_create_product_with_opening_stock", {
      p_supermarket_id: targetBranch, p_sku: sku.trim() || null, p_barcode: barcode.trim() || null,
      p_name: name.trim(), p_brand: brand.trim() || null, p_category: category.trim() || null,
      p_unit: unit.trim() || "unidad", p_cost_price: cost, p_sale_price: sale,
      p_initial_stock: stock, p_minimum_stock: minimum,
    });
    if (rpcError) {
      setError(rpcError.message.includes("permission") || rpcError.code === "42501"
        ? "Tu rol no tiene todos los permisos necesarios para crear el producto, registrar existencias y fijar el precio."
        : "No se pudo guardar el producto. Verifica que el SKU o código de barras no esté duplicado y vuelve a intentarlo.");
      setSaving(false); return;
    }
    setNotice("Producto creado. Se registraron el precio y el saldo inicial de inventario.");
    setSku(""); setBarcode(""); setName(""); setBrand(""); setCategory(""); setUnit("unidad");
    setCostPrice(""); setSalePrice(""); setInitialStock("0"); setMinimumStock("0"); setShowCreate(false);
    await load(); setSaving(false);
  }

  return <section className="content products-page">
    <div className="welcome-row"><div><div className="eyebrow">CATÁLOGO · DATOS DE TU ORGANIZACIÓN</div><h1>Productos e inventario</h1><p>Administra el catálogo, precios y existencias de las sucursales autorizadas.</p></div><div className="date-chip"><Package size={16}/> {filtered.length.toLocaleString("es-PA")} registros</div></div>
    <div className="security-strip"><Package size={17}/><span>Consulta autenticada</span><b>·</b><span>Alcance por sucursal</span><b>·</b><span>RLS de Supabase</span></div>
    <section className="panel" style={{padding:"18px",marginBottom:"16px"}}>
      <div className="admin-form-heading"><div><h2><ScanLine size={18} style={{display:"inline",verticalAlign:"middle",marginRight:8}}/>Escanear código de barras</h2><p>Compatible con cámara del móvil y lectores USB/Bluetooth que escriben como teclado. La lectura solo busca el producto; no modifica existencias ni registra ventas.</p></div></div>
      <div className="products-controls">
        <label className="products-search"><ScanLine size={17}/><input value={scanInput} onChange={e=>setScanInput(e.target.value)} onKeyDown={e=>{if(e.key==="Enter"){e.preventDefault();resolveScannedBarcode(scanInput);}}} placeholder="Escanea aquí o escribe el código y presiona Enter" autoComplete="off"/></label>
        <button type="button" className="outline-btn" onClick={()=>{setScannerError("");setCameraOpen(v=>!v);}}><Camera size={16}/>{cameraOpen ? "Cerrar cámara" : "Usar cámara"}</button>
      </div>
      {cameraOpen && <div style={{maxWidth:480,marginTop:12}}><video ref={videoRef} playsInline muted style={{width:"100%",borderRadius:12,background:"#080d16"}}/><p className="recovery-hint">Centra el código dentro del encuadre. La cámara se detendrá al leerlo.</p></div>}
      {scannerError && <div className="error-banner" role="alert"><AlertCircle size={16}/>{scannerError}</div>}
    </section>
    {writable.length > 0 && <div className="products-controls"><button className="admin-primary-action" onClick={()=>{setShowCreate(v=>!v);setError("");setNotice("");}}><Plus size={16}/>{showCreate ? "Cerrar formulario" : "Agregar producto"}</button></div>}
    {error && <div className="error-banner"><AlertCircle size={16}/>{error}</div>}
    {notice && <div className="success-banner"><ShieldCheck size={16}/>{notice}</div>}
    {showCreate && <form className="admin-create-form" onSubmit={createProduct}>
      <div className="admin-form-heading"><div><h2>Nuevo producto</h2><p>El alta registra el producto, su precio vigente y el saldo inicial en una sola operación.</p></div><button type="button" className="admin-secondary-action" onClick={()=>setShowCreate(false)}><X size={15}/> Cerrar</button></div>
      <div className="admin-form-grid">
        <label>Sucursal<select required value={branchId} onChange={e=>setBranchId(e.target.value)}>{writable.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
        <label>Nombre del producto<input required maxLength={180} value={name} onChange={e=>setName(e.target.value)} placeholder="Ej. Leche entera 1 L"/></label>
        <label>SKU<input maxLength={80} value={sku} onChange={e=>setSku(e.target.value)} placeholder="Código interno"/></label>
        <label>Código de barras<input maxLength={80} value={barcode} onChange={e=>setBarcode(e.target.value)} placeholder="EAN / UPC"/></label>
        <label>Marca<input maxLength={120} value={brand} onChange={e=>setBrand(e.target.value)} placeholder="Marca"/></label>
        <label>Categoría<input maxLength={120} value={category} onChange={e=>setCategory(e.target.value)} placeholder="Ej. Lácteos"/></label>
        <label>Unidad de medida<input required maxLength={30} value={unit} onChange={e=>setUnit(e.target.value)} placeholder="unidad, kg, L, caja…"/></label>
        <label>Costo unitario (USD)<input type="number" min="0" step="0.0001" value={costPrice} onChange={e=>setCostPrice(e.target.value)} placeholder="0.00"/></label>
        <label>Precio de venta (USD)<input required type="number" min="0" step="0.01" value={salePrice} onChange={e=>setSalePrice(e.target.value)} placeholder="0.00"/></label>
        <label>Existencia inicial<input required type="number" min="0" step="0.001" value={initialStock} onChange={e=>setInitialStock(e.target.value)}/></label>
        <label>Stock mínimo<input required type="number" min="0" step="0.001" value={minimumStock} onChange={e=>setMinimumStock(e.target.value)}/></label>
      </div>
      <button className="admin-primary-action" disabled={saving}>{saving ? "Guardando producto…" : "Guardar producto e inventario"}</button>
    </form>}
    {!loading && !error && readable.length === 0 && <div className="panel empty-products"><b>Sin permiso de consulta</b><p>Tu cuenta no tiene products.read en las sucursales seleccionadas.</p></div>}
    <div className="products-controls"><label className="products-search"><Search size={17}/><input value={search} onChange={e=>{setSearch(e.target.value);setPage(0);}} placeholder="Buscar nombre, SKU, código de barras o marca"/></label><label className="products-active"><input type="checkbox" checked={activeOnly} onChange={e=>{setActiveOnly(e.target.checked);setPage(0);}}/> Solo activos</label><button className="outline-btn" onClick={()=>void load()} disabled={loading}><RefreshCw size={15}/> Actualizar</button></div>
    {loading ? <div className="panel empty-products">Consultando catálogo autorizado…</div> : !error && readable.length > 0 && <div className="panel products-table-panel">
      <div className="products-table-wrap"><table className="products-table"><thead><tr><th>Producto</th><th>SKU</th><th>Código de barras</th><th>Marca</th><th>Categoría</th><th>Unidad</th>{priceReadable.length > 0 && <><th>Costo</th><th>Precio venta</th></>}{stockReadable.length > 0 && <><th>Existencia</th><th>Stock mínimo</th></>}<th>Sucursal</th><th>Estado</th></tr></thead><tbody>
      {visible.map(p=><tr key={p.id}><td><b>{p.name}</b></td><td>{p.sku || "—"}</td><td>{p.barcode || "—"}</td><td>{p.brand || "—"}</td><td>{p.category || "—"}</td><td>{p.unit || "—"}</td>{priceReadable.length > 0 && <><td>{priceReadableIds.has(p.supermarket_id) ? money(p.cost_price) : "—"}</td><td>{priceReadableIds.has(p.supermarket_id) ? money(p.sale_price) : "—"}</td></>}{stockReadable.length > 0 && <><td>{stockReadableIds.has(p.supermarket_id) && p.stock_quantity != null ? quantity(p.stock_quantity) : "—"}</td><td>{stockReadableIds.has(p.supermarket_id) && p.minimum_stock != null ? quantity(p.minimum_stock) : "—"}</td></>}<td>{branchNames.get(p.supermarket_id) ?? ("Sucursal #" + p.supermarket_id)}</td><td><span className={p.is_active ? "status-pill active" : "status-pill"}>{p.is_active ? "Activo" : "Inactivo"}</span></td></tr>)}
      </tbody></table></div>
      {!visible.length && <div className="empty-products">No hay productos que coincidan con tu búsqueda.</div>}
      <div className="products-pagination"><span>Mostrando {filtered.length ? page*pageSize+1 : 0}–{Math.min((page+1)*pageSize,filtered.length)} de {filtered.length.toLocaleString("es-PA")}</span><div><button className="outline-btn" disabled={page===0} onClick={()=>setPage(p=>p-1)}>Anterior</button><span>Página {page+1} de {pageCount}</span><button className="outline-btn" disabled={page+1>=pageCount} onClick={()=>setPage(p=>p+1)}>Siguiente</button></div></div>
    </div>}
  </section>;
}
