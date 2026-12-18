import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import { ArrowUpFromLine, ClipboardList, RefreshCw, Settings2, ShieldCheck, AlertTriangle } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";
import { formatNumericInput, normalizeNumericInput } from "../lib/numericInput";

type Product = {
  id: number;
  supermarket_id: number;
  sku: string | null;
  barcode: string | null;
  name: string;
  unit: string | null;
  stock_quantity: number | null;
  minimum_stock: number | null;
  is_active: boolean;
};

type Movement = {
  id: number;
  product_id: number;
  movement_type: "entry" | "exit" | "adjustment" | "opening_balance";
  quantity_delta: number;
  stock_before: number;
  stock_after: number;
  reason: string;
  reference: string | null;
  created_at: string;
};

const movementLabels: Record<Movement["movement_type"], string> = {
  entry: "Entrada",
  exit: "Salida",
  adjustment: "Ajuste",
  opening_balance: "Saldo inicial",
};
const fmtQty = (value: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 }).format(value);
const fmtDate = (value: string) => new Intl.DateTimeFormat("es-PA", { dateStyle: "short", timeStyle: "short" }).format(new Date(value));

export function InventoryOperations({ principal, branches, products, onRefresh }: {
  principal: Principal;
  branches: Branch[];
  products: Product[];
  onRefresh: () => Promise<void>;
}) {
  const [branchId, setBranchId] = useState(String(branches[0]?.id ?? ""));
  const [movements, setMovements] = useState<Movement[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [minimumSaving, setMinimumSaving] = useState(false);
  const [showMovement, setShowMovement] = useState(false);
  const [showMinimum, setShowMinimum] = useState(false);
  const [movementType, setMovementType] = useState<"entry" | "exit" | "adjustment">("entry");
  const [productId, setProductId] = useState("");
  const [amount, setAmount] = useState("1");
  const [reason, setReason] = useState("");
  const [reference, setReference] = useState("");
  const [minimumProductId, setMinimumProductId] = useState("");
  const [minimumValue, setMinimumValue] = useState("0");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const branch = branches.find(item => String(item.id) === branchId) ?? branches[0];
  const branchProducts = useMemo(() => products.filter(item => item.supermarket_id === branch?.id && item.is_active), [products, branch?.id]);
  const canUpdate = !!branch && can(principal, "inventory.update", { branchId: branch.id });
  const branchMovements = useMemo(() => {
    const names = new Map(branchProducts.map(item => [item.id, item]));
    return movements.map(item => ({ ...item, product: names.get(item.product_id) }));
  }, [movements, branchProducts]);
  const tracked = branchProducts.filter(item => item.stock_quantity !== null);
  const lowStock = tracked.filter(item => Number(item.stock_quantity) <= Number(item.minimum_stock ?? 0)).length;

  useEffect(() => {
    if (!branches.some(item => String(item.id) === branchId)) setBranchId(String(branches[0]?.id ?? ""));
  }, [branches, branchId]);

  useEffect(() => {
    if (!branchProducts.some(item => String(item.id) === productId)) setProductId(String(branchProducts[0]?.id ?? ""));
    if (!branchProducts.some(item => String(item.id) === minimumProductId)) setMinimumProductId(String(branchProducts[0]?.id ?? ""));
  }, [branchProducts, productId, minimumProductId]);

  useEffect(() => {
    const selected = branchProducts.find(item => String(item.id) === minimumProductId);
    if (selected) setMinimumValue(String(selected.minimum_stock ?? 0));
  }, [branchProducts, minimumProductId]);

  const loadHistory = useCallback(async () => {
    if (!supabase || !branch) { setMovements([]); return; }
    setHistoryLoading(true);
    const result = await supabase.from("inventory_movements")
      .select("id,product_id,movement_type,quantity_delta,stock_before,stock_after,reason,reference,created_at")
      .eq("supermarket_id", branch.id)
      .order("created_at", { ascending: false })
      .order("id", { ascending: false })
      .limit(101);
    if (result.error) {
      setError("No se pudo consultar el historial. Verifica inventory.read en esta sucursal.");
      setMovements([]);
    } else {
      setMovements((result.data ?? []) as Movement[]);
    }
    setHistoryLoading(false);
  }, [branch?.id]);

  useEffect(() => { void loadHistory(); }, [loadHistory]);

  async function saveMovement(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(""); setNotice("");
    const quantity = Number(amount);
    const selectedProduct = Number(productId);
    if (!branch || !canUpdate || !selectedProduct || !branchProducts.some(item => item.id === selectedProduct)) {
      setError("Selecciona un producto y una sucursal autorizada."); return;
    }
    if (!Number.isFinite(quantity) || quantity === 0 || (movementType !== "adjustment" && quantity < 0)) {
      setError(movementType === "adjustment" ? "El ajuste debe ser distinto de cero." : "La cantidad debe ser mayor que cero."); return;
    }
    const note = reason.trim();
    if (note.length < 3 || note.length > 500 || reference.trim().length > 160) {
      setError("El motivo debe tener entre 3 y 500 caracteres y la referencia no puede superar 160."); return;
    }
    if (!supabase || saving) return;
    setSaving(true);
    const delta = movementType === "exit" ? -quantity : quantity;
    const result = await supabase.from("inventory_movements").insert({
      supermarket_id: branch.id,
      product_id: selectedProduct,
      movement_type: movementType,
      quantity_delta: delta,
      reason: note,
      reference: reference.trim() || null,
    });
    if (result.error) {
      setError(result.error.code === "42501"
        ? "Tu rol no tiene permiso para registrar movimientos en esta sucursal."
        : result.error.message.toLowerCase().includes("negative")
          ? "La salida supera las existencias disponibles. No se modificó el inventario."
          : "No se pudo registrar el movimiento. Revisa la cantidad, el motivo y vuelve a intentarlo.");
      setSaving(false); return;
    }
    setNotice("Movimiento registrado. Las existencias se actualizaron en la misma operación.");
    setAmount("1"); setReason(""); setReference(""); setShowMovement(false);
    await onRefresh(); await loadHistory();
    setSaving(false);
  }

  async function saveMinimum(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(""); setNotice("");
    const selectedProduct = Number(minimumProductId);
    const minimum = Number(minimumValue);
    if (!branch || !canUpdate || !selectedProduct || !branchProducts.some(item => item.id === selectedProduct)) {
      setError("Selecciona un producto de esta sucursal."); return;
    }
    if (!Number.isFinite(minimum) || minimum < 0) { setError("El stock mínimo debe ser un número igual o mayor que cero."); return; }
    if (!supabase || minimumSaving) return;
    setMinimumSaving(true);
    const current = branchProducts.find(item => item.id === selectedProduct);
    let result;
    if (current?.stock_quantity !== null && current?.stock_quantity !== undefined) {
      result = await supabase.from("inventory")
        .update({ minimum_stock: minimum })
        .eq("supermarket_id", branch.id).eq("product_id", selectedProduct);
    } else {
      result = await supabase.from("inventory").insert({
        supermarket_id: branch.id, product_id: selectedProduct, stock_quantity: 0, minimum_stock: minimum,
      });
    }
    if (result.error) {
      setError(result.error.code === "42501"
        ? "Tu rol no tiene permiso para cambiar mínimos de inventario."
        : "No se pudo guardar el stock mínimo. Actualiza la pantalla e inténtalo otra vez.");
      setMinimumSaving(false); return;
    }
    setNotice("Stock mínimo actualizado sin alterar las existencias.");
    setShowMinimum(false);
    await onRefresh();
    setMinimumSaving(false);
  }

  return <section className="inventory-operations">
    <div className="inventory-ops-heading">
      <div><h2>Control de existencias</h2><p>Registra movimientos y consulta el historial de esta sucursal.</p></div>
      <label className="inventory-branch-select">Sucursal
        <select value={branchId} onChange={event => setBranchId(event.target.value)}>
          {branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
        </select>
      </label>
    </div>
    <div className="inventory-ops-metrics">
      <div><span>Productos con saldo</span><b>{tracked.length.toLocaleString("es-PA")}</b></div>
      <div><span>Alertas de reposición</span><b className={lowStock ? "inventory-low-value" : ""}>{lowStock.toLocaleString("es-PA")}</b></div>
      <div><span>Movimientos recientes</span><b>{Math.min(movements.length, 100).toLocaleString("es-PA")}</b></div>
    </div>
    {error && <div className="error-banner"><AlertTriangle size={16}/>{error}</div>}
    {notice && <div className="success-banner"><ShieldCheck size={16}/>{notice}</div>}
    {canUpdate && <div className="inventory-ops-actions">
      <button type="button" className="admin-primary-action" onClick={() => { setShowMovement(value => !value); setShowMinimum(false); setError(""); }}>
        <ArrowUpFromLine size={16}/> {showMovement ? "Cerrar movimiento" : "Registrar movimiento"}
      </button>
      <button type="button" className="admin-secondary-action" onClick={() => { setShowMinimum(value => !value); setShowMovement(false); setError(""); }}>
        <Settings2 size={16}/> {showMinimum ? "Cerrar configuración" : "Configurar stock mínimo"}
      </button>
    </div>}
    {showMovement && canUpdate && <form className="inventory-operation-form" onSubmit={saveMovement}>
      <div className="inventory-form-title"><div><b>Nuevo movimiento</b><small>El saldo se calcula y actualiza automáticamente.</small></div></div>
      <div className="inventory-form-grid">
        <label>Producto<select required value={productId} onChange={event => setProductId(event.target.value)}>{branchProducts.map(item => <option key={item.id} value={item.id}>{item.name}{item.sku ? " · " + item.sku : ""}</option>)}</select></label>
        <label>Tipo<select value={movementType} onChange={event => setMovementType(event.target.value as typeof movementType)}><option value="entry">Entrada</option><option value="exit">Salida</option><option value="adjustment">Ajuste</option></select></label>
        <label>{movementType === "adjustment" ? "Variación (+/-)" : "Cantidad"}<input required type="text" inputMode="decimal" value={formatNumericInput(amount)} onChange={event => setAmount(normalizeNumericInput(event.target.value))} placeholder={movementType === "adjustment" ? "-2 o 5" : "Cantidad"}/></label>
        <label>Referencia (opcional)<input maxLength={160} value={reference} onChange={event => setReference(event.target.value)} placeholder="Factura, recepción, documento…"/></label>
        <label className="inventory-form-wide">Motivo<input required minLength={3} maxLength={500} value={reason} onChange={event => setReason(event.target.value)} placeholder="Describe por qué se mueve el inventario"/></label>
      </div>
      <div className="inventory-form-footer"><small>Las salidas que excedan el saldo disponible serán rechazadas.</small><button className="admin-primary-action" disabled={saving || !branchProducts.length}>{saving ? "Registrando…" : "Confirmar movimiento"}</button></div>
    </form>}
    {showMinimum && canUpdate && <form className="inventory-operation-form" onSubmit={saveMinimum}>
      <div className="inventory-form-title"><div><b>Mínimo de reposición</b><small>Configura el umbral de alerta sin cambiar la existencia actual.</small></div></div>
      <div className="inventory-form-grid">
        <label>Producto<select required value={minimumProductId} onChange={event => { const id = event.target.value; setMinimumProductId(id); const item = branchProducts.find(p => String(p.id) === id); setMinimumValue(String(item?.minimum_stock ?? 0)); }}>{branchProducts.map(item => <option key={item.id} value={item.id}>{item.name}{item.sku ? " · " + item.sku : ""}</option>)}</select></label>
        <label>Nuevo stock mínimo<input required type="text" inputMode="decimal" value={formatNumericInput(minimumValue)} onChange={event => setMinimumValue(normalizeNumericInput(event.target.value))}/></label>
      </div>
      <div className="inventory-form-footer"><span/><button className="admin-primary-action" disabled={minimumSaving}>{minimumSaving ? "Guardando…" : "Guardar mínimo"}</button></div>
    </form>}
    <div className="inventory-history-heading"><div><h3>Historial de movimientos</h3><p>Registro acumulativo con saldo anterior y posterior.</p></div><button type="button" className="outline-btn" onClick={() => void loadHistory()} disabled={historyLoading}><RefreshCw size={15}/> Actualizar</button></div>
    {historyLoading ? <div className="empty-products">Consultando movimientos…</div> : movements.length === 0 ? <div className="empty-products">Todavía no hay movimientos registrados en esta sucursal.</div> :
      <div className="products-table-wrap"><table className="products-table inventory-history-table"><thead><tr><th>Fecha</th><th>Producto</th><th>Tipo</th><th>Variación</th><th>Antes</th><th>Después</th><th>Motivo</th><th>Referencia</th></tr></thead><tbody>
        {branchMovements.slice(0,100).map(item => <tr key={item.id}><td>{fmtDate(item.created_at)}</td><td><b>{item.product?.name ?? "Producto #" + item.product_id}</b></td><td>{movementLabels[item.movement_type]}</td><td className={Number(item.quantity_delta) < 0 ? "inventory-negative" : "inventory-positive"}>{Number(item.quantity_delta) > 0 ? "+" : ""}{fmtQty(Number(item.quantity_delta))}</td><td>{fmtQty(Number(item.stock_before))}</td><td>{fmtQty(Number(item.stock_after))}</td><td>{item.reason}</td><td>{item.reference || "—"}</td></tr>)}
      </tbody></table>{movements.length > 100 && <p className="inventory-history-note">Se muestran los 100 movimientos más recientes. Los anteriores permanecen guardados.</p>}</div>}
    {!canUpdate && <p className="inventory-readonly-note"><ClipboardList size={15}/> Tu rol tiene acceso de consulta. No puede registrar movimientos ni modificar mínimos.</p>}
    <p className="inventory-ledger-note"><ShieldCheck size={14}/> El libro de movimientos es acumulativo. Los saldos anterior y posterior los calcula la base de datos; no se permite stock negativo ni editar o borrar movimientos históricos.</p>
  </section>;
}
