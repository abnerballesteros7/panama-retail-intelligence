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
type ItemProductLink = { item_id:number; branch_id:number; product_id:number };
type RetailProduct = { id:number; supermarket_id:number; name:string; sku:string|null; unit:string|null };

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
  const [itemProductLinks, setItemProductLinks] = useState<ItemProductLink[]>([]);
  const [retailProducts, setRetailProducts] = useState<RetailProduct[]>([]);
  const [mapItemId, setMapItemId] = useState("");
  const [mapProductId, setMapProductId] = useState("");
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
  const [productionOutputItemId, setProductionOutputItemId] = useState("");
  const [productionOrderCode, setProductionOrderCode] = useState("");
  const [productionLotCode, setProductionLotCode] = useState("");
  const [productionQuantity, setProductionQuantity] = useState("1");
  const [productionWaste, setProductionWaste] = useState("0");
  const [productionDate, setProductionDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [productionExpiry, setProductionExpiry] = useState("");
  const [productionInputs, setProductionInputs] = useState("");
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
      setLots([]); setItems([]); setItemProductLinks([]); setRetailProducts([]); setDispatches([]); setProductions([]); setCustomers([]); setSuppliers([]); setMovements([]);
      setLoading(false); return;
    }
    if (showRefresh) setRefreshing(true); else setLoading(true);
    setError("");
    try {
      const [lotResult, itemResult, dispatchResult, productionResult, customerResult, supplierResult, linkResult, productResult] = await Promise.all([
        supabase.from("foodtrace_lots").select("id,lot_code,supplier_lot_code,lot_origin,received_at,production_date,expiry_date,quality_status,item_id,branch_id").in("organization_id", organizationIds).in("branch_id", branchIds).order("received_at", { ascending: false }).limit(500),
        supabase.from("foodtrace_items").select("id,item_code,name,item_type,base_unit").in("organization_id", organizationIds).eq("is_active", true).order("name").limit(1000),
        supabase.from("foodtrace_dispatches").select("id,dispatch_code,quantity,dispatched_at,document_reference,lot_id,customer_id").in("organization_id", organizationIds).in("branch_id", branchIds).order("dispatched_at", { ascending: false }).limit(500),
        supabase.from("foodtrace_production_orders").select("id,order_code,status,planned_quantity,actual_output_quantity,waste_quantity,production_date,output_lot_id").in("organization_id", organizationIds).in("branch_id", branchIds).order("production_date", { ascending: false }).limit(500),
        supabase.from("foodtrace_customers").select("id,name,customer_code").in("organization_id", organizationIds).eq("is_active", true).order("name").limit(1000),
        supabase.from("foodtrace_suppliers").select("id,name,supplier_code").in("organization_id", organizationIds).eq("is_active", true).order("name").limit(1000),
        supabase.from("foodtrace_item_products").select("item_id,branch_id,product_id").in("organization_id", organizationIds).in("branch_id", branchIds),
        supabase.from("products").select("id,supermarket_id,name,sku,unit").in("supermarket_id", branchIds).eq("is_active", true).order("name").limit(5000),
      ]);
      const failure = lotResult.error || itemResult.error || dispatchResult.error || productionResult.error || customerResult.error || supplierResult.error || linkResult.error || productResult.error;
      if (failure) throw failure;
      setLots((lotResult.data ?? []) as Lot[]);
      setItems((itemResult.data ?? []) as Item[]);
      setItemProductLinks((linkResult.data ?? []) as ItemProductLink[]);
      setRetailProducts((productResult.data ?? []) as RetailProduct[]);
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
  const branchLinks = itemProductLinks.filter(link => link.branch_id === selectedBranch?.id);
  const linkedItemIds = new Set(branchLinks.map(link => link.item_id));
  const mappedItems = items.filter(item => linkedItemIds.has(item.id));
  const branchProducts = retailProducts.filter(product => product.supermarket_id === selectedBranch?.id);
  const mappedProductIds = new Set(branchLinks.map(link => link.product_id));
  const unlinkedItems = items.filter(item => !linkedItemIds.has(item.id));
  const unlinkedProducts = branchProducts.filter(product => !mappedProductIds.has(product.id));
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

  async function postMapping(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setOperationError(""); setOperationMessage("");
    try {
      if (!supabase || !selectedBranch) throw new Error("Selecciona una sucursal válida.");
      const item = unlinkedItems.find(row => row.id === Number(mapItemId));
      const product = unlinkedProducts.find(row => row.id === Number(mapProductId));
      if (!item || !product) throw new Error("Selecciona una clasificación FoodTrace y un producto Retail Core disponibles.");
      if (!item.base_unit.trim() || !product.unit?.trim() || item.base_unit.trim().toLowerCase() !== product.unit.trim().toLowerCase()) {
        throw new Error("La unidad base debe coincidir exactamente. Corrige la unidad del producto Retail Core antes de vincularlo.");
      }
      const { error } = await supabase.from("foodtrace_item_products").insert({
        organization_id: selectedBranch.organization_id, branch_id: selectedBranch.id,
        item_id: item.id, product_id: product.id, created_by: principal.user_id,
      });
      if (error) throw error;
      setOperationMessage("Clasificación FoodTrace vinculada al producto Retail Core. No se creó un producto duplicado.");
      setMapItemId(""); setMapProductId(""); await load(true);
    } catch (cause) { setOperationError(cause instanceof Error ? cause.message : "No se pudo vincular el artículo."); }
    finally { setSaving(false); }
  }

  async function postReceipt(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setOperationError(""); setOperationMessage("");
    try {
      if (!supabase || !selectedBranch) throw new Error("Selecciona una sucursal válida.");
      const amount = Number(receiptQuantity);
      if (!mappedItems.some(item => item.id === Number(receiptItemId)) || !receiptLotCode.trim() || !Number.isFinite(amount) || amount <= 0) throw new Error("Completa el artículo, lote y cantidad válida.");
      const { data, error } = await supabase.rpc("foodtrace_post_receipt", {
        p_organization_id: selectedBranch.organization_id, p_branch_id: selectedBranch.id,
        p_item_id: Number(receiptItemId), p_lot_code: receiptLotCode.trim(), p_quantity: amount,
        p_supplier_id: receiptSupplierId ? Number(receiptSupplierId) : null,
        p_supplier_lot_code: null, p_expiry_date: receiptExpiry || null,
        p_quality_status: "pending", p_reason: "Recepción registrada desde PRI Web",
      });
      if (error) throw error;
      setOperationMessage("Recepción registrada. Lote interno #" + String(data) + ".");
      setReceiptLotCode(""); setReceiptQuantity("1"); setReceiptExpiry("");
      await load(true);
    } catch (cause) { setOperationError(cause instanceof Error ? cause.message : "No se pudo registrar la recepción."); }
    finally { setSaving(false); }
  }

  async function postDispatch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setOperationError(""); setOperationMessage("");
    try {
      if (!supabase || !selectedBranch) throw new Error("Selecciona una sucursal válida.");
      const amount = Number(dispatchQuantity); const lotId = Number(dispatchLotId);
      const lot = availableLots.find(row => row.id === lotId);
      if (!lot || !dispatchCustomerId || !dispatchCode.trim() || !Number.isFinite(amount) || amount <= 0 || amount > (balanceByLot.get(lotId) ?? 0)) throw new Error("Verifica lote, cliente, despacho y saldo disponible.");
      const { data, error } = await supabase.rpc("foodtrace_post_dispatch", {
        p_organization_id: selectedBranch.organization_id, p_branch_id: selectedBranch.id,
        p_customer_id: Number(dispatchCustomerId), p_lot_id: lotId,
        p_dispatch_code: dispatchCode.trim(), p_quantity: amount, p_document_reference: null,
      });
      if (error) throw error;
      setOperationMessage("Despacho #" + String(data) + " registrado.");
      setDispatchCode(""); setDispatchQuantity("1"); await load(true);
    } catch (cause) { setOperationError(cause instanceof Error ? cause.message : "No se pudo registrar el despacho."); }
    finally { setSaving(false); }
  }

  async function postProduction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setOperationError(""); setOperationMessage("");
    try {
      if (!supabase || !selectedBranch) throw new Error("Selecciona una sucursal válida.");
      const outputItem = mappedItems.find(item => item.id === Number(productionOutputItemId) && ["work_in_process", "finished_good"].includes(item.item_type));
      const outputAmount = Number(productionQuantity); const wasteAmount = Number(productionWaste);
      if (!outputItem || !productionOrderCode.trim() || !productionLotCode.trim() || !Number.isFinite(outputAmount) || outputAmount <= 0 || !Number.isFinite(wasteAmount) || wasteAmount < 0 || !productionDate) throw new Error("Completa la orden, producto, lote y cantidades válidas.");
      const seen = new Set<number>();
      const inputs = productionInputs.split(/\r?\n/).map((line, index) => {
        const value = line.trim();
        if (!value) return null;
        const parts = value.split("=");
        const lotId = Number(parts[0]?.trim());
        const amount = Number(parts[1]?.trim().replace(",", "."));
        if (parts.length !== 2 || !Number.isInteger(lotId) || lotId <= 0 || !Number.isFinite(amount) || amount <= 0 || seen.has(lotId)) throw new Error("Línea " + (index + 1) + ": usa ID_LOTE=CANTIDAD, sin repetir lotes.");
        const lot = availableLots.find(row => row.id === lotId);
        if (!lot || amount > (balanceByLot.get(lotId) ?? 0)) throw new Error("Línea " + (index + 1) + ": el lote no está liberado, vigente o no tiene saldo suficiente.");
        seen.add(lotId);
        return { lot_id: lotId, quantity: String(amount) };
      }).filter((row): row is { lot_id: number; quantity: string } => row !== null);
      if (!inputs.length) throw new Error("Registra al menos un lote de insumo consumido.");
      const { data, error } = await supabase.rpc("foodtrace_post_production", {
        p_organization_id: selectedBranch.organization_id, p_branch_id: selectedBranch.id,
        p_order_code: productionOrderCode.trim(), p_output_item_id: outputItem.id,
        p_output_lot_code: productionLotCode.trim(), p_actual_output: outputAmount,
        p_waste: wasteAmount, p_production_date: productionDate, p_expiry_date: productionExpiry || null,
        p_inputs: inputs, p_recipe_id: null, p_notes: null,
      });
      if (error) throw error;
      setOperationMessage("Orden de producción #" + String(data) + " registrada con consumo de lotes y lote de salida.");
      setProductionOrderCode(""); setProductionLotCode(""); setProductionInputs(""); setProductionQuantity("1"); setProductionWaste("0");
      await load(true);
    } catch (cause) { setOperationError(cause instanceof Error ? cause.message : "No se pudo registrar la producción."); }
    finally { setSaving(false); }
  }

  async function updateQuality(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setSaving(true); setOperationError(""); setOperationMessage("");
    try {
      if (!supabase || !selectedBranch) throw new Error("Selecciona una sucursal válida.");
      if (!qualityLotId || !qualityReason.trim()) throw new Error("Selecciona un lote e indica el motivo de calidad.");
      const { error } = await supabase.rpc("foodtrace_set_lot_quality_status", {
        p_organization_id: selectedBranch.organization_id, p_branch_id: selectedBranch.id,
        p_lot_id: Number(qualityLotId), p_new_status: qualityStatus, p_reason: qualityReason.trim(),
      });
      if (error) throw error;
      setOperationMessage("Estado de calidad actualizado y auditado.");
      setQualityReason(""); await load(true);
    } catch (cause) { setOperationError(cause instanceof Error ? cause.message : "No se pudo actualizar la calidad."); }
    finally { setSaving(false); }
  }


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
    {canManage && selectedBranch && <section className="panel foodtrace-mapping">
      <div className="panel-head"><div><h3>Catálogo Retail Core vinculado</h3><p>FoodTrace clasifica y rastrea; Retail Core conserva el producto comercial único por sucursal.</p></div><Package size={18}/></div>
      <form className="foodtrace-form" onSubmit={postMapping}>
        <label>Clasificación FoodTrace<select required value={mapItemId} onChange={event => setMapItemId(event.target.value)}><option value="">Seleccionar artículo</option>{unlinkedItems.map(item => <option key={item.id} value={item.id}>{item.name} · {item.item_code} · {item.base_unit}</option>)}</select></label>
        <label>Producto existente de Retail Core<select required value={mapProductId} onChange={event => setMapProductId(event.target.value)}><option value="">Seleccionar producto</option>{unlinkedProducts.map(product => <option key={product.id} value={product.id}>{product.name} · {product.sku || "Sin SKU"} · {product.unit || "Sin unidad"}</option>)}</select></label>
        <button className="primary-btn" disabled={saving || !mapItemId || !mapProductId || !unlinkedItems.length || !unlinkedProducts.length}>{saving ? "Vinculando…" : "Vincular sin duplicar producto"}</button>
      </form>
      {branchLinks.length ? <div className="table-scroll"><table className="data-table"><thead><tr><th>Clasificación FoodTrace</th><th>Producto Retail Core</th><th>SKU</th><th>Unidad</th></tr></thead><tbody>{branchLinks.map(link=>{const item=itemById.get(link.item_id);const product=retailProducts.find(row=>row.id===link.product_id);return <tr key={link.item_id}><td>{item?.name ?? "Artículo"} · {item?.item_code ?? ""}</td><td>{product?.name ?? "Producto"}</td><td>{product?.sku ?? "—"}</td><td>{product?.unit ?? item?.base_unit ?? "—"}</td></tr>;})}</tbody></table></div> : <p className="muted">Aún no hay clasificaciones FoodTrace vinculadas a productos de esta sucursal. Vincula los artículos antes de registrar nuevas recepciones o producción.</p>}
    </section>}
    {canManage && selectedBranch && <section className="dashboard-grid foodtrace-actions">
      <form className="panel foodtrace-form" onSubmit={postReceipt}>
        <h3>Registrar recepción</h3><p>Registra un lote recibido. Ingresa pendiente de liberación de calidad.</p>
        <label>Artículo<select required value={receiptItemId} onChange={event => setReceiptItemId(event.target.value)}><option value="">Seleccionar artículo</option>{mappedItems.map(item => <option key={item.id} value={item.id}>{item.name} · {item.item_code}</option>)}</select></label>
        <label>Proveedor<select value={receiptSupplierId} onChange={event => setReceiptSupplierId(event.target.value)}><option value="">Sin proveedor</option>{suppliers.map(item => <option key={item.id} value={item.id}>{item.name} · {item.supplier_code}</option>)}</select></label>
        <label>Código de lote<input required maxLength={100} value={receiptLotCode} onChange={event => setReceiptLotCode(event.target.value)} /></label>
        <label>Cantidad recibida<input required type="number" min="0.000001" step="any" value={receiptQuantity} onChange={event => setReceiptQuantity(event.target.value)} /></label>
        <label>Vencimiento (opcional)<input type="date" value={receiptExpiry} onChange={event => setReceiptExpiry(event.target.value)} /></label>
        <button className="primary-btn" disabled={saving || loading || !mappedItems.length}>{saving ? "Guardando…" : "Registrar recepción"}</button>
      </form>
      <form className="panel foodtrace-form" onSubmit={postProduction}>
        <h3>Registrar producción</h3><p>Consume lotes liberados y crea el lote de salida en una sola operación.</p>
        <label>Producto resultante<select required value={productionOutputItemId} onChange={event => setProductionOutputItemId(event.target.value)}><option value="">Seleccionar producto</option>{mappedItems.filter(item => ["work_in_process", "finished_good"].includes(item.item_type)).map(item => <option key={item.id} value={item.id}>{item.name} · {item.item_code}</option>)}</select></label>
        <label>Código de orden<input required maxLength={100} value={productionOrderCode} onChange={event => setProductionOrderCode(event.target.value)} /></label>
        <label>Lote de salida<input required maxLength={100} value={productionLotCode} onChange={event => setProductionLotCode(event.target.value)} /></label>
        <label>Cantidad producida<input required type="number" min="0.000001" step="any" value={productionQuantity} onChange={event => setProductionQuantity(event.target.value)} /></label>
        <label>Merma<input type="number" min="0" step="any" value={productionWaste} onChange={event => setProductionWaste(event.target.value)} /></label>
        <label>Fecha de producción<input required type="date" value={productionDate} onChange={event => setProductionDate(event.target.value)} /></label>
        <label>Vencimiento (opcional)<input type="date" value={productionExpiry} onChange={event => setProductionExpiry(event.target.value)} /></label>
        <label>Lotes consumidos (ID_LOTE=CANTIDAD)<textarea required rows={3} value={productionInputs} onChange={event => setProductionInputs(event.target.value)} placeholder={"123=25.5\n124=3"} /></label>
        <small>Usa los ID de los lotes liberados. PostgreSQL valida nuevamente sus saldos y estados.</small>
        <button className="primary-btn" disabled={saving || loading || !availableLots.length || !mappedItems.some(item => ["work_in_process", "finished_good"].includes(item.item_type))}>{saving ? "Guardando…" : "Registrar producción"}</button>
      </form>
      <form className="panel foodtrace-form" onSubmit={postDispatch}>
        <h3>Registrar despacho</h3><p>Solo permite despachar lotes liberados, vigentes y con saldo.</p>
        <label>Lote disponible<select required value={dispatchLotId} onChange={event => setDispatchLotId(event.target.value)}><option value="">Seleccionar lote</option>{availableLots.map(lot => <option key={lot.id} value={lot.id}>{lot.lot_code} · {itemById.get(lot.item_id)?.name ?? "Artículo"} · saldo {quantity(balanceByLot.get(lot.id))}</option>)}</select></label>
        <label>Cliente / destino<select required value={dispatchCustomerId} onChange={event => setDispatchCustomerId(event.target.value)}><option value="">Seleccionar cliente</option>{customers.map(item => <option key={item.id} value={item.id}>{item.name} · {item.customer_code}</option>)}</select></label>
        <label>Número de despacho<input required maxLength={100} value={dispatchCode} onChange={event => setDispatchCode(event.target.value)} /></label>
        <label>Cantidad<input required type="number" min="0.000001" step="any" value={dispatchQuantity} onChange={event => setDispatchQuantity(event.target.value)} /></label>
        <button className="primary-btn" disabled={saving || loading || !availableLots.length || !customers.length}>{saving ? "Guardando…" : "Registrar despacho"}</button>
      </form>
      <form className="panel foodtrace-form" onSubmit={updateQuality}>
        <h3>Control de calidad</h3><p>Los cambios de estado quedan auditados.</p>
        <label>Lote<select required value={qualityLotId} onChange={event => setQualityLotId(event.target.value)}><option value="">Seleccionar lote</option>{lots.filter(lot => lot.branch_id === selectedBranch.id).map(lot => <option key={lot.id} value={lot.id}>{lot.lot_code}</option>)}</select></label>
        <label>Nuevo estado<select value={qualityStatus} onChange={event => setQualityStatus(event.target.value)}><option value="pending">Pendiente</option><option value="released">Liberado</option><option value="quarantined">En cuarentena</option><option value="rejected">Rechazado</option></select></label>
        <label>Motivo / evidencia<input required maxLength={500} value={qualityReason} onChange={event => setQualityReason(event.target.value)} /></label>
        <button className="primary-btn" disabled={saving || loading || !lots.some(lot => lot.branch_id === selectedBranch.id)}>{saving ? "Guardando…" : "Guardar decisión"}</button>
      </form>
    </section>}
    {!canManage && <p className="footer-note">Las operaciones de FoodTrace están disponibles para Owner y Manager.</p>}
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
