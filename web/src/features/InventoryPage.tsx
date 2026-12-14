import { useEffect, useMemo, useState } from "react";
import { AlertTriangle, ArrowDownLeft, ArrowUpRight, Boxes, RefreshCw, Search, ShieldCheck } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type Props = { principal: Principal; branches: Branch[] };
type Balance = { id: number; supermarket_id: number; product_id: number; stock_quantity: number; minimum_stock: number; updated_at: string };
type Product = { id: number; supermarket_id: number; name: string; sku: string | null; unit: string | null };
type Movement = { id: number; supermarket_id: number; product_id: number; movement_type: string; quantity_delta: number; stock_before: number; stock_after: number; reason: string; reference: string | null; created_at: string };
type Alert = { id: number; supermarket_id: number; product_id: number; alert_type: string; status: string; observed_stock: number; threshold_quantity: number; opened_at: string; resolved_at: string | null };

function quantity(value: number) {
  return new Intl.NumberFormat("es-PA", { maximumFractionDigits: 3 }).format(value);
}
function dateTime(value: string) {
  return new Intl.DateTimeFormat("es-PA", { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
}

export function InventoryPage({ principal, branches }: Props) {
  const readableBranches = useMemo(
    () => principal.is_super_admin ? [] : branches.filter(branch => can(principal, "inventory.read", { branchId: branch.id })),
    [principal, branches],
  );
  const branchIds = useMemo(() => readableBranches.map(branch => branch.id), [readableBranches]);
  const [balances, setBalances] = useState<Balance[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [movements, setMovements] = useState<Movement[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [branchFilter, setBranchFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function load() {
    if (!supabase) { setError("La conexión de PRI no está configurada."); setLoading(false); return; }
    if (!branchIds.length) {
      setBalances([]); setProducts([]); setMovements([]); setAlerts([]); setLoading(false); return;
    }
    setLoading(true); setError("");
    const [balanceResult, productResult, movementResult, alertResult] = await Promise.all([
      supabase.from("inventory").select("id,supermarket_id,product_id,stock_quantity,minimum_stock,updated_at")
        .in("supermarket_id", branchIds).order("updated_at", { ascending: false }).limit(20000),
      supabase.from("products").select("id,supermarket_id,name,sku,unit")
        .in("supermarket_id", branchIds).order("name").limit(20000),
      supabase.from("inventory_movements").select("id,supermarket_id,product_id,movement_type,quantity_delta,stock_before,stock_after,reason,reference,created_at")
        .in("supermarket_id", branchIds).order("created_at", { ascending: false }).limit(500),
      supabase.from("inventory_alerts").select("id,supermarket_id,product_id,alert_type,status,observed_stock,threshold_quantity,opened_at,resolved_at")
        .in("supermarket_id", branchIds).order("opened_at", { ascending: false }).limit(1000),
    ]);
    const failure = balanceResult.error || productResult.error || movementResult.error || alertResult.error;
    if (failure) {
      setError("No se pudo consultar el inventario, los movimientos o las alertas. Verifica que la migración del motor esté integrada y tus permisos.");
      setBalances([]); setProducts([]); setMovements([]); setAlerts([]); setLoading(false); return;
    }
    setBalances((balanceResult.data ?? []) as Balance[]);
    setProducts((productResult.data ?? []) as Product[]);
    setMovements((movementResult.data ?? []) as Movement[]);
    setAlerts((alertResult.data ?? []) as Alert[]);
    setLoading(false);
  }

  useEffect(() => { void load(); }, [branchIds.join(",")]);

  const productById = useMemo(() => new Map(products.map(product => [
    product.supermarket_id + ":" + product.id, product,
  ])), [products]);
  const branchById = useMemo(() => new Map(readableBranches.map(branch => [branch.id, branch.name])), [readableBranches]);
  const openAlerts = alerts.filter(alert => alert.status === "open");
  const outOfStock = balances.filter(row => Number(row.stock_quantity) <= 0).length;
  const lowStock = balances.filter(row => Number(row.stock_quantity) > 0 && Number(row.minimum_stock) > 0 && Number(row.stock_quantity) <= Number(row.minimum_stock)).length;
  const filtered = balances.filter(row => {
    const product = productById.get(row.supermarket_id + ":" + row.product_id);
    const needle = search.trim().toLocaleLowerCase();
    return (branchFilter === "all" || String(row.supermarket_id) === branchFilter)
      && (!needle || [product?.name, product?.sku, product?.unit].some(value => String(value ?? "").toLocaleLowerCase().includes(needle)));
  });

  return <section className="content inventory-page">
    <div className="welcome-row"><div><div className="eyebrow">OPERACIONES · EXISTENCIAS Y TRAZABILIDAD</div><h1>Inventario</h1><p>Consulta saldos por sucursal, alertas y el historial de movimientos que explica cada cambio.</p></div><div className="date-chip"><Boxes size={15}/> {filtered.length.toLocaleString("es-PA")} productos</div></div>
    <div className="security-strip"><ShieldCheck size={16}/><span>Consulta autenticada</span><b>·</b><span>RLS por sucursal</span><b>·</b><span>Ledger de movimientos</span></div>
    {readableBranches.length === 0 ? <section className="panel inventory-empty"><AlertTriangle size={22}/><h2>Sin sucursales autorizadas</h2><p>Tu rol necesita inventory.read en al menos una sucursal. Super Admin no obtiene acceso comercial implícito.</p></section> : <>
      <div className="inventory-kpis">
        <article className="panel inventory-kpi"><small>Productos con saldo</small><strong>{balances.filter(row => Number(row.stock_quantity) > 0).length}</strong></article>
        <article className="panel inventory-kpi"><small>Stock bajo</small><strong className={lowStock ? "warning-text" : ""}>{lowStock}</strong></article>
        <article className="panel inventory-kpi"><small>Agotados</small><strong className={outOfStock ? "danger-text" : ""}>{outOfStock}</strong></article>
        <article className="panel inventory-kpi"><small>Alertas abiertas</small><strong>{openAlerts.length}</strong></article>
      </div>
      {error && <div className="error-banner" role="alert"><AlertTriangle size={16}/>{error}</div>}
      <section className="panel inventory-section">
        <div className="panel-head"><div><h3>Existencias por sucursal</h3><p>El saldo se actualiza a partir del ledger de movimientos.</p></div><button className="outline-btn" type="button" onClick={() => void load()} disabled={loading}><RefreshCw size={15}/> Actualizar</button></div>
        <div className="products-controls">
          <label className="products-search"><Search size={17}/><input value={search} onChange={event => setSearch(event.target.value)} placeholder="Buscar producto o SKU"/></label>
          <select className="inventory-filter" value={branchFilter} onChange={event => setBranchFilter(event.target.value)}>
            <option value="all">Todas las sucursales</option>
            {readableBranches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}
          </select>
        </div>
        {loading ? <div className="empty-products">Consultando existencias autorizadas…</div> : <div className="products-table-wrap"><table className="products-table inventory-table"><thead><tr><th>Producto</th><th>SKU</th><th>Sucursal</th><th>Existencia</th><th>Stock mínimo</th><th>Estado</th><th>Actualizado</th></tr></thead><tbody>
          {filtered.map(row => {
            const product = productById.get(row.supermarket_id + ":" + row.product_id);
            const stock = Number(row.stock_quantity); const minimum = Number(row.minimum_stock);
            const state = stock <= 0 ? "Agotado" : minimum > 0 && stock <= minimum ? "Stock bajo" : "Disponible";
            return <tr key={row.id}><td><b>{product?.name ?? "Producto #" + row.product_id}</b></td><td>{product?.sku || "—"}</td><td>{branchById.get(row.supermarket_id) ?? "Sucursal #" + row.supermarket_id}</td><td>{quantity(stock)} {product?.unit || ""}</td><td>{quantity(minimum)}</td><td><span className={stock <= 0 ? "inventory-state empty" : state === "Stock bajo" ? "inventory-state low" : "inventory-state good"}>{state}</span></td><td>{dateTime(row.updated_at)}</td></tr>;
          })}
        </tbody></table>{!filtered.length && <div className="empty-products">No hay productos para este filtro.</div>}</div>}
      </section>
      <div className="inventory-bottom-grid">
        <section className="panel inventory-section"><div className="panel-head"><div><h3>Alertas de inventario</h3><p>Los episodios se abren y resuelven automáticamente.</p></div></div>
          {!alerts.length ? <div className="empty-products">No hay alertas registradas.</div> : <div className="inventory-alert-list">{alerts.slice(0,30).map(alert => {
            const product = productById.get(alert.supermarket_id + ":" + alert.product_id);
            return <article className="inventory-alert" key={alert.id}><span className={alert.status === "open" ? "inventory-alert-dot open" : "inventory-alert-dot"}/><div><b>{product?.name ?? "Producto #" + alert.product_id}</b><small>{branchById.get(alert.supermarket_id)} · {alert.alert_type === "out_of_stock" ? "Agotado" : "Stock bajo"} · {dateTime(alert.opened_at)}</small></div><span className={alert.status === "open" ? "status-pill warning" : "status-pill"}>{alert.status === "open" ? "Abierta" : "Resuelta"}</span></article>;
          })}</div>}
        </section>
        <section className="panel inventory-section"><div className="panel-head"><div><h3>Movimientos recientes</h3><p>Entradas, salidas y ajustes con saldo anterior y posterior.</p></div></div>
          {!movements.length ? <div className="empty-products">Todavía no hay movimientos registrados.</div> : <div className="inventory-movement-list">{movements.slice(0,30).map(movement => {
            const product = productById.get(movement.supermarket_id + ":" + movement.product_id);
            const incoming = Number(movement.quantity_delta) > 0;
            return <article className="inventory-movement" key={movement.id}><span className={incoming ? "movement-icon incoming" : "movement-icon outgoing"}>{incoming ? <ArrowDownLeft size={15}/> : <ArrowUpRight size={15}/>}</span><div><b>{product?.name ?? "Producto #" + movement.product_id}</b><small>{branchById.get(movement.supermarket_id)} · {movement.reason} · {dateTime(movement.created_at)}</small></div><strong className={incoming ? "positive-quantity" : "negative-quantity"}>{incoming ? "+" : ""}{quantity(Number(movement.quantity_delta))}</strong></article>;
          })}</div>}
        </section>
      </div>
    </>}
  </section>;
}
