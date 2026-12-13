import { useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { AlertTriangle, CalendarClock, ClipboardCheck, Factory, Package, RefreshCw, Truck } from "lucide-react";
import { supabase } from "../lib/supabase";
import type { Branch, Principal } from "../lib/workspace";

type Props = { principal: Principal; branches: Branch[] };

type Lot = {
  id: number; lot_code: string; supplier_lot_code: string | null;
  lot_origin: string; received_at: string; production_date: string | null;
  expiry_date: string | null; quality_status: string; item_id: number;
  branch_id: number;
};
type Item = { id: number; item_code: string; name: string; item_type: string; base_unit: string };
type Dispatch = {
  id: number; dispatch_code: string; quantity: number; dispatched_at: string;
  document_reference: string | null; lot_id: number; customer_id: number;
};
type Production = {
  id: number; order_code: string; status: string; planned_quantity: number;
  actual_output_quantity: number; waste_quantity: number; production_date: string;
  output_lot_id: number;
};
type Named = { id: number; name: string; supplier_code?: string; customer_code?: string };
type LotMovement = { lot_id: number; quantity_delta: number };

function principalRoleCanManage(principal: Principal, organizationIds: number[]) {
  return principal.organization_roles.some(role => organizationIds.includes(role.organization_id) && ["owner", "manager"].includes(role.role_slug));
}

function dateLabel(value: string | null | undefined) {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : new Intl.DateTimeFormat("es-PA", { dateStyle: "medium" }).format(parsed);
}

function quantity(value: number | string | null | undefined) {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? new Intl.NumberFormat("es-PA", { maximumFractionDigits: 3 }).format(parsed) : "—";
}

export function FoodTracePage({ principal, branches }: Props) {
  const [lots, setLots] = useState<Lot[]>([]);
  const [items, setItems] = useState<Item[]>([]);
  const [dispatches, setDispatches] = useState<Dispatch[]>([]);
  const [productions, setProductions] = useState<Production[]>([]);
  const [customers, setCustomers] = useState<Named[]>([]);
  const [suppliers, setSuppliers] = useState<Named[]>([]);
  const [movements, setMovements] = useState<LotMovement[]>([]);
  const [selectedBranchId, setSelectedBranchId] = useState<number>(branches[0]?.id ?? 0);
  const [operationMessage, setOperationMessage] = useState("");
  const [operationError, setOperationError] = useState("");
  const [saving, setSaving] = useState(false);
  const [receiptItemId, setReceiptItemId] = useState("");
  const [receiptSupplierId, setReceiptSupplierId] = useState("");
  const [receiptLotCode, setReceiptLotCode] = useState("");
  const [receiptQuantity, setReceiptQuantity] = useState("1");
  const [receiptExpiry, setReceiptExpiry] = useState("");
  const [dispatchLotId, setDispatchLotId] = useState("");
  const [dispatchCustomerId, setDispatchCustomerId] = useState("");
  const [dispatchCode, setDispatchCode] = useState("");
  const [dispatchQuantity, setDispatchQuantity] = useState("1");
  const [qualityLotId, setQualityLotId] = useState("");
  const [qualityStatus, setQualityStatus] = useState("released");
  const [qualityReason, setQualityReason] = useState("");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");

  const organizationIds = useMemo(() => [...new Set(branches.map(branch => branch.organization_id))], [branches]);
  const branchIds = useMemo(() => branches.map(branch => branch.id), [branches]);
  const branchScopeKey = branchIds.join(",");
  useEffect(() => { if (!branches.some(branch => branch.id === selectedBranchId)) setSelectedBranchId(branches[0]?.id ?? 0); }, [branchScopeKey]);

  async function load(showRefresh = false) {
    if (!supabase) { setError("La conexión de PRI no está configurada."); setLoading(false); return; }
    if (!organizationIds.length || !branchIds.length) {
      setLots([]); setItems([]); setDispatches([]); setProductions([]); setCustomers([]); setSuppliers([]); setMovements([]);
      setLoading(false); return;
    }
    if (showRefresh) setRefreshing(true); else setLoading(true);
    setError("");
    try {
      const [lotResult, itemResult, dispatchResult, productionResult, customerResult, supplierResult] = await Promise.all([
        supabase.from("foodtrace_lots").select("id,lot_code,supplier_lot_code,lot_origin,received_at,production_date,expiry_date,quality_status,item_id,branch_id").in("organization_id", organizationIds).in("branch_id", branchIds).order("received_at", { ascending: false }).limit(500),
        supabase.from("foodtrace_items").select("id,item_code,name,item_type,base_unit").in("organization_id", organizationIds).eq("is_active", true).order("name").limit(1000),
        supabase.from("foodtrace_dispatches").select("id,dispatch_code,quantity,dispatched_at,document_reference,lot_id,customer_id").in("organization_id", organizationIds).in("branch_id", branchIds).order("dispatched_at", { ascending: false }).limit(500),
        supabase.from("foodtrace_production_orders").select("id,order_code,status,planned_quantity,actual_output_quantity,waste_quantity,production_date,output_lot_id").in("organization_id", organizationIds).in("branch_id", branchIds).order("production_date", { ascending: false }).limit(500),
        supabase.from("foodtrace_customers").select("id,name,customer_code").in("organization_id", organizationIds).eq("is_active", true).order("name").limit(1000),
        supabase.from("foodtrace_suppliers").select("id,name,supplier_code").in("organization_id", organizationIds).eq("is_active", true).order("name").limit(1000),
      ]);
      const failure = lotResult.error || itemResult.error || dispatchResult.error || productionResult.error || customerResult.error || supplierResult.error;
      if (failure) throw failure;
      setLots((lotResult.data ?? []) as Lot[]);
      setItems((itemResult.data ?? []) as Item[]);
      setDispatches((dispatchResult.data ?? []) as Dispatch[]);
      setProductions((productionResult.data ?? []) as Production[]);
      setCustomers((customerResult.data ?? []) as Named[]);
      setSuppliers((supplierResult.data ?? []) as Named[]);
      const movementRows: LotMovement[] = [];
      for (let offset = 0; ; offset += 1000) {
        const { data, error: movementError } = await supabase.from("foodtrace_lot_movements")
          .select("lot_id,quantity_delta").in("organization_id", organizationIds)
          .in("branch_id", branchIds).range(offset, offset + 999);
        if (movementError) throw movementError;
        const page = (data ?? []) as LotMovement[];
        movementRows.push(...page);
        if (page.length < 1000) break;
        if (movementRows.length >= 100000) throw new Error("El historial de movimientos supera el límite seguro de consulta.");
      }
      setMovements(movementRows);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "No se pudo consultar FoodTrace. Verifica permisos y conexión.");
    } finally {
      setLoading(false); setRefreshing(false);
    }
  }

  useEffect(() => { void load(); }, [organizationIds.join(","), branchIds.join(",")]);

  const itemById = new Map(items.map(item => [item.id, item]));
  const selectedBranch = branches.find(branch => branch.id === selectedBranchId) ?? branches[0];
  const canManage = principalRoleCanManage(principal, organizationIds);
  const balanceByLot = new Map<number, number>();
  for (const movement of movements) balanceByLot.set(movement.lot_id, (balanceByLot.get(movement.lot_id) ?? 0) + Number(movement.quantity_delta));
  const availableLots = lots.filter(lot => lot.branch_id === selectedBranch?.id && lot.quality_status === "released" && (balanceByLot.get(lot.id) ?? 0) > 0 && (!lot.expiry_date || lot.expiry_date >= new Date().toISOString().slice(0,10)));
  const customerById = new Map(customers.map(item => [item.id, item.name]));
  const expiringSoon = lots.filter(lot => {
    if (!lot.expiry_date) return false;
    const days = (new Date(lot.expiry_date + "T00:00:00").getTime() - new Date().setHours(0,0,0,0)) / 86400000;
    return days >= 0 && days <= 30;
  }).length;
  const blockedLots = lots.filter(lot => ["blocked", "rejected", "quarantined"].includes(lot.quality_status.toLowerCase())).length;

  return <div className="content">
    <div className="welcome-row"><div><div className="eyebrow">TRAZABILIDAD ALIMENTARIA</div><h1>PRI FoodTrace</h1><p>Seguimiento de materias primas, lotes, producción, calidad y distribución.</p></div><button className="outline-btn" onClick={() => void load(true)} disabled={refreshing}><RefreshCw size={15}/> {refreshing ? "Actualizando…" : "Actualizar"}</button></div>
    {error && <div className="error-banner" role="alert">{error}</div>}
    {operationError && <div className="error-banner" role="alert">{operationError}</div>}
    {operationMessage && <div className="success-banner" role="status">{operationMessage}</div>}
    {branches.length > 1 && <label className="foodtrace-branch-select">Sucursal de operación<select value={selectedBranchId} onChange={event => setSelectedBranchId(Number(event.target.value))}>{branches.map(branch => <option key={branch.id} value={branch.id}>{branch.name}</option>)}</select></label>}
    <div className="kpi-grid">
      <div className="panel"><div className="panel-head"><Package size={17}/><span>Lotes recibidos</span></div><strong className="foodtrace-kpi">{loading ? "—" : lots.length}</strong><small>Máximo 500 registros recientes</small></div>
      <div className="panel"><div className="panel-head"><Factory size={17}/><span>Órdenes de producción</span></div><strong className="foodtrace-kpi">{loading ? "—" : productions.length}</strong><small>Órdenes visibles en tu alcance</small></div>
      <div className="panel"><div className="panel-head"><Truck size={17}/><span>Despachos</span></div><strong className="foodtrace-kpi">{loading ? "—" : dispatches.length}</strong><small>Salidas registradas</small></div>
      <div className="panel"><div className="panel-head"><CalendarClock size={17}/><span>Vencen en 30 días</span></div><strong className="foodtrace-kpi">{loading ? "—" : expiringSoon}</strong><small>Según fecha de vencimiento registrada</small></div>
    </div>
    <section className="panel foodtrace-section">
      <div className="panel-head"><div><h3>Lotes recientes</h3><p>Origen, fechas y estado de calidad</p></div><span className="foodtrace-count">{loading ? "Cargando…" : `${lots.length} registros`}</span></div>
      {loading ? <p className="muted">Consultando registros autorizados…</p> : lots.length === 0 ? <div className="empty-chart"><ClipboardCheck size={22}/><h3>Aún no hay lotes registrados</h3><p>Cuando registres una recepción o producción, los lotes aparecerán aquí.</p></div> :
      <div className="table-scroll"><table className="data-table"><thead><tr><th>Lote</th><th>Producto</th><th>Origen</th><th>Producción</th><th>Vencimiento</th><th>Calidad</th></tr></thead><tbody>{lots.map(lot => <tr key={lot.id}><td><b>{lot.lot_code}</b>{lot.supplier_lot_code && <small className="table-subline">Proveedor: {lot.supplier_lot_code}</small>}</td><td>{itemById.get(lot.item_id)?.name ?? `Artículo #${lot.item_id}`}</td><td>{lot.lot_origin}</td><td>{dateLabel(lot.production_date)}</td><td>{dateLabel(lot.expiry_date)}</td><td><span className={`status-pill status-${lot.quality_status.toLowerCase()}`}>{lot.quality_status}</span></td></tr>)}</tbody></table></div>}
    </section>
    <div className="dashboard-grid">
      <section className="panel foodtrace-section"><div className="panel-head"><div><h3>Producción</h3><p>Órdenes recientes y cantidades</p></div></div>
        {productions.length === 0 ? <p className="muted">{loading ? "Cargando…" : "No hay órdenes de producción registradas."}</p> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Orden</th><th>Fecha</th><th>Planificado</th><th>Producido</th><th>Merma</th></tr></thead><tbody>{productions.slice(0,8).map(row=><tr key={row.id}><td><b>{row.order_code}</b><small className="table-subline">{row.status}</small></td><td>{dateLabel(row.production_date)}</td><td>{quantity(row.planned_quantity)}</td><td>{quantity(row.actual_output_quantity)}</td><td>{quantity(row.waste_quantity)}</td></tr>)}</tbody></table></div>}
      </section>
      <section className="panel foodtrace-section"><div className="panel-head"><div><h3>Distribución</h3><p>Últimos despachos por cliente</p></div></div>
        {dispatches.length === 0 ? <p className="muted">{loading ? "Cargando…" : "No hay despachos registrados."}</p> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Despacho</th><th>Cliente</th><th>Cantidad</th><th>Fecha</th></tr></thead><tbody>{dispatches.slice(0,8).map(row=><tr key={row.id}><td><b>{row.dispatch_code}</b></td><td>{customerById.get(row.customer_id) ?? `Cliente #${row.customer_id}`}</td><td>{quantity(row.quantity)}</td><td>{dateLabel(row.dispatched_at)}</td></tr>)}</tbody></table></div>}
      </section>
    </div>
    {blockedLots > 0 && <div className="notice"><AlertTriangle size={16}/> Hay {blockedLots} lotes con estado de calidad bloqueado, rechazado o en cuarentena. Revisa su disposición antes de distribuir.</div>}
    <p className="footer-note">Los datos mostrados provienen de FoodTrace y respetan las políticas RLS de Supabase. Las recepciones, despachos y decisiones de calidad se registran mediante operaciones transaccionales de FoodTrace.</p>
  </div>;
}
