import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity, AlertTriangle, Building2, Package, RefreshCw, TrendingUp } from "lucide-react";
import { supabase } from "../lib/supabase";
import type { Branch } from "../lib/workspace";

type Sale = { id:number; sold_at:string; total_amount:number|string; source:string|null };
type StockRow = { supermarket_id:number; stock_quantity:number|string; minimum_stock:number|string };
type DashboardData = {
  salesTotal:number; salesCount:number; productCount:number; lowStockCount:number;
  sales:Sale[]; stockRows:StockRow[]; error:string;
};
const money = (value:number) => new Intl.NumberFormat("es-PA",{style:"currency",currency:"USD",maximumFractionDigits:2}).format(value);
const number = (value:number) => new Intl.NumberFormat("es-PA",{maximumFractionDigits:2}).format(value);
const emptyData:DashboardData = {salesTotal:0,salesCount:0,productCount:0,lowStockCount:0,sales:[],stockRows:[],error:""};

export function OwnerDashboard({branches, selectedBranchId, organizationName}:{
  branches:Branch[]; selectedBranchId:number|"all"; organizationName:string;
}) {
  const [data,setData]=useState<DashboardData>(emptyData);
  const [loading,setLoading]=useState(true);
  const [refresh,setRefresh]=useState(0);
  const branchIds=useMemo(()=>branches.filter(b=>b.is_active && (selectedBranchId==="all" || b.id===selectedBranchId)).map(b=>b.id),[branches,selectedBranchId]);
  const load=useCallback(async()=>{
    if(!supabase){setData({...emptyData,error:"La conexión de PRI no está configurada."});setLoading(false);return;}
    if(!branchIds.length){setData(emptyData);setLoading(false);return;}
    setLoading(true);
    const since=new Date(); since.setDate(since.getDate()-29); since.setHours(0,0,0,0);
    const sinceIso=since.toISOString();
    const productsResult=await supabase.from("products").select("id",{count:"exact",head:true}).in("supermarket_id",branchIds).eq("is_active",true);
    const stockRows:StockRow[]=[];
    let inventoryError:unknown=null;
    for(let from=0;from<20000;from+=1000){
      const page=await supabase.from("inventory").select("supermarket_id,stock_quantity,minimum_stock")
        .in("supermarket_id",branchIds).range(from,from+999);
      if(page.error){inventoryError=page.error;break;}
      const rows=(page.data??[]) as StockRow[];
      stockRows.push(...rows);
      if(rows.length<1000)break;
      if(from===19000)inventoryError=new Error("Se alcanzó el límite de seguridad de consulta; el total puede estar incompleto.");
    }
    const sales:Sale[]=[];
    let salesError:unknown=null;
    for(let from=0;from<20000;from+=1000){
      const page=await supabase.from("sales").select("id,sold_at,total_amount,source")
        .in("supermarket_id",branchIds).gte("sold_at",sinceIso).order("sold_at",{ascending:false})
        .range(from,from+999);
      if(page.error){salesError=page.error;break;}
      const rows=(page.data??[]) as Sale[];
      sales.push(...rows);
      if(rows.length<1000)break;
      if(from===19000)salesError=new Error("Se alcanzó el límite de seguridad de consulta; el total puede estar incompleto.");
    }
    const errors=[salesError,productsResult.error,inventoryError].filter(Boolean);
    const salesTotal=sales.reduce((sum,sale)=>sum+Number(sale.total_amount||0),0);
    const lowStockCount=stockRows.filter(row=>Number(row.stock_quantity)<=Number(row.minimum_stock)).length;
    setData({
      salesTotal,salesCount:sales.length,productCount:productsResult.count??0,lowStockCount,
      sales,stockRows,error:errors.length?"Algunos indicadores no pudieron consultarse. Revisa permisos y conexión; los demás datos disponibles se muestran sin estimaciones.":""
    });
    setLoading(false);
  },[branchIds]);
  useEffect(()=>{void load();},[load,refresh]);
  const daily=useMemo(()=>{
    const days:Array<{key:string,label:string,total:number}>=[];
    const now=new Date();
    for(let i=13;i>=0;i--){
      const d=new Date(now);d.setDate(now.getDate()-i);
      const key=d.toISOString().slice(0,10);
      days.push({key,label:new Intl.DateTimeFormat("es",{day:"2-digit",month:"short"}).format(d),total:0});
    }
    const byDay=new Map(days.map(day=>[day.key,day]));
    for(const sale of data.sales){const day=byDay.get(sale.sold_at.slice(0,10));if(day)day.total+=Number(sale.total_amount||0);}
    return days;
  },[data.sales]);
  const maxDaily=Math.max(...daily.map(day=>day.total),1);
  const recentSales=data.sales.slice(0,5);
  const selectedBranchName=selectedBranchId==="all"?"Todas las sucursales":branches.find(b=>b.id===selectedBranchId)?.name??"Sucursal";
  return <div className="content owner-dashboard-page">
    <div className="welcome-row"><div><div className="eyebrow">PANEL DE CONTROL / OWNER</div><h1>Buenas tardes, {organizationName}</h1><p>Resumen operativo de {selectedBranchName.toLowerCase()} · últimos 30 días.</p></div><button className="outline-btn" onClick={()=>setRefresh(v=>v+1)} disabled={loading}><RefreshCw size={15}/> {loading?"Actualizando…":"Actualizar datos"}</button></div>
    {data.error&&<div className="admin-form-message error" role="alert">{data.error}</div>}
    <div className="owner-dashboard-kpis">
      <article className="owner-dashboard-kpi"><span className="owner-kpi-icon"><TrendingUp size={18}/></span><div><small>Ventas registradas · 30 días</small><strong>{loading?"—":money(data.salesTotal)}</strong><span>{number(data.salesCount)} transacciones consultadas</span></div></article>
      <article className="owner-dashboard-kpi"><span className="owner-kpi-icon"><Package size={18}/></span><div><small>Productos activos</small><strong>{loading?"—":number(data.productCount)}</strong><span>En el alcance seleccionado</span></div></article>
      <article className="owner-dashboard-kpi"><span className="owner-kpi-icon warning"><AlertTriangle size={18}/></span><div><small>Alertas de inventario</small><strong>{loading?"—":number(data.lowStockCount)}</strong><span>Existencias iguales o inferiores al mínimo</span></div></article>
      <article className="owner-dashboard-kpi"><span className="owner-kpi-icon"><Building2 size={18}/></span><div><small>Sucursales activas</small><strong>{number(branches.filter(b=>b.is_active&&(selectedBranchId==="all"||b.id===selectedBranchId)).length)}</strong><span>Dentro de tu organización</span></div></article>
    </div>
    <div className="owner-dashboard-grid">
      <section className="panel owner-sales-chart"><div className="panel-head"><div><h3>Actividad comercial</h3><p>Ventas registradas por día · últimos 14 días</p></div><span className="owner-chart-total">{loading?"—":money(daily.reduce((s,d)=>s+d.total,0))}</span></div>
        {loading?<div className="owner-dashboard-loading"><RefreshCw size={17}/> Consultando ventas…</div>:data.sales.length?<div className="owner-bars" role="img" aria-label="Ventas diarias de los últimos catorce días">{daily.map(day=><div className="owner-bar-column" key={day.key} title={day.label+": "+money(day.total)}><div className="owner-bar-track"><i style={{height:Math.max(day.total?4:0,day.total/maxDaily*100)+"%"}}/></div><small>{day.label}</small></div>)}</div>:<div className="owner-dashboard-empty"><Activity size={22}/><b>Sin ventas registradas en este período</b><span>Cuando se registren ventas en las sucursales, su evolución aparecerá aquí.</span></div>}
      </section>
      <section className="panel owner-recent-sales"><div className="panel-head"><div><h3>Ventas recientes</h3><p>Últimas transacciones visibles</p></div></div>
        {loading?<div className="owner-dashboard-loading"><RefreshCw size={17}/> Consultando…</div>:recentSales.length?<div className="owner-recent-list">{recentSales.map(sale=><div className="owner-recent-row" key={sale.id}><div><b>Venta #{sale.id}</b><small>{new Intl.DateTimeFormat("es-PA",{dateStyle:"medium",timeStyle:"short"}).format(new Date(sale.sold_at))} · {sale.source||"Origen no indicado"}</small></div><strong>{money(Number(sale.total_amount||0))}</strong></div>)}</div>:<div className="owner-dashboard-empty compact"><TrendingUp size={21}/><b>No hay transacciones recientes</b><span>Este espacio se actualizará al recibir ventas.</span></div>}
      </section>
    </div>
    <section className="panel owner-stock-summary"><div className="panel-head"><div><h3>Estado del inventario</h3><p>Registros de inventario de las sucursales seleccionadas</p></div></div>
      {loading?<div className="owner-dashboard-loading"><RefreshCw size={17}/> Consultando inventario…</div>:data.stockRows.length?<div className="owner-stock-stats"><div><small>Registros de inventario</small><strong>{number(data.stockRows.length)}</strong></div><div><small>En o por debajo del mínimo</small><strong>{number(data.lowStockCount)}</strong></div><div><small>Por encima del mínimo</small><strong>{number(data.stockRows.length-data.lowStockCount)}</strong></div></div>:<div className="owner-dashboard-empty compact"><Package size={21}/><b>Sin registros de inventario</b><span>Cuando cargues existencias para estas sucursales, podrás supervisarlas aquí.</span></div>}
    </section>
    <div className="footer-note">Indicadores calculados desde las tablas operativas de PRI mediante tu sesión autenticada y las políticas RLS. Las ventas reflejan transacciones de la tabla de ventas, no estimaciones ni importes agregados de otras fuentes.</div>
  </div>;
}
