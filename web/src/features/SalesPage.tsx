import { useEffect, useMemo, useState } from "react";
import type { KeyboardEvent } from "react";
import { AlertTriangle, Barcode, CheckCircle2, Minus, Plus, RefreshCw, Search, ShoppingCart, Trash2 } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type Props = { principal: Principal; branches: Branch[] };
type Product = {
  id: number; supermarket_id: number; sku: string | null; barcode: string | null;
  name: string; unit: string | null; is_active: boolean;
  stock_quantity: number; minimum_stock: number; sale_price: number | null;
};
type CartLine = { product: Product; quantity: number };
type SaleResult = { sale_id: number; duplicate: boolean; items_inserted: number; movements_inserted: number; total_amount: number };
type SaleHistoryRow = { id: number; supermarket_id: number; external_id: string; sold_at: string; total_amount: number; source: string };

function money(value: number) {
  return new Intl.NumberFormat("es-PA", { style: "currency", currency: "USD" }).format(value);
}
function qty(value: number) {
  return new Intl.NumberFormat("es-PA", { maximumFractionDigits: 3 }).format(value);
}
function newTicketId() {
  const token = typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);
  return "PRI-POS-" + token;
}

export function SalesPage({ principal, branches }: Props) {
  const writableBranches = useMemo(
    () => principal.is_super_admin ? [] : branches.filter(branch =>
      can(principal, "products.read", { branchId: branch.id })
      && can(principal, "sales.create", { branchId: branch.id })
      && can(principal, "inventory.update", { branchId: branch.id })
      && can(principal, "prices.read", { branchId: branch.id })
    ),
    [principal, branches],
  );
  const readableBranches = useMemo(
    () => principal.is_super_admin ? [] : branches.filter(branch => can(principal, "sales.read", { branchId: branch.id })),
    [principal, branches],
  );
  const [branchId, setBranchId] = useState<number>(writableBranches[0]?.id ?? 0);
  const [salesHistory, setSalesHistory] = useState<SaleHistoryRow[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const [products, setProducts] = useState<Product[]>([]);
  const [cart, setCart] = useState<CartLine[]>([]);
  const [search, setSearch] = useState("");
  const [barcode, setBarcode] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [lastSale, setLastSale] = useState<SaleResult | null>(null);
  const [ticketId, setTicketId] = useState(newTicketId);
  const [soldAt, setSoldAt] = useState(() => new Date().toISOString());

  async function load() {
    if (!supabase) { setError("La conexión de PRI no está configurada."); setLoading(false); return; }
    if (!branchId || !writableBranches.some(branch => branch.id === branchId)) {
      setProducts([]); setLoading(false); return;
    }
    setLoading(true); setError("");
    const [productResult, stockResult, priceResult] = await Promise.all([
      supabase.from("products")
        .select("id,supermarket_id,sku,barcode,name,unit,is_active")
        .eq("supermarket_id", branchId).eq("is_active", true).order("name").limit(5000),
      supabase.from("inventory")
        .select("product_id,stock_quantity,minimum_stock")
        .eq("supermarket_id", branchId).limit(10000),
      supabase.from("price_history")
        .select("id,product_id,price,recorded_at")
        .eq("supermarket_id", branchId).order("recorded_at", { ascending: false }).order("id", { ascending: false }).limit(20000),
    ]);
    const failure = productResult.error || stockResult.error || priceResult.error;
    if (failure) {
      setError("No se pudo cargar el catálogo, existencias o precios de esta sucursal. Verifica tus permisos.");
      setProducts([]); setLoading(false); return;
    }
    const stock = new Map((stockResult.data ?? []).map(row => [
      Number(row.product_id), { quantity: Number(row.stock_quantity), minimum: Number(row.minimum_stock) },
    ]));
    const prices = new Map<number, number>();
    for (const row of priceResult.data ?? []) {
      const id = Number(row.product_id);
      if (!prices.has(id)) prices.set(id, Number(row.price));
    }
    setProducts((productResult.data ?? []).map(row => {
      const balance = stock.get(Number(row.id));
      return {
        ...(row as Omit<Product, "stock_quantity" | "minimum_stock" | "sale_price">),
        stock_quantity: balance?.quantity ?? 0,
        minimum_stock: balance?.minimum ?? 0,
        sale_price: prices.get(Number(row.id)) ?? null,
      };
    }));
    setLoading(false);
  }

  useEffect(() => {
    if (!writableBranches.some(branch => branch.id === branchId)) setBranchId(writableBranches[0]?.id ?? 0);
  }, [writableBranches, branchId]);

  useEffect(() => { void load(); }, [branchId, writableBranches]);

  useEffect(() => {
    if (writableBranches.length > 0 || readableBranches.length === 0 || !supabase) return;
    let cancelled = false;
    async function loadSalesHistory() {
      setHistoryLoading(true);
      setHistoryError("");
      const result = await supabase!.from("sales")
        .select("id,supermarket_id,external_id,sold_at,total_amount,source")
        .in("supermarket_id", readableBranches.map(branch => branch.id))
        .order("sold_at", { ascending: false })
        .limit(500);
      if (cancelled) return;
      if (result.error) {
        setSalesHistory([]);
        setHistoryError("No se pudo consultar el historial de ventas autorizado.");
      } else {
        setSalesHistory((result.data ?? []) as SaleHistoryRow[]);
      }
      setHistoryLoading(false);
    }
    void loadSalesHistory();
    return () => { cancelled = true; };
  }, [writableBranches, readableBranches]);

  const filtered = useMemo(() => {
    const needle = search.trim().toLocaleLowerCase();
    return products.filter(product => product.stock_quantity > 0
      && product.sale_price != null
      && (!needle || [product.name, product.sku, product.barcode].some(value =>
        String(value ?? "").toLocaleLowerCase().includes(needle))));
  }, [products, search]);

  const total = cart.reduce((sum, line) => sum + line.quantity * (line.product.sale_price ?? 0), 0);
  const cartUnits = cart.reduce((sum, line) => sum + line.quantity, 0);

  function addProduct(product: Product) {
    setError(""); setNotice(""); setLastSale(null);
    if (product.stock_quantity <= 0 || product.sale_price == null) return;
    setCart(current => {
      const existing = current.find(line => line.product.id === product.id);
      if (!existing) return [...current, { product, quantity: 1 }];
      if (existing.quantity + 1 > product.stock_quantity) return current;
      return current.map(line => line.product.id === product.id
        ? { ...line, quantity: line.quantity + 1 } : line);
    });
  }

  function resolveBarcode(value: string) {
    const code = value.trim();
    if (!code) return;
    const match = products.find(product =>
      String(product.barcode ?? "").trim().toLowerCase() === code.toLowerCase()
      || String(product.sku ?? "").trim().toLowerCase() === code.toLowerCase());
    setBarcode("");
    if (!match) { setError("No encontramos ese código en la sucursal seleccionada."); return; }
    if (match.stock_quantity <= 0) { setError("Este producto no tiene existencias disponibles."); return; }
    if (match.sale_price == null) { setError("El producto no tiene un precio vigente registrado."); return; }
    addProduct(match);
  }

  function updateQuantity(productId: number, next: number) {
    setCart(current => current.flatMap(line => {
      if (line.product.id !== productId) return [line];
      if (next <= 0) return [];
      if (next > line.product.stock_quantity) {
        setError("La cantidad supera las existencias disponibles de " + line.product.name + ".");
        return [line];
      }
      return [{ ...line, quantity: next }];
    }));
  }

  function onBarcodeKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter") { event.preventDefault(); resolveBarcode(barcode); }
  }

  async function confirmSale() {
    if (!supabase || saving || !cart.length || !branchId) return;
    setSaving(true); setError(""); setNotice(""); setLastSale(null);
    const payload = cart.map(line => ({
      product_id: line.product.id,
      quantity: line.quantity,
      unit_price: line.product.sale_price,
      discount: 0,
    }));
    const { data, error: rpcError } = await supabase.rpc("pri_post_sale_with_inventory", {
      p_supermarket_id: branchId,
      p_external_id: ticketId,
      p_sold_at: soldAt,
      p_source: "pri_web_pos",
      p_items: payload,
    });
    if (rpcError) {
      setError(rpcError.code === "23514"
        ? "No hay existencias suficientes para completar la venta. Actualiza el inventario y revisa el carrito."
        : rpcError.code === "42501"
          ? "Tu rol no tiene autorización para vender y descontar inventario en esta sucursal."
          : "No se pudo confirmar la venta. El inventario no debe considerarse actualizado; revisa el carrito e inténtalo nuevamente.");
      setSaving(false); return;
    }
    const result = data as SaleResult;
    setLastSale(result);
    setNotice(result.duplicate
      ? "Esta venta ya estaba registrada. PRI verificó que su descuento de inventario ya existe."
      : "Venta #" + result.sale_id + " confirmada. Se registraron " + result.movements_inserted + " movimientos de inventario.");
    setCart([]); setTicketId(newTicketId()); setSoldAt(new Date().toISOString());
    await load();
    setSaving(false);
  }

  return <section className="content sales-page">
    <div className="welcome-row">
      <div><div className="eyebrow">OPERACIONES · PUNTO DE VENTA</div><h1>Punto de venta</h1><p>Registra ventas de esta sucursal y descuenta existencias mediante el motor central de inventario.</p></div>
      <div className="date-chip"><ShoppingCart size={15}/> {cartUnits} unidades en carrito</div>
    </div>
    <div className="security-strip"><CheckCircle2 size={16}/><span>Sesión autenticada</span><b>·</b><span>Permisos sales.create + inventory.update</span><b>·</b><span>Descuento transaccional</span></div>
    {writableBranches.length === 0 ? readableBranches.length > 0 ? <section className="panel sales-history-panel">
      <div className="panel-head"><div><h2>Historial de ventas</h2><p>Consulta de solo lectura en las sucursales autorizadas.</p></div><span className="panel-tag">{salesHistory.length} registros</span></div>
      {historyError && <div className="error-banner" role="alert">{historyError}</div>}
      {historyLoading ? <div className="empty-products">Consultando ventas autorizadas…</div> : <div className="products-table-wrap"><table className="products-table"><thead><tr><th>Ticket</th><th>Fecha</th><th>Sucursal</th><th>Origen</th><th>Total</th></tr></thead><tbody>
        {salesHistory.map(sale => <tr key={sale.id}><td><b>{sale.external_id}</b></td><td>{new Date(sale.sold_at).toLocaleString("es-PA")}</td><td>{branches.find(branch => branch.id === sale.supermarket_id)?.name ?? ("Sucursal #" + sale.supermarket_id)}</td><td>{sale.source || "—"}</td><td>{money(Number(sale.total_amount))}</td></tr>)}
      </tbody></table>{!salesHistory.length && <div className="empty-products">Todavía no hay ventas registradas en tu alcance.</div>}</div>}
    </section> : <section className="panel sales-empty">
      <AlertTriangle size={22}/><h2>Ventas no disponibles</h2>
      <p>Tu cuenta no tiene sales.read en las sucursales asignadas. Super Admin no recibe acceso comercial implícito.</p>
    </section> : <>
      <div className="sales-toolbar">
        <label>Sucursal<select value={branchId} onChange={event => { setBranchId(Number(event.target.value)); setCart([]); setLastSale(null); setTicketId(newTicketId()); setSoldAt(new Date().toISOString()); }}>
          {writableBranches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
        </select></label>
        <span>Ticket: <b>{ticketId.slice(0, 20)}…</b></span>
        <button className="outline-btn" type="button" onClick={() => void load()} disabled={loading}><RefreshCw size={15}/> Actualizar catálogo</button>
      </div>
      {error && <div className="error-banner" role="alert"><AlertTriangle size={16}/>{error}</div>}
      {notice && <div className="success-banner" role="status"><CheckCircle2 size={16}/>{notice}</div>}
      <div className="sales-layout">
        <section className="panel sales-catalog">
          <div className="panel-head"><div><h3>Catálogo de venta</h3><p>Solo productos con precio y existencias disponibles.</p></div></div>
          <label className="products-search sales-barcode"><Barcode size={18}/><input value={barcode} onChange={event => setBarcode(event.target.value)} onKeyDown={onBarcodeKeyDown} placeholder="Escanea código de barras y presiona Enter" autoComplete="off"/></label>
          <label className="products-search"><Search size={17}/><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Buscar producto, SKU o código"/></label>
          {loading ? <div className="empty-products">Cargando catálogo de la sucursal…</div> : <div className="sales-product-list">
            {filtered.map(product => <article className="sales-product" key={product.id}>
              <div><b>{product.name}</b><small>{product.sku || product.barcode || "Sin SKU"} · {qty(product.stock_quantity)} {product.unit || "unid."} disponibles</small></div>
              <div className="sales-product-action"><strong>{money(product.sale_price ?? 0)}</strong><button type="button" className="outline-btn" onClick={() => addProduct(product)}><Plus size={15}/> Agregar</button></div>
            </article>)}
            {!filtered.length && <div className="empty-products">No hay productos disponibles con precio vigente para esta sucursal.</div>}
          </div>}
        </section>
        <section className="panel sales-cart">
          <div className="panel-head"><div><h3>Venta actual</h3><p>Revisa cantidades antes de confirmar.</p></div><span className="panel-tag">{cart.length} productos</span></div>
          <div className="sales-cart-lines">
            {cart.map(line => <article className="sales-cart-line" key={line.product.id}>
              <div className="sales-cart-name"><b>{line.product.name}</b><small>{money(line.product.sale_price ?? 0)} c/u · stock {qty(line.product.stock_quantity)}</small></div>
              <div className="sales-quantity"><button type="button" aria-label="Restar" onClick={() => updateQuantity(line.product.id, line.quantity - 1)}><Minus size={13}/></button><span>{qty(line.quantity)}</span><button type="button" aria-label="Sumar" disabled={line.quantity >= line.product.stock_quantity} onClick={() => updateQuantity(line.product.id, line.quantity + 1)}><Plus size={13}/></button></div>
              <strong>{money(line.quantity * (line.product.sale_price ?? 0))}</strong>
              <button type="button" className="sales-remove" aria-label="Quitar producto" onClick={() => updateQuantity(line.product.id, 0)}><Trash2 size={15}/></button>
            </article>)}
            {!cart.length && <div className="empty-products">Escanea o agrega productos para comenzar.</div>}
          </div>
          <div className="sales-total"><span>Total</span><strong>{money(total)}</strong></div>
          <button type="button" className="admin-primary-action sales-confirm" disabled={!cart.length || saving || loading} onClick={() => void confirmSale()}>
            {saving ? "Confirmando venta…" : "Confirmar venta y descontar inventario"}
          </button>
          <p className="sales-footnote">La venta y todos sus movimientos se guardan juntos. Si falta stock, la operación completa se rechaza.</p>
          {lastSale && <div className="sales-receipt"><CheckCircle2 size={16}/><span>Ticket #{lastSale.sale_id} · {money(Number(lastSale.total_amount))}</span></div>}
        </section>
      </div>
    </>}
  </section>;
}
