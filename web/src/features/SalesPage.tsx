import { useEffect, useMemo, useState } from "react";
import { Minus, Plus, RefreshCw, ShoppingCart, Trash2, CreditCard, Banknote, Lock, Unlock, Printer, X } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import { SalesHistory } from "./SalesHistory";
import { formatNumericInput, normalizeNumericInput } from "../lib/numericInput";
import type { Branch, Principal } from "../lib/workspace";

type Product = { id: number; sku: string | null; name: string; unit: string | null; price: number; stock: number };
type CartLine = { product: Product; quantity: number };
type PaymentMethod = "cash" | "card" | "bank_transfer" | "mobile_wallet" | "other";
type PaymentLine = { id: string; method: PaymentMethod; amount: string; reference: string };
type Terminal = { id: number; terminal_code: string; terminal_name: string };
type CashShift = { id: number; terminal_id: number; opened_at: string; opening_float: number };
type SaleReceipt = { saleId: number; ticketId: string; soldAt: string; branchName: string; items: { name: string; sku: string | null; quantity: number; unitPrice: number; amount: number }[]; payments: { method: PaymentMethod; amount: number; reference: string | null }[]; total: number };
type SalePayload = {
  ticketId: string;
  soldAt: string;
  items: { product_id: number; quantity: number; unit_price: number; discount: number }[];
  payments: { payment_method: PaymentMethod; amount: number; payment_reference: string | null; idempotency_key: string }[];
  terminalId: number | null;
  shiftId: number | null;
};

const money = (value: number) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value);
const qty = (value: number) => new Intl.NumberFormat("en-US", { maximumFractionDigits: 3 }).format(value);
const methodLabels: Record<PaymentMethod, string> = {
  cash: "Efectivo", card: "Tarjeta", bank_transfer: "Transferencia bancaria",
  mobile_wallet: "Billetera móvil", other: "Otro medio",
};
const newPayment = (): PaymentLine => ({ id: `pay-${Date.now()}-${Math.random().toString(36).slice(2)}`, method: "cash", amount: "", reference: "" });

export function SalesPage({ principal, branches, selectedBranchId }: {
  principal: Principal; branches: Branch[]; selectedBranchId: number | "all";
}) {
  const [branchId, setBranchId] = useState<number | "">(selectedBranchId === "all" ? "" : selectedBranchId);
  const [products, setProducts] = useState<Product[]>([]);
  const [cart, setCart] = useState<CartLine[]>([]);
  const [search, setSearch] = useState("");
  const [ticketId, setTicketId] = useState(() => `PRI-${Date.now()}`);
  const [soldAt, setSoldAt] = useState(() => new Date().toISOString());
  const [payments, setPayments] = useState<PaymentLine[]>([newPayment()]);
  const [terminals, setTerminals] = useState<Terminal[]>([]);
  const [shifts, setShifts] = useState<CashShift[]>([]);
  const [terminalId, setTerminalId] = useState<number | "">("");
  const [openingTerminalId, setOpeningTerminalId] = useState<number | "">("");
  const [shiftId, setShiftId] = useState<number | "">("");
  const [openingFloat, setOpeningFloat] = useState("0.00");
  const [openingNote, setOpeningNote] = useState("");
  const [countedCash, setCountedCash] = useState("");
  const [closingNote, setClosingNote] = useState("");
  const [shiftBusy, setShiftBusy] = useState(false);
  const [pendingPayload, setPendingPayload] = useState<SalePayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [lastReceipt, setLastReceipt] = useState<SaleReceipt | null>(null);

  useEffect(() => {
    if (selectedBranchId !== "all") {
      setBranchId(selectedBranchId);
      setCart([]);
      setPayments([newPayment()]);
      setPendingPayload(null);
      void loadProducts(selectedBranchId);
    }
  }, [selectedBranchId]);

  const branch = branches.find(item => item.id === branchId);
  const canCreate = !!branch && can(principal, "sales.create", { branchId: branch.id })
    && can(principal, "inventory.sale_post", { branchId: branch.id });
  const canOpenShift = !!branch && can(principal, "sales.create", { branchId: branch.id });
  const canCloseShift = !!branch && can(principal, "sales.update", { branchId: branch.id });
  const selectedShift = shifts.find(item => item.id === shiftId) ?? null;
  const total = useMemo(() => cart.reduce((sum, line) => sum + line.product.price * line.quantity, 0), [cart]);
  const paymentTotal = useMemo(() => payments.reduce((sum, line) => {
    const amount = Number(line.amount);
    return sum + (line.amount === "" && payments.length === 1 ? total : Number.isFinite(amount) ? amount : 0);
  }, 0), [payments]);
  const paymentIsValid = payments.length > 0 && payments.length <= 10
    && payments.every(line => {
      const amount = line.amount.trim() === "" && payments.length === 1 ? total : Number(line.amount);
      return Number.isFinite(amount) && amount > 0;
    })
    && Math.round(paymentTotal * 100) === Math.round(total * 100);
  const hasCash = payments.some(line => line.method === "cash");
  const filtered = useMemo(() => {
    const term = search.trim().toLocaleLowerCase();
    return products.filter(product => !term || [product.name, product.sku ?? ""].some(value => value.toLocaleLowerCase().includes(term)));
  }, [products, search]);

  async function loadProducts(targetBranchId: number) {
    if (!supabase) { setError("La conexión de PRI no está configurada."); return; }
    setLoading(true); setError(""); setNotice("");
    try {
      const [productResult, stockResult, priceResult, terminalResult, shiftResult] = await Promise.all([
        supabase.from("products").select("id,sku,name,unit,is_active").eq("supermarket_id", targetBranchId).eq("is_active", true).order("name").limit(2000),
        supabase.from("inventory").select("product_id,stock_quantity").eq("supermarket_id", targetBranchId).limit(5000),
        supabase.from("price_history").select("product_id,price,recorded_at,id").eq("supermarket_id", targetBranchId).order("recorded_at", { ascending: false }).order("id", { ascending: false }).limit(10000),
        supabase.from("pos_terminals").select("id,terminal_code,terminal_name").eq("supermarket_id", targetBranchId).eq("is_active", true).order("terminal_name"),
        supabase.from("pos_cash_shifts").select("id,terminal_id,opened_at,opening_float").eq("supermarket_id", targetBranchId).eq("status", "open").order("opened_at", { ascending: false }),
      ]);
      if (productResult.error) throw productResult.error;
      if (stockResult.error) throw stockResult.error;
      if (priceResult.error) throw priceResult.error;
      if (terminalResult.error) throw terminalResult.error;
      if (shiftResult.error) throw shiftResult.error;
      const stock = new Map<number, number>();
      for (const row of stockResult.data ?? []) if (!stock.has(row.product_id)) stock.set(row.product_id, Number(row.stock_quantity ?? 0));
      const prices = new Map<number, number>();
      for (const row of priceResult.data ?? []) if (!prices.has(row.product_id)) prices.set(row.product_id, Number(row.price));
      setProducts((productResult.data ?? []).flatMap(row => {
        const price = prices.get(row.id);
        if (price == null || !Number.isFinite(price) || price <= 0) return [];
        return [{ id: row.id, sku: row.sku, name: row.name, unit: row.unit, price, stock: stock.get(row.id) ?? 0 }];
      }));
      const terminalRows = (terminalResult.data ?? []) as Terminal[];
      const shiftRows = (shiftResult.data ?? []).map(row => ({ ...row, opening_float: Number(row.opening_float ?? 0) })) as CashShift[];
      setTerminals(terminalRows);
      setShifts(shiftRows);
      const onlyShift = shiftRows.length === 1 ? shiftRows[0] : null;
      const availableTerminal = terminalRows.find(item => !shiftRows.some(shift => shift.terminal_id === item.id));
      setShiftId(onlyShift?.id ?? "");
      setTerminalId(onlyShift?.terminal_id ?? (terminalRows.length === 1 ? terminalRows[0].id : ""));
      setOpeningTerminalId(availableTerminal?.id ?? "");
      let saved: string | null = null;
      try { saved = sessionStorage.getItem(`pri:pos:pending:${targetBranchId}`); } catch { /* El POS sigue disponible sin persistencia de sesión. */ }
      let restored: SalePayload | null = null;
      if (saved) {
        try {
          const candidate = JSON.parse(saved) as SalePayload;
          if (candidate && typeof candidate.ticketId === "string" && Array.isArray(candidate.items) && Array.isArray(candidate.payments)) restored = candidate;
        } catch { try { sessionStorage.removeItem(`pri:pos:pending:${targetBranchId}`); } catch { /* Ignorar almacenamiento no disponible. */ } }
      }
      if (restored) {
        const productById = new Map((productResult.data ?? []).flatMap(row => {
          const price = prices.get(row.id);
          if (price == null || !Number.isFinite(price) || price <= 0) return [];
          return [[row.id, { id: row.id, sku: row.sku, name: row.name, unit: row.unit, price, stock: stock.get(row.id) ?? 0 }] as const];
        }));
        setCart(restored.items.flatMap(item => {
          const product = productById.get(item.product_id);
          return product ? [{ product, quantity: item.quantity }] : [];
        }));
        setPayments(restored.payments.map(payment => ({ id: newPayment().id, method: payment.payment_method, amount: String(payment.amount), reference: payment.payment_reference ?? "" })));
        setPendingPayload(restored);
        setTicketId(restored.ticketId);
        setSoldAt(restored.soldAt);
        setTerminalId(restored.terminalId ?? "");
        setShiftId(restored.shiftId ?? "");
      } else {
        setCart([]);
        setPayments([newPayment()]);
        setPendingPayload(null);
      }
    } catch (err) {
      const detail = err instanceof Error ? err.message : "Error desconocido";
      setError(`No se pudo cargar el POS de esta sucursal: ${detail}`);
      setProducts([]);
      setTerminals([]);
      setShifts([]);
    } finally { setLoading(false); }
  }

  function add(product: Product) {
    if (!canCreate || product.stock <= 0 || pendingPayload) return;
    setCart(current => {
      const found = current.find(line => line.product.id === product.id);
      if (found) return current.map(line => line.product.id === product.id
        ? { ...line, quantity: Math.min(line.quantity + 1, product.stock) } : line);
      return [...current, { product, quantity: 1 }];
    });
  }
  function changeQuantity(productId: number, next: number) {
    if (pendingPayload) return;
    setCart(current => current.flatMap(line => {
      if (line.product.id !== productId) return [line];
      if (next <= 0) return [];
      return [{ ...line, quantity: Math.min(Number(next.toFixed(3)), line.product.stock) }];
    }));
  }
  function updatePayment(id: string, patch: Partial<PaymentLine>) {
    if (pendingPayload) return;
    setPayments(current => current.map(line => line.id === id ? { ...line, ...patch } : line));
  }
  function addPayment() {
    if (pendingPayload || payments.length >= 10) return;
    setPayments(current => [...current.map((line, index) => index === 0 && !line.amount ? { ...line, amount: total.toFixed(2) } : line), newPayment()]);
  }
  function removePayment(id: string) {
    if (pendingPayload || payments.length <= 1) return;
    setPayments(current => current.filter(line => line.id !== id));
  }

  async function openShift() {
    if (!supabase || !branch || !openingTerminalId || !canOpenShift || shiftBusy || pendingPayload) return;
    const float = Number(openingFloat);
    if (!Number.isFinite(float) || float < 0) { setError("El fondo inicial debe ser un importe igual o mayor que cero."); return; }
    setShiftBusy(true); setError(""); setNotice("");
    try {
      const { data, error: rpcError } = await supabase.rpc("pri_open_pos_shift", {
        p_supermarket_id: branch.id,
        p_terminal_id: openingTerminalId,
        p_opening_float: float,
        p_opening_note: openingNote.trim() || null,
      });
      if (rpcError) throw rpcError;
      const result = (Array.isArray(data) ? data[0] : data) as { shift_id?: number; status?: string } | null;
      await loadProducts(branch.id);
      if (result?.shift_id) {
        setShiftId(result.shift_id);
        setTerminalId(openingTerminalId);
        setCountedCash(openingFloat || "0.00");
      }
      setOpeningNote("");
      setNotice(result?.shift_id ? `Turno #${result.shift_id} abierto correctamente. La caja ya puede recibir pagos en efectivo.` : "Turno de caja abierto correctamente.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo abrir el turno de caja.");
    } finally { setShiftBusy(false); }
  }

  async function closeShift() {
    if (!supabase || !branch || !selectedShift || !canCloseShift || shiftBusy || pendingPayload) return;
    const counted = Number(countedCash);
    if (countedCash.trim() === "" || !Number.isFinite(counted) || counted < 0) {
      setError("Introduce el efectivo contado; puede ser cero, pero no puede quedar vacío.");
      return;
    }
    setShiftBusy(true); setError(""); setNotice("");
    try {
      const { data, error: rpcError } = await supabase.rpc("pri_close_pos_shift", {
        p_supermarket_id: branch.id,
        p_shift_id: selectedShift.id,
        p_counted_cash: counted,
        p_closing_note: closingNote.trim() || null,
      });
      if (rpcError) throw rpcError;
      const result = (Array.isArray(data) ? data[0] : data) as { shift_id?: number; expected_cash?: number; counted_cash?: number; cash_difference?: number; status?: string } | null;
      await loadProducts(branch.id);
      setShiftId("");
      setClosingNote("");
      setCountedCash("");
      setNotice(result
        ? `Turno #${selectedShift.id} cerrado. Efectivo esperado: ${money(Number(result.expected_cash ?? 0))}; contado: ${money(Number(result.counted_cash ?? counted))}; diferencia: ${money(Number(result.cash_difference ?? 0))}.`
        : `Turno #${selectedShift.id} cerrado correctamente.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo cerrar el turno de caja.");
    } finally { setShiftBusy(false); }
  }

  function createPayload(): SalePayload | null {
    if (!branch || !cart.length || !ticketId.trim() || !paymentIsValid) return null;
    if (hasCash && !shiftId) {
      setError("Los pagos en efectivo requieren un turno de caja abierto. Abre o selecciona un turno antes de confirmar.");
      return null;
    }
    const selectedShift = shifts.find(item => item.id === shiftId);
    const effectiveTerminal = terminalId || selectedShift?.terminal_id || null;
    if (selectedShift && effectiveTerminal !== selectedShift.terminal_id) {
      setError("La terminal seleccionada no corresponde al turno de caja elegido.");
      return null;
    }
    return {
      ticketId: ticketId.trim(),
      soldAt,
      items: cart.map(line => ({ product_id: line.product.id, quantity: line.quantity, unit_price: line.product.price, discount: 0 })),
      payments: payments.map((line, index) => ({
        payment_method: line.method,
        amount: Number(line.amount || (payments.length === 1 ? total.toFixed(2) : "0")),
        payment_reference: line.reference.trim() || null,
        idempotency_key: `PAY:${index + 1}:${ticketId.trim().slice(-140)}`,
      })),
      terminalId: effectiveTerminal,
      shiftId: shiftId || null,
    };
  }

  async function postSale() {
    if (!supabase || !branch || !canCreate || (!cart.length && !pendingPayload) || saving) return;
    let payload = pendingPayload;
    if (!payload) {
      if (!paymentIsValid) { setError("Los importes de pago deben ser positivos y sumar exactamente el total del ticket."); return; }
      payload = createPayload();
      if (!payload) return;
      setPendingPayload(payload);
      try { sessionStorage.setItem(`pri:pos:pending:${branch.id}`, JSON.stringify(payload)); } catch { /* La protección en memoria sigue activa si el almacenamiento está bloqueado. */ }
    }
    setSaving(true); setError(""); setNotice("");
    try {
      const { data, error: rpcError } = await supabase.rpc("pri_create_pos_sale_with_payments", {
        p_supermarket_id: branch.id,
        p_external_id: payload.ticketId,
        p_sold_at: payload.soldAt,
        p_items: payload.items,
        p_payments: payload.payments,
        p_terminal_id: payload.terminalId,
        p_shift_id: payload.shiftId,
        p_receipt_number: null,
      });
      if (rpcError) {
        // Mantener el payload y el mismo ticket: un error de red/RPC no demuestra
        // que la transacción no se haya confirmado en el servidor.
        throw new Error(rpcError.message || "La base de datos no confirmó la venta.");
      }
      const result = (Array.isArray(data) ? data[0] : data) as { sale_id?: number; duplicate?: boolean; total_amount?: number; payment_entries?: number } | null;
      if (!result || typeof result.sale_id !== "number") throw new Error("Respuesta de confirmación no válida.");
      const successMessage = result.duplicate
        ? `El ticket #${result.sale_id} ya estaba registrado con los mismos pagos. No se volvió a descontar inventario ni se duplicaron pagos.`
        : `Venta #${result.sale_id} confirmada por ${money(Number(result.total_amount ?? total))}. ${result.payment_entries ?? payload.payments.length} pago(s) registrados e inventario actualizado en la misma transacción.`;
      setLastReceipt({
        saleId: result.sale_id,
        ticketId: payload.ticketId,
        soldAt: payload.soldAt,
        branchName: branch.name,
        items: cart.map(line => ({ name: line.product.name, sku: line.product.sku, quantity: line.quantity, unitPrice: line.product.price, amount: line.quantity * line.product.price })),
        payments: payload.payments.map(line => ({ method: line.payment_method, amount: line.amount, reference: line.payment_reference })),
        total: Number(result.total_amount ?? total),
      });
      try { sessionStorage.removeItem(`pri:pos:pending:${branch.id}`); } catch { /* No impedir el cierre de un cobro confirmado. */ }
      setCart([]);
      setPayments([newPayment()]);
      setPendingPayload(null);
      setTicketId(`PRI-${Date.now()}`);
      setSoldAt(new Date().toISOString());
      await loadProducts(branch.id);
      setNotice(successMessage);
    } catch (err) {
      const message = err instanceof Error ? err.message : "";
      setError(message.toLowerCase().includes("function") || message.toLowerCase().includes("schema cache")
        ? "El servicio POS con pagos aún no está disponible en esta base de datos. No generes otro ticket; conserva el identificador y solicita revisión."
        : message && message !== "Respuesta de confirmación no válida."
          ? message
          : "No se pudo confirmar la respuesta del servidor. El ticket podría haberse registrado; conserva este identificador y reintenta con el mismo contenido. PRI comprobará la venta y sus pagos sin descontar inventario dos veces.");
    } finally { setSaving(false); }
  }

  return <div className="content pos-page">
    <div className="welcome-row"><div><div className="eyebrow">OPERACIONES</div><h1>Punto de venta</h1><p>Registra tickets, cobra y descuenta existencias de forma atómica por sucursal.</p></div></div>
    <section className="panel pos-terminal">
      <div className="panel-head pos-terminal__header"><div><h3>Terminal de venta</h3><p>Selecciona una sucursal para cargar su catálogo, precios y caja.</p></div>
        <button className="outline-btn" type="button" onClick={() => branchId && void loadProducts(branchId)} disabled={!branchId || loading || !!pendingPayload}><RefreshCw size={15}/> Actualizar catálogo</button>
      </div>
      <div className="pos-form-grid pos-terminal__fields">
        <label className="pos-field"><span>Sucursal</span><select value={branchId} disabled={!!pendingPayload} onChange={event => { const value = Number(event.target.value); setBranchId(value || ""); setProducts([]); setCart([]); setPayments([newPayment()]); setPendingPayload(null); setNotice(""); setError(""); if (value) void loadProducts(value); }}><option value="">Selecciona una sucursal</option>{branches.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
        <label className="field"><span>Identificador del ticket</span><input value={pendingPayload?.ticketId ?? ticketId} maxLength={160} disabled={!!pendingPayload} onChange={event => { setTicketId(event.target.value); setSoldAt(new Date().toISOString()); }} /></label>
        <label className="pos-field"><span>Terminal / caja</span><select value={terminalId} disabled={!!pendingPayload} onChange={event => { const value = event.target.value ? Number(event.target.value) : ""; setTerminalId(value); const activeShift = shifts.find(item => item.id === shiftId); if (activeShift && activeShift.terminal_id !== value) setShiftId(""); }}><option value="">Sin terminal asignada</option>{terminals.map(item => <option key={item.id} value={item.id}>{item.terminal_name} · {item.terminal_code}</option>)}</select></label>
        <label className="pos-field"><span>Turno de caja abierto</span><select value={shiftId} disabled={!!pendingPayload} onChange={event => { const value = event.target.value ? Number(event.target.value) : ""; setShiftId(value); const shift = shifts.find(item => item.id === value); if (shift) setTerminalId(shift.terminal_id); }}><option value="">No seleccionar turno</option>{shifts.map(item => <option key={item.id} value={item.id}>Turno #{item.id} · {new Date(item.opened_at).toLocaleString("es-PA")} · Fondo {money(item.opening_float)}</option>)}</select></label>
      </div>
      {branch && !canCreate && <p className="muted">Tu rol tiene acceso de consulta, pero no cuenta con los permisos simultáneos sales.create e inventory.sale_post para confirmar ventas.</p>}
      {branch && <div className="pos-shift-manager">
        <div className="pos-shift-manager__heading"><div><h4><Banknote size={18}/> Gestión de caja</h4><p>Abre el turno antes de recibir efectivo y realiza el arqueo al terminar.</p></div><span className={shifts.length ? "is-open" : "is-closed"}>{shifts.length ? `${shifts.length} turno(s) abierto(s)` : "Sin turnos abiertos"}</span></div>
        {shifts.length > 0 && <div className="pos-shift-active-list">{shifts.map(item => {
          const terminal = terminals.find(option => option.id === item.terminal_id);
          return <button key={item.id} type="button" className={shiftId === item.id ? "pos-shift-active is-selected" : "pos-shift-active"} disabled={!!pendingPayload} onClick={() => { setShiftId(item.id); setTerminalId(item.terminal_id); setCountedCash(String(item.opening_float)); }}>
            <span><strong>Turno #{item.id}</strong><small>{terminal?.terminal_name ?? "Terminal"} · {new Date(item.opened_at).toLocaleString("es-PA")}</small></span><b>Fondo {money(item.opening_float)}</b>
          </button>;
        })}</div>}
        <div className="pos-shift-manager__forms">
          {canOpenShift && <form className="pos-shift-form" onSubmit={event => { event.preventDefault(); void openShift(); }}>
            <div className="pos-shift-form__title"><Unlock size={17}/><div><strong>Abrir turno</strong><small>Registra el fondo inicial disponible en la caja.</small></div></div>
            <label className="pos-field"><span>Terminal / caja</span><select value={openingTerminalId} disabled={!!pendingPayload || shiftBusy || !terminals.some(item => !shifts.some(shift => shift.terminal_id === item.id))} onChange={event => setOpeningTerminalId(event.target.value ? Number(event.target.value) : "")}><option value="">{terminals.some(item => !shifts.some(shift => shift.terminal_id === item.id)) ? "Selecciona una terminal disponible" : "No hay terminales disponibles"}</option>{terminals.filter(item => !shifts.some(shift => shift.terminal_id === item.id)).map(item => <option key={item.id} value={item.id}>{item.terminal_name} · {item.terminal_code}</option>)}</select></label>
            <label className="pos-field"><span>Fondo inicial (USD)</span><input type="text" inputMode="decimal" value={formatNumericInput(openingFloat)} disabled={!!pendingPayload || shiftBusy} onChange={event => setOpeningFloat(normalizeNumericInput(event.target.value))}/></label>
            <label className="pos-field pos-shift-form__wide"><span>Nota de apertura (opcional)</span><input value={openingNote} maxLength={500} disabled={!!pendingPayload || shiftBusy} placeholder="Observaciones del fondo inicial" onChange={event => setOpeningNote(event.target.value)}/></label>
            <button className="outline-btn" type="submit" disabled={!openingTerminalId || shifts.some(item => item.terminal_id === openingTerminalId) || !canOpenShift || shiftBusy || !!pendingPayload}>{shiftBusy ? "Procesando…" : "Abrir turno de caja"}</button>
          </form>}
          {canCloseShift && <form className="pos-shift-form" onSubmit={event => { event.preventDefault(); void closeShift(); }}>
            <div className="pos-shift-form__title"><Lock size={17}/><div><strong>Cerrar turno y arqueo</strong><small>Selecciona un turno abierto y registra el efectivo contado.</small></div></div>
            <label className="pos-field"><span>Turno que se cerrará</span><select value={shiftId} disabled={!shifts.length || !!pendingPayload || shiftBusy} onChange={event => { const value = event.target.value ? Number(event.target.value) : ""; setShiftId(value); const shift = shifts.find(item => item.id === value); if (shift) { setTerminalId(shift.terminal_id); setCountedCash(String(shift.opening_float)); } }}><option value="">Selecciona un turno</option>{shifts.map(item => <option key={item.id} value={item.id}>Turno #{item.id} · {new Date(item.opened_at).toLocaleString("es-PA")}</option>)}</select></label>
            <label className="pos-field"><span>Efectivo contado (USD)</span><input type="text" inputMode="decimal" value={formatNumericInput(countedCash)} disabled={!selectedShift || !!pendingPayload || shiftBusy} placeholder="0.00" onChange={event => setCountedCash(normalizeNumericInput(event.target.value))}/></label>
            <label className="pos-field pos-shift-form__wide"><span>Nota de cierre (opcional)</span><input value={closingNote} maxLength={500} disabled={!selectedShift || !!pendingPayload || shiftBusy} placeholder="Observaciones del arqueo" onChange={event => setClosingNote(event.target.value)}/></label>
            <button className="outline-btn pos-shift-close" type="submit" disabled={!selectedShift || countedCash.trim() === "" || shiftBusy || !!pendingPayload}>{shiftBusy ? "Procesando…" : "Cerrar turno y registrar arqueo"}</button>
          </form>}
        </div>
        {!canOpenShift && !canCloseShift && <p className="muted">Tu rol puede consultar la caja, pero no tiene permisos para abrir o cerrar turnos.</p>}
      </div>}
    </section>
    {error && <div className="notice pos-error">{error}</div>}
    {notice && <div className="notice pos-success">{notice}</div>}
    {lastReceipt && <section className="panel pos-receipt" aria-label="Comprobante de venta">
      <div className="pos-receipt__head"><div><span>COMPROBANTE DE VENTA</span><h3>Venta #{lastReceipt.saleId}</h3><p>{lastReceipt.branchName} · {new Date(lastReceipt.soldAt).toLocaleString("es-PA")}</p></div><div className="pos-receipt__actions"><button type="button" className="outline-btn" onClick={() => window.print()}><Printer size={16}/> Imprimir ticket</button><button type="button" className="icon-btn" aria-label="Cerrar comprobante" onClick={() => setLastReceipt(null)}><X size={17}/></button></div></div>
      <p className="pos-receipt__code">Identificador: <strong>{lastReceipt.ticketId}</strong></p>
      <div className="pos-receipt__items">{lastReceipt.items.map((item,index) => <div className="pos-receipt__item" key={`${item.sku ?? item.name}-${index}`}><span><strong>{item.name}</strong><small>{qty(item.quantity)} × {money(item.unitPrice)}</small></span><b>{money(item.amount)}</b></div>)}</div>
      <div className="pos-receipt__payments"><strong>Pagos</strong>{lastReceipt.payments.map((payment,index) => <div key={index}><span>{methodLabels[payment.method]}{payment.reference ? ` · ${payment.reference}` : ""}</span><b>{money(payment.amount)}</b></div>)}</div>
      <div className="pos-receipt__total"><span>TOTAL PAGADO</span><strong>{money(lastReceipt.total)}</strong></div>
    </section>}
    <div className="pos-workspace">
      <section className="panel pos-catalog">
        <div className="panel-head"><div><h3>Catálogo disponible</h3><p>Solo productos con precio vigente.</p></div><span>{products.length} productos</span></div>
        <input aria-label="Buscar producto" placeholder="Buscar por nombre o SKU…" value={search} onChange={event => setSearch(event.target.value)} />
        {!branchId ? <p className="muted">Selecciona una sucursal para comenzar.</p> : loading ? <p className="muted">Cargando catálogo…</p> : <div className="pos-table-wrap"><table><thead><tr><th>Producto</th><th>Precio</th><th>Stock</th><th></th></tr></thead><tbody>
          {filtered.map(product => <tr key={product.id}><td><b>{product.name}</b><small>{product.sku || "Sin SKU"}</small></td><td>{money(product.price)}</td><td>{qty(product.stock)} {product.unit || ""}</td><td><button className="icon-btn" aria-label={`Agregar ${product.name}`} disabled={!canCreate || product.stock <= 0 || !!pendingPayload} onClick={() => add(product)}><Plus size={17}/></button></td></tr>)}
          {!filtered.length && <tr><td colSpan={4}>{products.length === 0 ? "Esta sucursal no tiene productos activos con precio vigente. Selecciona otra sucursal o carga su catálogo, inventario y precios." : "No hay productos que coincidan con la búsqueda."}</td></tr>}
        </tbody></table></div>}
      </section>
      <section className="panel pos-ticket">
        <div className="panel-head pos-ticket__header"><div><h3><ShoppingCart size={17}/> Ticket actual</h3><p>{cart.length} líneas · {branch?.name ?? "Sin sucursal"}</p></div></div>
        {!cart.length ? <p className="muted">Agrega productos desde el catálogo para preparar la venta.</p> : <div className="table-wrap"><table><thead><tr><th>Producto</th><th>Cantidad</th><th>Importe</th><th></th></tr></thead><tbody>
          {cart.map(line => <tr key={line.product.id}><td>{line.product.name}<small>{money(line.product.price)} c/u</small></td><td><div className="pos-row-actions"><button className="icon-btn" disabled={!!pendingPayload} onClick={() => changeQuantity(line.product.id, line.quantity - 1)}><Minus size={14}/></button><b>{qty(line.quantity)}</b><button className="icon-btn" disabled={!!pendingPayload || line.quantity >= line.product.stock} onClick={() => changeQuantity(line.product.id, line.quantity + 1)}><Plus size={14}/></button></div></td><td>{money(line.quantity * line.product.price)}</td><td><button className="icon-btn" aria-label="Quitar producto" disabled={!!pendingPayload} onClick={() => changeQuantity(line.product.id, 0)}><Trash2 size={15}/></button></td></tr>)}
        </tbody></table></div>}
        <div className="pos-ticket__total"><span>Total del ticket</span><strong>{money(total)}</strong></div>
        <div className="pos-payment-section">
          <div className="pos-payment-heading"><div><h4><CreditCard size={17}/> Métodos de pago</h4><p>Un pago o combinación de varios medios. La suma debe coincidir con el total.</p></div><button className="outline-btn" type="button" onClick={addPayment} disabled={!!pendingPayload || payments.length >= 10 || !cart.length}><Plus size={15}/> Añadir pago</button></div>
          {payments.map(line => <div className="pos-payment-row" key={line.id}>
            <label className="pos-field"><span>Método de pago</span><select value={line.method} disabled={!!pendingPayload} onChange={event => updatePayment(line.id, { method: event.target.value as PaymentMethod })}>{Object.entries(methodLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
            <label className="pos-field"><span>Importe</span><input type="text" inputMode="decimal" value={formatNumericInput(line.amount || (payments.length === 1 ? total.toFixed(2) : ""))} disabled={!!pendingPayload} placeholder="0.00" onChange={event => updatePayment(line.id, { amount: normalizeNumericInput(event.target.value) })}/></label>
            <label className="pos-field"><span>Referencia</span><input value={line.reference} disabled={!!pendingPayload} placeholder="Solo si aplica" aria-label="Referencia de pago (opcional)" onChange={event => updatePayment(line.id, { reference: event.target.value })}/></label>
            <button className="icon-btn pos-payment-remove" type="button" aria-label="Quitar forma de pago" disabled={!!pendingPayload || payments.length <= 1} onClick={() => removePayment(line.id)}><Trash2 size={16}/></button>
          </div>)}
          <div className={`pos-payment-summary ${paymentIsValid ? "is-valid" : "is-invalid"}`}><span>Pagado: {money(paymentTotal)} / {money(total)}</span><strong>{paymentIsValid ? "Importe cuadrado" : money(total - paymentTotal) + " por completar"}</strong></div>
          {hasCash && !shiftId && <p className="pos-payment-warning">El efectivo requiere un turno de caja abierto. Selecciónalo arriba antes de confirmar.</p>}
        </div>
        <button className="primary-btn pos-ticket__confirm" type="button" disabled={!canCreate || (!cart.length && !pendingPayload) || saving || (!pendingPayload && (!paymentIsValid || (hasCash && !shiftId)))} onClick={() => void postSale()}>{saving ? "Confirmando venta y pagos…" : pendingPayload ? "Reintentar con el mismo ticket" : "Confirmar venta y descontar inventario"}</button>
        <p className="muted pos-ticket__note">La venta, sus líneas, los pagos y los movimientos de inventario se registran en una sola transacción. Si la respuesta se pierde, PRI conserva el mismo identificador y el mismo contenido para reintentar sin duplicar la operación.</p>
      </section>
    </div>
    <SalesHistory principal={principal} branchId={branchId} branchName={branch?.name ?? "Sucursal"} shiftId={shiftId} />
  </div>;
}
