import { useEffect, useMemo, useState } from "react";
import { RefreshCw, Search, ShieldCheck } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type PriceRow = { id:number; supermarket_id:number; product_id:number; price:number; recorded_at:string; source:string|null };
type ProductRow = { id:number; supermarket_id:number; name:string; sku:string|null; barcode:string|null; is_active:boolean };
const localDateInput=()=>{const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`};
const money=(value:number)=>new Intl.NumberFormat("es-PA",{style:"currency",currency:"USD"}).format(value);
const dateLabel=(value:string)=>new Intl.DateTimeFormat("es-PA",{dateStyle:"medium",timeStyle:"short"}).format(new Date(value));

export function PricesPage({principal,branches}:{principal:Principal;branches:Branch[]}) {
  const allowed=useMemo(()=>branches.filter(b=>can(principal,"prices.read",{branchId:b.id})),[branches,principal]);
  const [branchId,setBranchId]=useState("all");
  const [search,setSearch]=useState("");
  const [rows,setRows]=useState<PriceRow[]>([]);
  const [products,setProducts]=useState<ProductRow[]>([]);
  const [loading,setLoading]=useState(true);
  const [error,setError]=useState("");
  const [fromDate,setFromDate]=useState(()=>{const d=new Date();d.setDate(d.getDate()-30);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`});
  const [toDate,setToDate]=useState(()=>localDateInput());
  const ids=useMemo(()=>allowed.filter(b=>branchId==="all"||String(b.id)===branchId).map(b=>b.id),[allowed,branchId]);
  const branchNames=useMemo(()=>new Map(allowed.map(b=>[b.id,b.name])),[allowed]);
  async function load(){
    if(!supabase){setError("La conexión de PRI no está configurada.");setRows([]);setProducts([]);setLoading(false);return}
    if(!ids.length){setRows([]);setProducts([]);setLoading(false);return}
    setLoading(true);setError("");
    const start=new Date(fromDate+"T00:00:00").toISOString();
    const end=new Date(toDate+"T23:59:59.999").toISOString();
    if(start>end){setError("El período seleccionado no es válido.");setLoading(false);return}
    const [history,catalog]=await Promise.all([
      supabase.from("price_history").select("id,supermarket_id,product_id,price,recorded_at,source").in("supermarket_id",ids).gte("recorded_at",start).lte("recorded_at",end).order("recorded_at",{ascending:false}).limit(5000),
      supabase.from("products").select("id,supermarket_id,name,sku,barcode,is_active").in("supermarket_id",ids).limit(50000)
    ]);
    if(history.error||catalog.error){setError("No se pudo consultar el historial de precios dentro del alcance autorizado.");setRows([]);setProducts([]);setLoading(false);return}
    setRows((history.data??[]) as PriceRow[]);setProducts((catalog.data??[]) as ProductRow[]);setLoading(false);
  }
  useEffect(()=>{void load()},[ids.join(","),fromDate,toDate]);
  const productMap=useMemo(()=>new Map(products.map(p=>[p.supermarket_id+":"+p.id,p])),[products]);
  const filtered=useMemo(()=>{const q=search.trim().toLocaleLowerCase();return rows.filter(r=>{const p=productMap.get(r.supermarket_id+":"+r.product_id);return !q||[p?.name,p?.sku,p?.barcode,r.source].some(v=>String(v??"").toLocaleLowerCase().includes(q))})},[rows,productMap,search]);
  const latest=new Map<string,PriceRow>();for(const row of rows){const key=row.supermarket_id+":"+row.product_id;if(!latest.has(key))latest.set(key,row)}
  return <section className="content products-page">
    <div className="welcome-row"><div><div className="eyebrow">OPERACIONES · RETAIL CORE</div><h1>Precios</h1><p>Consulta los cambios de precio registrados por sucursal y período.</p></div><div className="date-chip">{latest.size.toLocaleString("es-PA")} productos con cambios</div></div>
    <div className="security-strip"><ShieldCheck size={17}/><span>Consulta autenticada</span><b>·</b><span>Permiso prices.read</span><b>·</b><span>Alcance por sucursal</span></div>
    <div className="products-controls">
      <label className="branch-select-label"><span>Sucursal</span><select value={branchId} onChange={e=>setBranchId(e.target.value)}><option value="all">Todas las sucursales autorizadas</option>{allowed.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
      <label className="products-search"><Search size={17}/><input value={search} onChange={e=>setSearch(e.target.value)} placeholder="Buscar producto, SKU o fuente"/></label>
      <label className="field"><span>Desde</span><input type="date" value={fromDate} max={toDate} onChange={e=>setFromDate(e.target.value)}/></label>
      <label className="field"><span>Hasta</span><input type="date" value={toDate} min={fromDate} max={new Date().toISOString().slice(0,10)} onChange={e=>setToDate(e.target.value)}/></label>
      <button className="outline-btn" onClick={()=>void load()} disabled={loading}><RefreshCw size={15}/> Actualizar</button>
    </div>
    {error&&<div className="error-banner">{error}</div>}
    {loading?<div className="panel empty-products">Consultando historial de precios…</div>:!error&&<div className="panel products-table-panel">
      <div className="products-table-wrap"><table className="products-table"><thead><tr><th>Producto</th><th>SKU</th><th>Precio</th><th>Registrado</th><th>Fuente</th><th>Sucursal</th></tr></thead><tbody>
      {filtered.map(row=>{const p=productMap.get(row.supermarket_id+":"+row.product_id);return <tr key={row.id}><td><b>{p?.name??("Producto #"+row.product_id)}</b></td><td>{p?.sku??"—"}</td><td><b>{money(Number(row.price))}</b></td><td>{dateLabel(row.recorded_at)}</td><td>{row.source??"Registro manual"}</td><td>{branchNames.get(row.supermarket_id)??"Sucursal autorizada"}</td></tr>})}
      </tbody></table></div>
      {!filtered.length&&<div className="empty-products">No hay movimientos de precios para los filtros seleccionados.</div>}
      <div className="products-pagination"><span>Mostrando {filtered.length.toLocaleString("es-PA")} de {rows.length.toLocaleString("es-PA")} registros cargados (máximo 5.000).</span></div>
    </div>}
    <p className="footer-note">La consulta es de solo lectura. Los cambios de precio se habilitarán cuando exista un flujo de escritura transaccional con auditoría e idempotencia.</p>
  </section>;
}
