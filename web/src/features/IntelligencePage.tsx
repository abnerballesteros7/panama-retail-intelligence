import { useEffect, useMemo, useState } from "react";
import { Activity, AlertTriangle, Boxes, RefreshCw, TrendingUp } from "lucide-react";
import type { Branch } from "../lib/workspace";
import { supabase } from "../lib/supabase";

type Props = { branches: Branch[]; canReadSales: boolean; canReadProducts: boolean; canReadInventory: boolean };
type SaleRow = { sale_date: string; total_amount: number | string; quantity_sold: number | string; supermarket_id: number };
type InventoryRow = { stock_quantity: number | string; minimum_stock: number | string; supermarket_id: number };
type PosSaleRow = { id: number; sold_at: string; total_amount: number | string; supermarket_id: number };

const money = (value:number) => new Intl.NumberFormat("es-PA",{style:"currency",currency:"USD",maximumFractionDigits:2}).format(value);
const number = (value:number) => new Intl.NumberFormat("es-PA",{maximumFractionDigits:0}).format(value);

export function IntelligencePage({ branches, canReadSales, canReadProducts, canReadInventory }: Props) {
  const [sales,setSales]=useState<SaleRow[]>([]);
  const [posSales,setPosSales]=useState<PosSaleRow[]>([]);
  const [posUnits,setPosUnits]=useState(0);
  const [inventory,setInventory]=useState<InventoryRow[]>([]);
  const [productCount,setProductCount]=useState(0);
  const [loading,setLoading]=useState(true);
  const [refreshing,setRefreshing]=useState(false);
  const [error,setError]=useState("");
  const ids=useMemo(()=>branches.map(b=>b.id),[branches.map(b=>b.id).join(",")]);
  const branchNames=new Map(branches.map(b=>[b.id,b.name]));
  async function load(refresh=false){
    if(!supabase){setError("La conexión de PRI no está configurada.");setLoading(false);return;}
    if(!ids.length){setSales([]);setPosSales([]);setPosUnits(0);setInventory([]);setProductCount(0);setLoading(false);return;}
    if(refresh)setRefreshing(true);else setLoading(true);
    setError("");
    const today = new Date();
    const date = (value: Date) => new Intl.DateTimeFormat("en-CA", {
      timeZone: "America/Panama", year: "numeric", month: "2-digit", day: "2-digit",
    }).format(value);
    const todayKey = date(today);
    const sinceAnchor = new Date(`${todayKey}T12:00:00-05:00`);
    sinceAnchor.setUTCDate(sinceAnchor.getUTCDate() - 29);
    const sinceKey = date(sinceAnchor);
    const fromTimestamp = new Date(`${sinceKey}T00:00:00-05:00`).toISOString();
    const toTimestamp = new Date(`${todayKey}T23:59:59.999-05:00`).toISOString();
    try {
      let exactProductCount: number | null = null;
      if (canReadProducts) {
        const { count, error: productError } = await supabase.from("products")
          .select("id", { count: "exact", head: true }).in("supermarket_id", ids).eq("is_active", true);
        if (productError) throw productError;
        exactProductCount = count ?? 0;
      }

      const importedRows: SaleRow[] = [];
      for (let offset = 0; ; offset += 1000) {
        const { data, error: pageError } = await supabase.from("daily_sales")
          .select("sale_date,total_amount,quantity_sold,supermarket_id")
          .in("supermarket_id", ids).gte("sale_date", sinceKey).lte("sale_date", todayKey)
          .order("sale_date").range(offset, offset + 999);
        if (pageError) throw pageError;
        const page = (data ?? []) as SaleRow[];
        importedRows.push(...page);
        if (page.length < 1000) break;
        if (importedRows.length >= 100000) throw new Error("El historial importado supera el límite seguro de consulta.");
      }

      const inventoryRows: InventoryRow[] = [];
      for (let offset = 0; canReadInventory; offset += 1000) {
        const { data, error: pageError } = await supabase.from("inventory")
          .select("stock_quantity,minimum_stock,supermarket_id")
          .in("supermarket_id", ids).range(offset, offset + 999);
        if (pageError) throw pageError;
        const page = (data ?? []) as InventoryRow[];
        inventoryRows.push(...page);
        if (page.length < 1000) break;
        if (inventoryRows.length >= 100000) throw new Error("El inventario supera el límite seguro de consulta.");
      }

      const posRows: PosSaleRow[] = [];
      let unitsFromPos = 0;
      if (canReadSales) {
      for (let offset = 0; ; offset += 1000) {
        const { data, error: pageError } = await supabase.from("sales")
          .select("id,sold_at,total_amount,supermarket_id")
          .in("supermarket_id", ids).eq("source", "pos").eq("status", "completed")
          .gte("sold_at", fromTimestamp).lte("sold_at", toTimestamp)
          .order("sold_at").range(offset, offset + 999);
        if (pageError) throw pageError;
        const page = (data ?? []) as PosSaleRow[];
        posRows.push(...page);
        if (page.length < 1000) break;
        if (posRows.length >= 100000) throw new Error("El historial POS supera el límite seguro de consulta.");
      }

      for (let index = 0; index < posRows.length; index += 500) {
        const saleIds = posRows.slice(index, index + 500).map(row => row.id);
        for (let offset = 0; ; offset += 1000) {
          const { data, error: pageError } = await supabase.from("sale_items")
            .select("quantity").in("supermarket_id", ids).in("sale_id", saleIds)
            .range(offset, offset + 999);
          if (pageError) throw pageError;
          const page = data ?? [];
          unitsFromPos += page.reduce((sum, row) => sum + Number(row.quantity ?? 0), 0);
          if (page.length < 1000) break;
        }
      }

      }
      setSales(importedRows);
      setPosSales(posRows);
      setPosUnits(unitsFromPos);
      setInventory(inventoryRows);
      setProductCount(exactProductCount ?? 0);
    }catch(cause){setError(cause instanceof Error?cause.message:"No se pudieron consultar los datos autorizados.");}
    finally{setLoading(false);setRefreshing(false);}
  }
  useEffect(()=>{void load();},[ids.join(",")]);
  const importedTotal=sales.reduce((sum,row)=>sum+Number(row.total_amount||0),0);
  const importedUnits=sales.reduce((sum,row)=>sum+Number(row.quantity_sold||0),0);
  const posTotal=posSales.reduce((sum,row)=>sum+Number(row.total_amount||0),0);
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
      <section className="kpi-card"><div className="kpi-top">Ventas POS completadas <span className="kpi-icon"><TrendingUp size={17}/></span></div><div className="kpi-value">{loading || !canReadSales ? "—" : money(posTotal)}</div><div className="kpi-foot">{canReadSales ? `${number(posSales.length)} tickets · ${number(posUnits)} unidades` : "Requiere permiso de lectura de ventas"}</div></section>
      <section className="kpi-card"><div className="kpi-top">Ventas importadas <span className="kpi-icon"><Boxes size={17}/></span></div><div className="kpi-value">{loading || !canReadSales ? "—" : money(importedTotal)}</div><div className="kpi-foot">{canReadSales ? `${number(sales.length)} registros diarios · ${number(importedUnits)} unidades` : "Requiere permiso de lectura de ventas"}</div></section>
      <section className="kpi-card"><div className="kpi-top">Productos activos <span className="kpi-icon"><Boxes size={17}/></span></div><div className="kpi-value">{loading || !canReadProducts ? "—" : number(productCount)}</div><div className="kpi-foot">{canReadProducts ? "Catálogo visible en tu alcance" : "Requiere permiso de lectura de productos"}</div></section>
      <section className="kpi-card"><div className="kpi-top">Alertas de stock mínimo <span className="kpi-icon warning"><AlertTriangle size={17}/></span></div><div className="kpi-value">{loading || !canReadInventory ? "—" : number(lowStock)}</div><div className="kpi-foot">{canReadInventory ? "Existencias ≤ mínimo configurado" : "Requiere permiso de lectura de inventario"}</div></section>
    </div>
    <div className="dashboard-grid intelligence-grid">
      <section className="panel"><div className="panel-head"><div><h3>Evolución de ventas importadas</h3><p>Importes diarios de los últimos 14 días con registros</p></div></div>
        {loading?<div className="intelligence-loading">Consultando datos autorizados…</div>:!canReadSales?<div className="intelligence-no-data"><b>Permiso requerido</b><p>Tu rol no tiene acceso a la consulta de ventas.</p></div>:daily.length?<div className="intelligence-bars">{daily.map(([day,value])=><div className="intelligence-bar-column" key={day}><b>{money(value)}</b><div className="intelligence-bar-track"><i style={{height:`${Math.max(4,value/max*100)}%`}}/></div><small>{new Intl.DateTimeFormat("es-PA",{day:"2-digit",month:"short"}).format(new Date(day+"T12:00:00"))}</small></div>)}</div>:<div className="intelligence-no-data"><Activity size={23}/><b>Sin registros de ventas para este período</b><p>Cuando importes datos de ventas, PRI Intelligence mostrará tendencias reales.</p></div>}
      </section>
      <section className="panel"><div className="panel-head"><div><h3>Ventas importadas por sucursal</h3><p>Distribución según registros diarios disponibles</p></div></div>
        {loading?<div className="intelligence-loading">Consultando…</div>:!canReadSales?<div className="intelligence-no-data"><b>Permiso requerido</b><p>Tu rol no tiene acceso a la consulta de ventas.</p></div>:branchTotals.length?<div className="intelligence-branch-list">{branchTotals.map(([id,value])=><div key={id}><span>{branchNames.get(id)||`Sucursal ${id}`}</span><b>{money(value)}</b><i><em style={{width:`${Math.max(1,value/Math.max(1,importedTotal)*100)}%`}}/></i></div>)}</div>:<div className="intelligence-no-data"><b>Sin ventas registradas</b><p>No hay datos para comparar sucursales dentro del alcance autorizado.</p></div>}
      </section>
    </div>
    <p className="intelligence-disclaimer">Las ventas POS completadas y las ventas importadas se muestran por separado para evitar sumar dos fuentes que podrían representar las mismas operaciones. El indicador POS excluye ventas anuladas o con devolución parcial o total.</p>
  </div>;
}
