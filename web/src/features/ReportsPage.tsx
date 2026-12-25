import { useEffect, useMemo, useState } from "react";
import { Download, RefreshCw, ShieldCheck, TrendingUp } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type Sale={id:number;supermarket_id:number;external_id:string|null;sold_at:string;total_amount:number;source:string|null};
const localDateInput=()=>{const d=new Date();return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`};
const money=(v:number)=>new Intl.NumberFormat("es-PA",{style:"currency",currency:"USD"}).format(v);
const day=(v:string)=>new Intl.DateTimeFormat("es-PA",{day:"2-digit",month:"short",year:"numeric"}).format(new Date(v.length===10?v+"T12:00:00":v));
const localDayKey=(v:string)=>{const d=new Date(v);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`};
function csvCell(v:unknown){const s=String(v??"");return '"'+s.replace(/"/g,'""')+'"'}
export function ReportsPage({principal,branches}:{principal:Principal;branches:Branch[]}){
 const allowed=useMemo(()=>branches.filter(b=>can(principal,"reports.read",{branchId:b.id})&&can(principal,"sales.read",{branchId:b.id})),[branches,principal]);
 const [branchId,setBranchId]=useState("all");const [rows,setRows]=useState<Sale[]>([]);const [loading,setLoading]=useState(true);const [error,setError]=useState("");
 const [fromDate,setFromDate]=useState(()=>{const d=new Date();d.setDate(d.getDate()-30);return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,"0")}-${String(d.getDate()).padStart(2,"0")}`});
 const [toDate,setToDate]=useState(()=>localDateInput());
 const ids=useMemo(()=>allowed.filter(b=>branchId==="all"||String(b.id)===branchId).map(b=>b.id),[allowed,branchId]);
 const names=useMemo(()=>new Map(allowed.map(b=>[b.id,b.name])),[allowed]);
 async function load(){if(!supabase){setError("La conexión de PRI no está configurada.");setRows([]);setLoading(false);return}if(!ids.length){setRows([]);setLoading(false);return}
  const start=new Date(fromDate+"T00:00:00").toISOString(),end=new Date(toDate+"T23:59:59.999").toISOString();
  if(start>end){setError("El período seleccionado no es válido.");setLoading(false);return}
  setLoading(true);setError("");
  const {data,error:queryError}=await supabase.from("sales").select("id,supermarket_id,external_id,sold_at,total_amount,source").in("supermarket_id",ids).eq("status","completed").gte("sold_at",start).lte("sold_at",end).order("sold_at",{ascending:false}).limit(10000);
  if(queryError){setError("No se pudieron consultar las ventas del período autorizado.");setRows([])}else setRows((data??[]) as Sale[]);
  setLoading(false);
 }
 useEffect(()=>{void load()},[ids.join(","),fromDate,toDate]);
 const total=rows.reduce((s,r)=>s+Number(r.total_amount||0),0);
 const daily=useMemo(()=>{const map=new Map<string,number>();for(const r of rows){const k=localDayKey(r.sold_at);map.set(k,(map.get(k)??0)+Number(r.total_amount||0))}return [...map.entries()].sort((a,b)=>b[0].localeCompare(a[0]))},[rows]);
 function exportCsv(){const lines=[["Fecha","Sucursal","Ticket","Origen","Total USD"],...rows.map(r=>[r.sold_at,names.get(r.supermarket_id)??r.supermarket_id,r.external_id??r.id,r.source??"",Number(r.total_amount).toFixed(2)])];const blob=new Blob(["\uFEFF"+lines.map(row=>row.map(csvCell).join(",")).join("\r\n")],{type:"text/csv;charset=utf-8"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="pri-reporte-ventas-"+fromDate+"-"+toDate+".csv";a.click();URL.revokeObjectURL(url)}
 return <section className="content products-page">
  <div className="welcome-row"><div><div className="eyebrow">INTELIGENCIA · RETAIL CORE</div><h1>Reportes</h1><p>Resumen de ventas registradas en las sucursales autorizadas.</p></div><button className="outline-btn" onClick={exportCsv} disabled={!rows.length||loading}><Download size={15}/> Exportar CSV</button></div>
  <div className="security-strip"><ShieldCheck size={17}/><span>Consulta autenticada</span><b>·</b><span>reports.read + sales.read</span><b>·</b><span>Alcance por sucursal</span></div>
  <div className="products-controls"><label className="branch-select-label"><span>Sucursal</span><select value={branchId} onChange={e=>setBranchId(e.target.value)}><option value="all">Todas las sucursales autorizadas</option>{allowed.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label><label className="field"><span>Desde</span><input type="date" value={fromDate} max={toDate} onChange={e=>setFromDate(e.target.value)}/></label><label className="field"><span>Hasta</span><input type="date" value={toDate} min={fromDate} max={new Date().toISOString().slice(0,10)} onChange={e=>setToDate(e.target.value)}/></label><button className="outline-btn" onClick={()=>void load()} disabled={loading}><RefreshCw size={15}/> Actualizar</button></div>
  {error&&<div className="error-banner">{error}</div>}
  <div className="kpi-grid"><article className="kpi-card"><div className="kpi-label"><TrendingUp size={16}/> Ventas completadas</div><strong>{loading?"—":money(total)}</strong><small>Según las ventas registradas</small></article><article className="kpi-card"><div className="kpi-label">Tickets</div><strong>{loading?"—":rows.length.toLocaleString("es-PA")}</strong><small>Registros encontrados</small></article><article className="kpi-card"><div className="kpi-label">Promedio por ticket</div><strong>{loading||!rows.length?"—":money(total/rows.length)}</strong><small>Promedio del período</small></article></div>
  {loading?<div className="panel empty-products">Consultando ventas autorizadas…</div>:!error&&<div className="panel products-table-panel"><div className="products-table-wrap"><table className="products-table"><thead><tr><th>Fecha</th><th>Sucursal</th><th>Ticket</th><th>Origen</th><th>Total</th></tr></thead><tbody>{rows.map(r=><tr key={r.id}><td>{day(r.sold_at)}</td><td>{names.get(r.supermarket_id)??"Sucursal autorizada"}</td><td>{r.external_id??("Venta #"+r.id)}</td><td>{r.source??"—"}</td><td><b>{money(Number(r.total_amount))}</b></td></tr>)}</tbody></table></div>{!rows.length&&<div className="empty-products">No hay ventas en el período seleccionado.</div>}<div className="products-pagination"><span>Mostrando {rows.length.toLocaleString("es-PA")} de hasta 10.000 registros.</span></div></div>}
  <div className="panel products-table-panel"><div className="panel-head"><div><h3>Ventas por día</h3><p>Consolidado por fecha de operación.</p></div></div><div className="products-table-wrap"><table className="products-table"><thead><tr><th>Fecha</th><th>Total diario</th></tr></thead><tbody>{daily.map(([d,v])=><tr key={d}><td>{day(d)}</td><td><b>{money(v)}</b></td></tr>)}</tbody></table></div>{!daily.length&&!loading&&<div className="empty-products">No hay actividad para mostrar.</div>}</div>
  <p className="footer-note">Este resumen incluye únicamente tickets con estado completado. Excluye anulaciones y devoluciones parciales o totales; no representa ventas netas después de devoluciones. Tampoco incluye transacciones externas que aún no se hayan sincronizado.</p>
 </section>
}
