import { useCallback, useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, Eye, Printer, RefreshCw, Search, X } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Principal } from "../lib/workspace";

type SaleStatus = "completed" | "partially_refunded" | "refunded" | "voided";
type SaleRow = {
  id: number; external_id: string | null; sold_at: string; total_amount: number;
  source: string | null; receipt_number: string | null; status: SaleStatus;
  terminal_id: number | null; shift_id: number | null; cashier_id: string | null;
};
type SaleLine = {
  id: number; product_id: number; quantity: number; unit_price: number; discount: number;
};
type ProductInfo = { id: number; name: string; sku: string | null; unit: string | null };
type Payment = { id: number; payment_method: string; amount: number; payment_reference: string | null; paid_at: string | null };
type Refund = { id: number; external_id: string; reason: string; status: string; refunded_total: number; created_at: string };
type RefundLine = { sale_item_id: number; quantity: number };
type RefundPayment = { payment_method: string; amount: number; payment_reference: string | null };
type SaleDetail = { sale: SaleRow; items: SaleLine[]; products: ProductInfo[]; payments: Payment[]; refunds: Refund[]; refundLines: RefundLine[]; refundPayments: RefundPayment[] };

const money = (value: number) => new Intl.NumberFormat("es-PA", { style: "currency", currency: "USD" }).format(value);
const dateTime = (value: string) => new Date(value).toLocaleString("es-PA", { dateStyle: "medium", timeStyle: "short" });
const paymentNames: Record<string, string> = {
  cash: "Efectivo", card: "Tarjeta", bank_transfer: "Transferencia bancaria",
  mobile_wallet: "Billetera móvil", other: "Otro medio",
};
const statusNames: Record<SaleStatus, string> = {
  completed: "Completada", partially_refunded: "Devolución parcial",
  refunded: "Reembolsada", voided: "Anulada",
};

export function SalesHistory({ principal, branchId, branchName }: {
  principal: Principal; branchId: number | ""; branchName: string;
}) {
  const [rows, setRows] = useState<SaleRow[]>([]);
  const [totalRows, setTotalRows] = useState(0);
  const [page, setPage] = useState(0);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [detail, setDetail] = useState<SaleDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const pageSize = 50;
  const allowed = !!branchId && can(principal, "sales.read", { branchId });

  const load = useCallback(async () => {
    if (!supabase || !branchId || !allowed) { setRows([]); setTotalRows(0); return; }
    setLoading(true); setError("");
    try {
      let query = supabase.from("sales")
        .select("id,external_id,sold_at,total_amount,source,receipt_number,status,terminal_id,shift_id,cashier_id", { count: "exact" })
        .eq("supermarket_id", branchId)
        .order("sold_at", { ascending: false })
        .order("id", { ascending: false });
      if (status !== "all") query = query.eq("status", status);
      if (from) query = query.gte("sold_at", new Date(`${from}T00:00:00`).toISOString());
      if (to) query = query.lte("sold_at", new Date(`${to}T23:59:59.999`).toISOString());
      const term = search.trim().replace(/[(),.%]/g, " ");
      if (term) {
        const clauses = [`external_id.ilike.%${term}%`, `receipt_number.ilike.%${term}%`];
        if (/^\\d+$/.test(term)) clauses.push(`id.eq.${term}`);
        query = query.or(clauses.join(","));
      }
      const { data, count, error: queryError } = await query.range(page * pageSize, (page + 1) * pageSize - 1);
      if (queryError) throw queryError;
      setRows((data ?? []).map(row => ({ ...row, total_amount: Number(row.total_amount ?? 0) })) as SaleRow[]);
      setTotalRows(count ?? 0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo cargar el historial de ventas.");
      setRows([]); setTotalRows(0);
    } finally { setLoading(false); }
  }, [branchId, allowed, status, from, to, search, page]);

  useEffect(() => { void load(); }, [load]);

  async function openDetail(sale: SaleRow) {
    if (!supabase || !branchId || !allowed) return;
    setDetailLoading(true); setError("");
    try {
      const [itemResult, paymentResult, refundResult] = await Promise.all([
        supabase.from("sale_items").select("id,product_id,quantity,unit_price,discount")
          .eq("supermarket_id", branchId).eq("sale_id", sale.id).order("id"),
        supabase.from("sale_payments").select("id,payment_method,amount,payment_reference,paid_at")
          .eq("supermarket_id", branchId).eq("sale_id", sale.id).order("id"),
        supabase.from("pos_sale_refunds").select("id,external_id,reason,status,refunded_total,created_at")
          .eq("supermarket_id", branchId).eq("sale_id", sale.id).order("created_at", { ascending: false }),
      ]);
      if (itemResult.error) throw itemResult.error;
      if (paymentResult.error) throw paymentResult.error;
      if (refundResult.error) throw refundResult.error;
      const items = (itemResult.data ?? []).map(row => ({
        ...row, quantity: Number(row.quantity), unit_price: Number(row.unit_price), discount: Number(row.discount ?? 0),
      })) as SaleLine[];
      const productIds = [...new Set(items.map(item => item.product_id))];
      const refundRows = (refundResult.data ?? []).map(row => ({ ...row, refunded_total: Number(row.refunded_total ?? 0) })) as Refund[];
      const refundIds = refundRows.map(row => row.id);
      const [productResult, refundItemResult, refundPaymentResult] = await Promise.all([
        productIds.length ? supabase.from("products").select("id,name,sku,unit").in("id", productIds) : Promise.resolve({ data: [], error: null }),
        refundIds.length ? supabase.from("pos_sale_refund_items").select("sale_item_id,quantity").eq("supermarket_id", branchId).in("refund_id", refundIds) : Promise.resolve({ data: [], error: null }),
        refundIds.length ? supabase.from("pos_sale_refund_payments").select("payment_method,amount,payment_reference").eq("supermarket_id", branchId).in("refund_id", refundIds) : Promise.resolve({ data: [], error: null }),
      ]);
      if (productResult.error) throw productResult.error;
      if (refundItemResult.error) throw refundItemResult.error;
      if (refundPaymentResult.error) throw refundPaymentResult.error;
      setDetail({
        sale, items, products: (productResult.data ?? []) as ProductInfo[],
        payments: (paymentResult.data ?? []).map(row => ({ ...row, amount: Number(row.amount) })) as Payment[],
        refunds: refundRows,
        refundLines: (refundItemResult.data ?? []).map(row => ({ ...row, quantity: Number(row.quantity) })) as RefundLine[],
        refundPayments: (refundPaymentResult.data ?? []).map(row => ({ ...row, amount: Number(row.amount) })) as RefundPayment[],
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo abrir el detalle del ticket.");
    } finally { setDetailLoading(false); }
  }

  const productById = useMemo(() => new Map((detail?.products ?? []).map(product => [product.id, product])), [detail]);
  const refundedByItem = useMemo(() => {
    const map = new Map<number, number>();
    for (const line of detail?.refundLines ?? []) map.set(line.sale_item_id, (map.get(line.sale_item_id) ?? 0) + line.quantity);
    return map;
  }, [detail]);
  const pageCount = Math.max(1, Math.ceil(totalRows / pageSize));

  return <section className="panel sales-history">
    <div className="panel-head sales-history__heading">
      <div><h3>Historial de ventas y tickets</h3><p>Consulta comprobantes, líneas de venta, pagos y devoluciones de esta sucursal.</p></div>
      <button type="button" className="outline-btn" onClick={() => void load()} disabled={loading || !branchId}><RefreshCw size={15}/> Actualizar</button>
    </div>
    {!branchId ? <p className="muted">Selecciona una sucursal en la terminal para consultar sus tickets.</p> : !allowed ? <p className="muted">Tu perfil no tiene permiso para consultar ventas en esta sucursal.</p> : <>
      <div className="sales-history__filters">
        <label><span>Buscar ticket, recibo o ID</span><div className="sales-history__search"><Search size={16}/><input value={search} placeholder="Ej. PRI-100, recibo o 40" onChange={event => { setSearch(event.target.value); setPage(0); }}/></div></label>
        <label><span>Estado</span><select value={status} onChange={event => { setStatus(event.target.value); setPage(0); }}><option value="all">Todos los estados</option><option value="completed">Completadas</option><option value="partially_refunded">Devolución parcial</option><option value="refunded">Reembolsadas</option><option value="voided">Anuladas</option></select></label>
        <label><span>Desde</span><input type="date" value={from} onChange={event => { setFrom(event.target.value); setPage(0); }}/></label>
        <label><span>Hasta</span><input type="date" value={to} min={from || undefined} onChange={event => { setTo(event.target.value); setPage(0); }}/></label>
      </div>
      {error && <div className="notice pos-error" role="alert">{error}</div>}
      <div className="sales-history__meta"><span>{branchName}</span><strong>{totalRows.toLocaleString("es-PA")} tickets encontrados</strong></div>
      <div className="sales-history__table-wrap"><table><thead><tr><th>Venta / ticket</th><th>Fecha</th><th>Origen</th><th>Estado</th><th>Total</th><th></th></tr></thead><tbody>
        {loading ? <tr><td colSpan={6}>Cargando historial…</td></tr> : rows.map(sale => <tr key={sale.id}>
          <td><strong>#{sale.id}</strong><small>{sale.external_id || sale.receipt_number || "Sin identificador"}</small></td>
          <td>{dateTime(sale.sold_at)}</td><td>{sale.source || "POS"}</td>
          <td><span className={`sales-history__status status-${sale.status}`}>{statusNames[sale.status] ?? sale.status}</span></td>
          <td><strong>{money(sale.total_amount)}</strong></td>
          <td><button type="button" className="icon-btn" aria-label={`Ver ticket ${sale.id}`} onClick={() => void openDetail(sale)}><Eye size={16}/></button></td>
        </tr>)}
        {!loading && !rows.length && <tr><td colSpan={6}>No se encontraron ventas con estos filtros.</td></tr>}
      </tbody></table></div>
      <div className="sales-history__pagination"><span>Página {page + 1} de {pageCount}</span><div><button type="button" className="outline-btn" onClick={() => setPage(value => Math.max(0, value - 1))} disabled={page === 0 || loading}><ChevronLeft size={15}/> Anterior</button><button type="button" className="outline-btn" onClick={() => setPage(value => Math.min(pageCount - 1, value + 1))} disabled={page + 1 >= pageCount || loading}>Siguiente <ChevronRight size={15}/></button></div></div>
    </>}
    {detailLoading && <div className="sales-history__overlay"><div className="panel">Cargando detalle del ticket…</div></div>}
    {detail && <div className="sales-history__overlay" role="dialog" aria-modal="true" aria-label={`Detalle de venta ${detail.sale.id}`}>
      <section className="panel sales-history__detail">
        <div className="sales-history__detail-head"><div><span>DETALLE DE VENTA</span><h3>Ticket #{detail.sale.id}</h3><p>{branchName} · {dateTime(detail.sale.sold_at)}</p></div><div className="sales-history__detail-actions"><button type="button" className="outline-btn" onClick={() => window.print()}><Printer size={15}/> Imprimir</button><button type="button" className="icon-btn" aria-label="Cerrar detalle" onClick={() => setDetail(null)}><X size={17}/></button></div></div>
        <div className="sales-history__ticket-code"><b>Identificador:</b> {detail.sale.external_id || "—"} <span>Recibo: {detail.sale.receipt_number || "—"}</span></div>
        <div className="sales-history__detail-grid"><div><span>Estado</span><strong>{statusNames[detail.sale.status] ?? detail.sale.status}</strong></div><div><span>Origen</span><strong>{detail.sale.source || "POS"}</strong></div><div><span>Terminal</span><strong>{detail.sale.terminal_id ?? "—"}</strong></div><div><span>Turno de caja</span><strong>{detail.sale.shift_id ? `#${detail.sale.shift_id}` : "—"}</strong></div></div>
        <h4>Productos vendidos</h4>
        <div className="sales-history__table-wrap"><table><thead><tr><th>Producto</th><th>Cantidad</th><th>Precio unitario</th><th>Descuento</th><th>Importe</th></tr></thead><tbody>
          {detail.items.map(item => { const product = productById.get(item.product_id); const lineTotal = Math.max(0, item.quantity * item.unit_price - item.discount); return <tr key={item.id}><td><strong>{product?.name ?? `Producto #${item.product_id}`}</strong><small>{product?.sku || "Sin SKU"}</small></td><td>{item.quantity} {product?.unit || ""}</td><td>{money(item.unit_price)}</td><td>{money(item.discount)}</td><td>{money(lineTotal)}</td></tr>; })}
        </tbody></table></div>
        <h4>Pagos registrados</h4>
        <div className="sales-history__table-wrap"><table><thead><tr><th>Método</th><th>Referencia</th><th>Fecha</th><th>Importe</th></tr></thead><tbody>
          {detail.payments.map(payment => <tr key={payment.id}><td>{paymentNames[payment.payment_method] ?? payment.payment_method}</td><td>{payment.payment_reference || "—"}</td><td>{payment.paid_at ? dateTime(payment.paid_at) : "—"}</td><td>{money(payment.amount)}</td></tr>)}
          {!detail.payments.length && <tr><td colSpan={4}>Esta venta no tiene pagos registrados.</td></tr>}
        </tbody></table></div>
        {detail.refunds.length > 0 && <><h4>Devoluciones y anulaciones</h4><div className="sales-history__refunds">{detail.refunds.map(refund => <article key={refund.id}><div><strong>{refund.external_id}</strong><small>{dateTime(refund.created_at)} · {refund.reason}</small></div><b>{money(refund.refunded_total)}</b></article>)}</div></>}
        <div className="sales-history__grand-total"><span>Total original de la venta</span><strong>{money(detail.sale.total_amount)}</strong></div>
        <p className="sales-history__print-foot">PRI · PANAMA RETAIL INTELLIGENCE · {branchName}</p>
      </section>
    </div>}
  </section>;
}
