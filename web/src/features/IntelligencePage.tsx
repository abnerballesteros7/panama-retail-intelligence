import { useEffect, useMemo, useState } from "react";
import { Activity, AlertTriangle, Boxes, RefreshCw, TrendingUp } from "lucide-react";
import type { Branch, Principal } from "../lib/workspace";
import { supabase } from "../lib/supabase";

type Props = { principal: Principal; branches: Branch[] };
type SaleRow = { sale_date: string; total_amount: number | string; quantity_sold: number | string; supermarket_id: number };
type InventoryRow = { stock_quantity: number | string; minimum_stock: number | string; supermarket_id: number };
type ProductRow = { id: number; is_active: boolean; supermarket_id: number };

const money = (value:number) => new Intl.NumberFormat("es-PA",{style:"currency",currency:"USD",maximumFractionDigits:2}).format(value);
const number = (value:number) => new Intl.NumberFormat("es-PA",{maximumFractionDigits:0}).format(value);

export function IntelligencePage({ principal, branches }: Props) {
  const [sales,setSales]=useState<SaleRow[]>([]);
  const [inventory,setInventory]=useState<InventoryRow[]>([]);
  const [products,setProducts]=useState<ProductRow[]>([]);
  const [loading,setLoading]=useState(true);
  const [refreshing,setRefreshing]=useState(false);
  const [error,setError]=useState("");
  const ids=useMemo(()=>branches.map(b=>b.id),[branches.map(b=>b.id).join(",")]);
  const branchNames=new Map(branches.map(b=>[b.id,b.name]));
  async function load(refresh=false){
    if(!supabase){setError("La conexión de PRI no está configurada.");setLoading(false);return;}
    if(!ids.length){setSales([]);setInventory([]);setProducts([]);setLoading(false);return;}
    if(refresh)setRefreshing(true);else setLoading(true);
    setError("");
    const today=new Date();
    const since=new Date(today);since.setDate(today.getDate()-29);
    const date=(d:Date)=>d.toISOString().slice(0,10);
    try{
      const [salesResult,inventoryResult,productResult]=await Promise.all([
        supabase.from("daily_sales").select("sale_date,total_amount,quantity_sold,supermarket_id").in("supermarket_id",ids).gte("sale_date",date(since)).lte("sale_date",date(today)).order("sale_date").limit(10000),
        supabase.from("inventory").select("stock_quantity,minimum_stock,supermarket_id").in("supermarket_id",ids).limit(10000),
        supabase.from("products").select("id,is_active,supermarket_id").in("supermarket_id",ids).eq("is_active",true).limit(10000),
      ]);
      const failure=salesResult.error||inventoryResult.error||productResult.error;
      if(failure)throw failure;
      setSales((salesResult.data??[]) as SaleRow[]);
      setInventory((inventoryResult.data??[]) as InventoryRow[]);
      setProducts((productResult.data??[]) as ProductRow[]);
    }catch(cause){setError(cause instanceof Error?cause.message:"No se pudieron consultar los datos autorizados.");}
    finally{setLoading(false);setRefreshing(false);}
  }
  useEffect(()=>{void load();},[ids.join(",")]);
  const totalSales=sales.reduce((sum,row)=>sum+Number(row.total_amount||0),0);
  const units=sales.reduce((sum,row)=>sum+Number(row.quantity_sold||0),0);
  const lowStock=inventory.filter(row=>Number(row.stock_quantity||0)<=Number(row.minimum_stock||0)).length;
  const daily=useMemo(()=>{
    const grouped=new Map<string,number>();
    for(const row of sales)grouped.set(row.sale_date,(grouped.get(row.sale_date)||0)+Number(row.total_amount||0));
    return [...grouped.entries()].sort(([a],[b])=>a.localeCompare(b)).slice(-14);
  },[sales]);
  const max=Math.max(1,...daily.map(([,v])=>v));
  const branchTotals=useMemo(()=>{
    const grouped=new Map<number,number>();
    for(const row of sales)grouped.set(row.supermarket_id,(grouped.get(row.supermarket_id)||0)+Number(row.total_amount||0));
    return [...grouped.entries()].sort((a,b)=>b[1]-a[1]);
  },[sales]);
  return <div className="content intelligence-page">
    <div className="welcome-row"><div><div className="eyebrow">PRI INTELLIGENCE</div><h1>Análisis</h1><p>Indicadores calculados desde los registros disponibles en tus sucursales autorizadas.</p></div><button className="outline-btn" onClick={()=>void load(true)} disabled={loading||refreshing}><RefreshCw size={15}/> {refreshing?"Actualizando…":"Actualizar"}</button></div>
    <div className="intelligence-scope"><span><Activity size={15}/> Alcance: {branches.length} sucursal(es)</span><span>Últimos 30 días · Solo lectura</span></div>
    {error&&<div className="error-banner intelligence-error">{error}</div>}
    <div className="kpi-grid intelligence-kpis">
      <section className="kpi-card"><div className="kpi-top">Ventas registradas <span className="kpi-icon"><TrendingUp size={17}/></span></div><div className="kpi-value">{loading?"—":money(totalSales)}</div><div className="kpi-foot">{number(sales.length)} registros diarios</div></section>
      <section className="kpi-card"><div className="kpi-top">Unidades vendidas <span className="kpi-icon"><Boxes size={17}/></span></div><div className="kpi-value">{loading?"—":number(units)}</div><div className="kpi-foot">Suma de quantity_sold</div></section>
      <section className="kpi-card"><div className="kpi-top">Productos activos <span className="kpi-icon"><Boxes size={17}/></span></div><div className="kpi-value">{loading?"—":number(products.length)}</div><div className="kpi-foot">Catálogo visible en tu alcance</div></section>
      <section className="kpi-card"><div className="kpi-top">Alertas de stock mínimo <span className="kpi-icon warning"><AlertTriangle size={17}/></span></div><div className="kpi-value">{loading?"—":number(lowStock)}</div><div className="kpi-foot">Existencias ≤ mínimo configurado</div></section>
    </div>
    <div className="dashboard-grid intelligence-grid">
      <section className="panel"><div className="panel-head"><div><h3>Evolución de ventas</h3><p>Importes diarios de los últimos 14 días con registros</p></div></div>
        {loading?<div className="intelligence-loading">Consultando datos autorizados…</div>:daily.length?<div className="intelligence-bars">{daily.map(([day,value])=><div className="intelligence-bar-column" key={day}><b>{money(value)}</b><div className="intelligence-bar-track"><i style={{height:`${Math.max(4,value/max*100)}%`}}/></div><small>{new Intl.DateTimeFormat("es-PA",{day:"2-digit",month:"short"}).format(new Date(day+"T12:00:00"))}</small></div>)}</div>:<div className="intelligence-no-data"><Activity size={23}/><b>Sin registros de ventas para este período</b><p>Cuando importes datos de ventas, PRI Intelligence mostrará tendencias reales.</p></div>}
      </section>
      <section className="panel"><div className="panel-head"><div><h3>Ventas por sucursal</h3><p>Distribución según registros disponibles</p></div></div>
        {loading?<div className="intelligence-loading">Consultando…</div>:branchTotals.length?<div className="intelligence-branch-list">{branchTotals.map(([id,value])=><div key={id}><span>{branchNames.get(id)||`Sucursal ${id}`}</span><b>{money(value)}</b><i><em style={{width:`${Math.max(1,value/Math.max(1,totalSales)*100)}%`}}/></i></div>)}</div>:<div className="intelligence-no-data"><b>Sin ventas registradas</b><p>No hay datos para comparar sucursales dentro del alcance autorizado.</p></div>}
      </section>
    </div>
    <p className="intelligence-disclaimer">Los indicadores se calculan con los registros devueltos por Supabase bajo las políticas de acceso de tu sesión. No representan datos no cargados ni proyecciones.</p>
  </div>;
}
