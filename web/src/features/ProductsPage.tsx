import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { Search, RefreshCw, Package, AlertCircle, Plus, X, ShieldCheck, Boxes, Warehouse } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import { formatNumericInput, normalizeNumericInput } from "../lib/numericInput";
import type { Branch, Principal } from "../lib/workspace";
import { InventoryOperations } from "./InventoryOperations";

type Product = {
  id: number; supermarket_id: number; sku: string | null; barcode: string | null;
  name: string; brand: string | null; category: string | null; unit: string | null;
  cost_price: number | null; sale_price: number | null;
  stock_quantity: number | null; minimum_stock: number | null;
  is_active: boolean; created_at: string; updated_at: string;
};

const money = (value: number | null) => value == null
  ? "—" : new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value);
const quantity = (value: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 }).format(value);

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
  const [activeTab, setActiveTab] = useState<"products" | "inventory">("products");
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
  const pageSize = 50;
  const readable = useMemo(() => branches.filter(b => can(principal, "products.read", { branchId: b.id })), [branches, principal]);
  const writable = useMemo(() => branches.filter(b => can(principal, "products.create", { branchId: b.id })
    && can(principal, "inventory.update", { branchId: b.id })
    && can(principal, "prices.create", { branchId: b.id })), [branches, principal]);
  const priceReadable = useMemo(() => branches.filter(b => can(principal, "prices.read", { branchId: b.id })), [branches, principal]);
  const stockReadable = useMemo(() => branches.filter(b => can(principal, "inventory.read", { branchId: b.id })), [branches, principal]);
  const tabReadable = activeTab === "products" ? readable.length > 0 : stockReadable.length > 0;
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
    return products.filter(p => (!activeOnly || p.is_active) && (activeTab === "products" || stockReadableIds.has(p.supermarket_id)) && (!needle || [p.name,p.sku,p.barcode,p.brand,p.category].some(v => String(v ?? "").toLocaleLowerCase().includes(needle))));
  }, [products, search, activeOnly, activeTab, stockReadableIds]);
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
    <div className="welcome-row"><div><div className="eyebrow">OPERACIONES · RETAIL CORE</div><h1>Catálogo e Inventario</h1><p>Un catálogo maestro conectado a las existencias de cada sucursal.</p></div><div className="date-chip"><Boxes size={16}/> {filtered.length.toLocaleString("es-PA")} registros</div></div>
    <div className="security-strip"><ShieldCheck size={17}/><span>Consulta autenticada</span><b>·</b><span>Catálogo compartido</span><b>·</b><span>Alcance por sucursal</span><b>·</b><span>RLS de Supabase</span></div>
    <div className="catalog-tabs" role="tablist" aria-label="Catálogo e inventario">
      <button type="button" role="tab" aria-selected={activeTab === "products"} className={activeTab === "products" ? "active" : ""} onClick={()=>{setActiveTab("products");setShowCreate(false);setPage(0);}}><Package size={17}/> Productos <small>Catálogo maestro</small></button>
      <button type="button" role="tab" aria-selected={activeTab === "inventory"} className={activeTab === "inventory" ? "active" : ""} onClick={()=>{setActiveTab("inventory");setShowCreate(false);setPage(0);}}><Warehouse size={17}/> Inventario <small>Existencias por sucursal</small></button>
    </div>
    {!tabReadable && <div className="panel empty-products"><b>Sin permiso de consulta</b><p>{activeTab === "products" ? "Tu cuenta no tiene products.read en las sucursales seleccionadas." : "Tu cuenta no tiene inventory.read en las sucursales seleccionadas."}</p></div>}
    {activeTab === "products" && writable.length > 0 && <div className="products-controls"><button className="admin-primary-action" onClick={()=>{setShowCreate(v=>!v);setError("");setNotice("");}}><Plus size={16}/>{showCreate ? "Cerrar formulario" : "Agregar producto"}</button></div>}
    {error && <div className="error-banner"><AlertCircle size={16}/>{error}</div>}
    {notice && <div className="success-banner"><ShieldCheck size={16}/>{notice}</div>}
    {activeTab === "products" && showCreate && <form className="admin-create-form" onSubmit={createProduct}>
      <div className="admin-form-heading"><div><h2>Nuevo producto</h2><p>El alta registra el producto, su precio vigente y el saldo inicial en una sola operación.</p></div><button type="button" className="admin-secondary-action" onClick={()=>setShowCreate(false)}><X size={15}/> Cerrar</button></div>
      <div className="admin-form-grid">
        <label>Sucursal<select required value={branchId} onChange={e=>setBranchId(e.target.value)}>{writable.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
        <label>Nombre del producto<input required maxLength={180} value={name} onChange={e=>setName(e.target.value)} placeholder="Ej. Leche entera 1 L"/></label>
        <label>SKU<input maxLength={80} value={sku} onChange={e=>setSku(e.target.value)} placeholder="Código interno"/></label>
        <label>Código de barras<input maxLength={80} value={barcode} onChange={e=>setBarcode(e.target.value)} placeholder="EAN / UPC"/></label>
        <label>Marca<input maxLength={120} value={brand} onChange={e=>setBrand(e.target.value)} placeholder="Marca"/></label>
        <label>Categoría<input maxLength={120} value={category} onChange={e=>setCategory(e.target.value)} placeholder="Ej. Lácteos"/></label>
        <label>Unidad de medida<input required maxLength={30} value={unit} onChange={e=>setUnit(e.target.value)} placeholder="unidad, kg, L, caja…"/></label>
        <label>Costo unitario (USD)<input type="text" inputMode="decimal" value={formatNumericInput(costPrice)} onChange={e=>setCostPrice(normalizeNumericInput(e.target.value))} placeholder="0.00"/></label>
        <label>Precio de venta (USD)<input required type="text" inputMode="decimal" value={formatNumericInput(salePrice)} onChange={e=>setSalePrice(normalizeNumericInput(e.target.value))} placeholder="0.00"/></label>
        <label>Existencia inicial<input required type="text" inputMode="decimal" value={formatNumericInput(initialStock)} onChange={e=>setInitialStock(normalizeNumericInput(e.target.value))}/></label>
        <label>Stock mínimo<input required type="text" inputMode="decimal" value={formatNumericInput(minimumStock)} onChange={e=>setMinimumStock(normalizeNumericInput(e.target.value))}/></label>
      </div>
      <button className="admin-primary-action" disabled={saving}>{saving ? "Guardando producto…" : "Guardar producto e inventario"}</button>
    </form>}
    
    {activeTab === "inventory" && tabReadable && <InventoryOperations principal={principal} branches={stockReadable} products={products.filter(p => stockReadableIds.has(p.supermarket_id))} onRefresh={load} />}
    {tabReadable && <div className="products-controls"><label className="products-search"><Search size={17}/><input value={search} onChange={e=>{setSearch(e.target.value);setPage(0);}} placeholder={activeTab === "products" ? "Buscar producto, SKU, código de barras o marca" : "Buscar existencia por producto, SKU o código de barras"}/></label><label className="products-active"><input type="checkbox" checked={activeOnly} onChange={e=>{setActiveOnly(e.target.checked);setPage(0);}}/> Solo activos</label><button className="outline-btn" onClick={()=>void load()} disabled={loading}><RefreshCw size={15}/> Actualizar</button></div>}
    {loading ? <div className="panel empty-products">Consultando catálogo autorizado…</div> : !error && tabReadable && <div className="panel products-table-panel">
      <div className="products-table-wrap"><table className="products-table"><thead><tr><th>Producto</th><th>SKU</th><th>Código de barras</th>{activeTab === "products" && <><th>Marca</th><th>Categoría</th><th>Unidad</th>{priceReadable.length > 0 && <><th>Costo</th><th>Precio venta</th></>}</>}{activeTab === "inventory" && <>{stockReadable.length > 0 && <><th>Existencia</th><th>Stock mínimo</th></>}</>}{activeTab === "products" && stockReadable.length > 0 && <><th>Existencia</th><th>Stock mínimo</th></>}<th>Sucursal</th><th>Estado</th></tr></thead><tbody>
      {visible.map(p=><tr key={p.id}><td><b>{p.name}</b></td><td>{p.sku || "—"}</td><td>{p.barcode || "—"}</td>{activeTab === "products" && <><td>{p.brand || "—"}</td><td>{p.category || "—"}</td><td>{p.unit || "—"}</td>{priceReadable.length > 0 && <><td>{priceReadableIds.has(p.supermarket_id) ? money(p.cost_price) : "—"}</td><td>{priceReadableIds.has(p.supermarket_id) ? money(p.sale_price) : "—"}</td></>}</>}{stockReadable.length > 0 && (activeTab === "inventory" || activeTab === "products") && <><td>{stockReadableIds.has(p.supermarket_id) && p.stock_quantity != null ? quantity(p.stock_quantity) : "—"}</td><td>{stockReadableIds.has(p.supermarket_id) && p.minimum_stock != null ? quantity(p.minimum_stock) : "—"}</td></>}<td>{branchNames.get(p.supermarket_id) ?? ("Sucursal #" + p.supermarket_id)}</td><td><span className={p.is_active ? "status-pill active" : "status-pill"}>{p.is_active ? "Activo" : "Inactivo"}</span></td></tr>)}
      </tbody></table></div>
      {!visible.length && <div className="empty-products">No hay productos que coincidan con tu búsqueda.</div>}
      <div className="products-pagination"><span>Mostrando {filtered.length ? page*pageSize+1 : 0}–{Math.min((page+1)*pageSize,filtered.length)} de {filtered.length.toLocaleString("es-PA")}</span><div><button className="outline-btn" disabled={page===0} onClick={()=>setPage(p=>p-1)}>Anterior</button><span>Página {page+1} de {pageCount}</span><button className="outline-btn" disabled={page+1>=pageCount} onClick={()=>setPage(p=>p+1)}>Siguiente</button></div></div>
    </div>}
  </section>;
}
