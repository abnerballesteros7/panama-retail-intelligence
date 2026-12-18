import { useEffect, useMemo, useState } from "react";
import { Barcode, Minus, PackageSearch, Plus, RefreshCw, ShoppingCart, Store, Trash2 } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type Product = { id: number; sku: string | null; name: string; unit: string | null; price: number; stock: number };
type CartLine = { product: Product; quantity: number };

const money = (value: number) => new Intl.NumberFormat("es-PA", { style: "currency", currency: "USD" }).format(value);
const qty = (value: number) => new Intl.NumberFormat("es-PA", { maximumFractionDigits: 3 }).format(value);

export function SalesPage({ principal, branches, selectedBranchId }: {
  principal: Principal; branches: Branch[]; selectedBranchId: number | "all";
}) {
  const [branchId, setBranchId] = useState<number | "">(selectedBranchId === "all" ? "" : selectedBranchId);
  const [products, setProducts] = useState<Product[]>([]);
  const [cart, setCart] = useState<CartLine[]>([]);
  const [search, setSearch] = useState("");
  const [ticketId, setTicketId] = useState(() => `PRI-${Date.now()}`);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (selectedBranchId !== "all") {
      setBranchId(selectedBranchId);
      setCart([]);
    }
  }, [selectedBranchId]);

  const branch = branches.find(item => item.id === branchId);
  const canCreate = !!branch && can(principal, "sales.create", { branchId: branch.id })
    && can(principal, "inventory.sale_post", { branchId: branch.id });
  const total = useMemo(() => cart.reduce((sum, line) => sum + line.product.price * line.quantity, 0), [cart]);
  const filtered = useMemo(() => {
    const term = search.trim().toLocaleLowerCase();
    return products.filter(product => !term || [product.name, product.sku ?? ""].some(value => value.toLocaleLowerCase().includes(term)));
  }, [products, search]);

  async function loadProducts(targetBranchId: number) {
    if (!supabase) { setError("La conexión de PRI no está configurada."); return; }
    setLoading(true); setError(""); setNotice("");
    try {
      const [productResult, stockResult, priceResult] = await Promise.all([
        supabase.from("products").select("id,sku,name,unit,is_active").eq("supermarket_id", targetBranchId).eq("is_active", true).order("name").limit(2000),
        supabase.from("inventory").select("product_id,stock_quantity").eq("supermarket_id", targetBranchId).limit(5000),
        supabase.from("price_history").select("product_id,price,recorded_at,id").eq("supermarket_id", targetBranchId).order("recorded_at", { ascending: false }).order("id", { ascending: false }).limit(10000),
      ]);
      if (productResult.error) throw productResult.error;
      if (stockResult.error) throw stockResult.error;
      if (priceResult.error) throw priceResult.error;
      const stock = new Map<number, number>();
      for (const row of stockResult.data ?? []) if (!stock.has(row.product_id)) stock.set(row.product_id, Number(row.stock_quantity ?? 0));
      const prices = new Map<number, number>();
      for (const row of priceResult.data ?? []) if (!prices.has(row.product_id)) prices.set(row.product_id, Number(row.price));
      setProducts((productResult.data ?? []).flatMap(row => {
        const price = prices.get(row.id);
        if (price == null || !Number.isFinite(price) || price <= 0) return [];
        return [{ id: row.id, sku: row.sku, name: row.name, unit: row.unit, price, stock: stock.get(row.id) ?? 0 }];
      }));
      setCart([]);
    } catch {
      setError("No se pudo cargar el catálogo, existencias y precios autorizados de esta sucursal.");
      setProducts([]);
    } finally { setLoading(false); }
  }

  function add(product: Product) {
    if (!canCreate || product.stock <= 0) return;
    setCart(current => {
      const found = current.find(line => line.product.id === product.id);
      if (found) return current.map(line => line.product.id === product.id
        ? { ...line, quantity: Math.min(line.quantity + 1, product.stock) } : line);
      return [...current, { product, quantity: 1 }];
    });
  }
  function changeQuantity(productId: number, next: number) {
    setCart(current => current.flatMap(line => {
      if (line.product.id !== productId) return [line];
      if (next <= 0) return [];
      return [{ ...line, quantity: Math.min(Number(next.toFixed(3)), line.product.stock) }];
    }));
  }

  async function postSale() {
    if (!supabase || !branch || !canCreate || !cart.length || saving) return;
    if (!ticketId.trim()) { setError("Indica un identificador único para el ticket."); return; }
    setSaving(true); setError(""); setNotice("");
    try {
      const { data, error: rpcError } = await supabase.rpc("pri_post_sale_with_inventory", {
        p_supermarket_id: branch.id,
        p_external_id: ticketId.trim(),
        p_sold_at: new Date().toISOString(),
        p_source: "pri_web_pos",
        p_items: cart.map(line => ({
          product_id: line.product.id,
          quantity: line.quantity,
          unit_price: line.product.price,
          discount: 0,
        })),
      });
      if (rpcError) throw rpcError;
      const result = (Array.isArray(data) ? data[0] : data) as { sale_id?: number; duplicate?: boolean; total_amount?: number } | null;
      if (!result || typeof result.sale_id !== "number") throw new Error("Respuesta de confirmación no válida.");
      setNotice(result.duplicate
        ? `El ticket #${result.sale_id} ya estaba registrado. No se descontó inventario nuevamente.`
        : `Venta #${result.sale_id} confirmada por ${money(Number(result.total_amount ?? total))}. Inventario actualizado en la misma transacción.`);
      setCart([]);
      setTicketId(`PRI-${Date.now()}`);
      await loadProducts(branch.id);
    } catch (err) {
      const message = err instanceof Error ? err.message : "";
      setError(message.toLowerCase().includes("function") || message.toLowerCase().includes("schema cache")
        ? "El servicio POS aún no está disponible en esta base de datos. Se requiere aplicar y validar la migración POS antes de operar."
        : "No se pudo confirmar la respuesta del servidor. El ticket podría haberse registrado; conserva este identificador y vuelve a intentar para que PRI compruebe si ya existe sin descontar inventario dos veces.");
    } finally { setSaving(false); }
  }

  return <div className="content pos-page">
    <div className="welcome-row"><div><div className="eyebrow">OPERACIONES</div><h1>Punto de venta</h1><p>Registra tickets y descuenta existencias de forma atómica por sucursal.</p></div></div>
    <section className="pos-terminal">
      <div className="panel-head pos-terminal__header"><div><h3>Terminal de venta</h3><p>Selecciona una sucursal para cargar su catálogo y precios vigentes.</p></div>
        <button className="outline-btn" type="button" onClick={() => branchId && void loadProducts(branchId)} disabled={!branchId || loading}><RefreshCw size={15}/> Actualizar catálogo</button>
      </div>
      <div className="pos-form-grid pos-terminal__fields">
        <label className="pos-field"><span>Sucursal</span><select value={branchId} onChange={event => { const value = Number(event.target.value); setBranchId(value || ""); setProducts([]); setCart([]); setNotice(""); setError(""); if (value) void loadProducts(value); }}><option value="">Selecciona una sucursal</option>{branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <label className="pos-field pos-ticket-id-field"><span><Barcode size={15}/> Identificador del ticket</span><input className="pos-ticket-id-input" value={ticketId} maxLength={160} onChange={event => setTicketId(event.target.value)} spellCheck={false} /></label>
      </div>
      {branch && !canCreate && <p className="muted">Tu rol tiene acceso de consulta, pero no cuenta con los permisos simultáneos sales.create e inventory.sale_post para confirmar ventas.</p>}
    </section>
    {error && <div className="notice pos-error">{error}</div>}
    {notice && <div className="notice pos-success">{notice}</div>}
    <div className="pos-workspace">
      <section className="pos-catalog">
        <div className="panel-head"><div><h3>Catálogo disponible</h3><p>Solo productos con precio vigente.</p></div><span>{products.length} productos</span></div>
        <input aria-label="Buscar producto" placeholder="Buscar por nombre o SKU…" value={search} onChange={event => setSearch(event.target.value)} />
        {!branchId ? <div className="pos-empty-state"><span className="pos-empty-state__icon"><Store size={24}/></span><div><strong>Elige dónde vas a vender</strong><p>Selecciona una sucursal en la terminal para consultar sus productos, precios y existencias.</p></div></div> : loading ? <div className="pos-empty-state"><span className="pos-empty-state__icon"><PackageSearch size={24}/></span><div><strong>Preparando catálogo</strong><p>PRI está consultando los precios y existencias de la sucursal.</p></div></div> : <div className="pos-table-wrap"><table><thead><tr><th>Producto</th><th>Precio</th><th>Stock</th><th></th></tr></thead><tbody>
          {filtered.map(product => <tr key={product.id}><td><b>{product.name}</b><small>{product.sku || "Sin SKU"}</small></td><td>{money(product.price)}</td><td>{qty(product.stock)} {product.unit || ""}</td><td><button className="icon-btn" aria-label={`Agregar ${product.name}`} disabled={!canCreate || product.stock <= 0} onClick={() => add(product)}><Plus size={17}/></button></td></tr>)}
          {!filtered.length && <tr><td colSpan={4}><div className="pos-empty-inline"><PackageSearch size={19}/><span>{products.length ? "No hay coincidencias. Prueba con otro nombre o SKU." : "Esta sucursal todavía no tiene productos con precio vigente."}</span></div></td></tr>}
        </tbody></table></div>}
      </section>
      <section className="pos-ticket">
        <div className="panel-head pos-ticket__header"><div><h3><ShoppingCart size={17}/> Ticket actual</h3><p>{cart.length} líneas · {branch?.name ?? "Sin sucursal"}</p></div></div>
        {!cart.length ? <div className="pos-ticket-empty"><span><ShoppingCart size={23}/></span><strong>Tu ticket está listo</strong><p>Los productos que agregues al catálogo aparecerán aquí.</p></div> : <div className="table-wrap"><table><thead><tr><th>Producto</th><th>Cantidad</th><th>Importe</th><th></th></tr></thead><tbody>
          {cart.map(line => <tr key={line.product.id}><td>{line.product.name}<small>{money(line.product.price)} c/u</small></td><td><div className="pos-row-actions"><button className="icon-btn" onClick={() => changeQuantity(line.product.id, line.quantity - 1)}><Minus size={14}/></button><b>{qty(line.quantity)}</b><button className="icon-btn" disabled={line.quantity >= line.product.stock} onClick={() => changeQuantity(line.product.id, line.quantity + 1)}><Plus size={14}/></button></div></td><td>{money(line.quantity * line.product.price)}</td><td><button className="icon-btn" aria-label="Quitar producto" onClick={() => changeQuantity(line.product.id, 0)}><Trash2 size={15}/></button></td></tr>)}
        </tbody></table></div>}
        <div className="pos-ticket__total"><span>Total</span><strong>{money(total)}</strong></div>
        <button className="primary-btn pos-ticket__confirm" type="button" disabled={!canCreate || !cart.length || saving} onClick={() => void postSale()}>{saving ? "Confirmando…" : "Confirmar venta y descontar inventario"}</button>
        <p className="muted pos-ticket__note">La confirmación usa una operación transaccional: ticket, líneas y movimientos de inventario se guardan juntos o no se guarda ninguno. Los descuentos no están habilitados en esta versión.</p>
      </section>
    </div>
  </div>;
}
