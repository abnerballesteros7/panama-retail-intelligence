import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, BarChart3, Download, Package, ShoppingBasket, TrendingUp } from "lucide-react";

type DemoRow={date:string;product:string;department:string;quantity:number;revenue:number};
const money=(value:number)=>new Intl.NumberFormat("es-PA",{style:"currency",currency:"USD",maximumFractionDigits:2}).format(value);
const number=(value:number)=>new Intl.NumberFormat("es-PA",{maximumFractionDigits:0}).format(value);
function parseDataset(text:string):DemoRow[]{
 const lines=text.trim().split(/\r?\n/);if(lines.length<2)throw new Error("El conjunto de demostración está vacío.");
 const headers=lines[0].split(",");const indexes={date:headers.indexOf("fecha"),product:headers.indexOf("producto"),department:headers.indexOf("departamento"),quantity:headers.indexOf("cantidad"),revenue:headers.indexOf("ingreso_total")};
 if(Object.values(indexes).some(i=>i<0))throw new Error("El conjunto de demostración no contiene las columnas requeridas.");
 const rows=lines.slice(1).filter(Boolean).map((line,i)=>{
  const cells=line.split(",");const quantity=Number(cells[indexes.quantity]);const revenue=Number(cells[indexes.revenue]);const date=cells[indexes.date];const product=cells[indexes.product]?.trim();const department=cells[indexes.department]?.trim();
  if(!/^\d{4}-\d{2}-\d{2}$/.test(date)||!product||!department||!Number.isFinite(quantity)||!Number.isFinite(revenue)||quantity<0||revenue<0)throw new Error("Fila inválida en el dataset sintético: "+(i+2));
  return {date,product,department,quantity,revenue};
 });
 if(!rows.length)throw new Error("El conjunto de demostración no contiene filas válidas.");
 return rows;
}
export function DemoCenter(){
 const [rows,setRows]=useState<DemoRow[]>([]);
 const [start,setStart]=useState("");
 const [end,setEnd]=useState("");
 const [error,setError]=useState("");
 const [loading,setLoading]=useState(true);
 useEffect(()=>{let alive=true;fetch("/demo/historial_ventas.csv").then(r=>{if(!r.ok)throw new Error("No se pudo cargar el dataset sintético.");return r.text();}).then(text=>{const parsed=parseDataset(text);if(!alive)return;setRows(parsed);setStart(parsed.reduce((a,r)=>r.date<a?r.date:a,parsed[0].date));setEnd(parsed.reduce((a,r)=>r.date>a?r.date:a,parsed[0].date));}).catch(e=>{if(alive)setError(e instanceof Error?e.message:"Error al cargar la demostración.");}).finally(()=>{if(alive)setLoading(false);});return()=>{alive=false;};},[]);
 const filtered=useMemo(()=>rows.filter(r=>r.date>=start&&r.date<=end),[rows,start,end]);
 const metrics=useMemo(()=>{
  const revenue=filtered.reduce((n,r)=>n+r.revenue,0),units=filtered.reduce((n,r)=>n+r.quantity,0);
  const products=new Set(filtered.map(r=>r.product)).size,departments=new Set(filtered.map(r=>r.department)).size;
  const daily=new Map<string,number>(),byDepartment=new Map<string,number>(),byProduct=new Map<string,{units:number;revenue:number}>();
  for(const r of filtered){daily.set(r.date,(daily.get(r.date)??0)+r.revenue);byDepartment.set(r.department,(byDepartment.get(r.department)??0)+r.revenue);const p=byProduct.get(r.product)??{units:0,revenue:0};p.units+=r.quantity;p.revenue+=r.revenue;byProduct.set(r.product,p);}
  return {revenue,units,products,departments,daily:[...daily.entries()].sort((a,b)=>a[0].localeCompare(b[0])),departmentsRows:[...byDepartment.entries()].sort((a,b)=>b[1]-a[1]),productsRows:[...byProduct.entries()].sort((a,b)=>b[1].revenue-a[1].revenue).slice(0,10)};
 },[filtered]);
 const maxDaily=Math.max(1,...metrics.daily.map(x=>x[1]));
 const maxDepartment=Math.max(1,...metrics.departmentsRows.map(x=>x[1]));
 function download(){
  const header="fecha,producto,departamento,cantidad,ingreso_total";
  const body=filtered.map(r=>[r.date,r.product,r.department,r.quantity,r.revenue].join(","));
  const blob=new Blob(["\uFEFF"+[header,...body].join("\n")],{type:"text/csv;charset=utf-8"});
  const url=URL.createObjectURL(blob);const link=document.createElement("a");link.href=url;link.download="pri_demo_resumen_ventas.csv";link.click();URL.revokeObjectURL(url);
 }
 return <main className="demo-shell">
  <header className="demo-topbar"><div className="demo-brand"><span>PRI</span><div><b>PANAMA RETAIL</b><small>INTELLIGENCE</small></div></div><a href={window.location.pathname}><ArrowLeft size={15}/> Volver al acceso PRI</a></header>
  <section className="demo-content">
   <div className="eyebrow">PRI / BUSINESS INTELLIGENCE</div><h1>PRI Demo Center</h1><p className="demo-subtitle">Explora cómo PRI convierte información operativa en indicadores para tomar decisiones.</p>
   <div className="demo-warning"><span/> <b>MODO DEMOSTRACIÓN</b> · Datos sintéticos de ejemplo. No representan a ningún cliente ni operación real de PRI.</div>
   {loading?<div className="panel">Cargando conjunto de demostración…</div>:error?<div className="notice pri-import-error">{error}</div>:<>
    <section className="panel demo-filter"><label>Desde<input type="date" min={rows[0]?.date} max={end||undefined} value={start} onChange={e=>setStart(e.target.value)}/></label><label>Hasta<input type="date" min={start||undefined} max={rows[rows.length-1]?.date} value={end} onChange={e=>setEnd(e.target.value)}/></label><span>{filtered.length.toLocaleString("es-PA")} registros del período</span></section>
    {!filtered.length?<div className="panel">No hay registros en el período seleccionado.</div>:<>
     <div className="demo-kpis">
      <article className="panel"><span>INGRESOS SIMULADOS</span><b>{money(metrics.revenue)}</b><small>Acumulado del período</small><TrendingUp/></article>
      <article className="panel"><span>UNIDADES VENDIDAS</span><b>{number(metrics.units)}</b><small>Volumen registrado</small><ShoppingBasket/></article>
      <article className="panel"><span>PRODUCTOS</span><b>{number(metrics.products)}</b><small>Productos en el período</small><Package/></article>
      <article className="panel"><span>DEPARTAMENTOS</span><b>{number(metrics.departments)}</b><small>Categorías representadas</small><BarChart3/></article>
     </div>
     <section className="panel demo-chart-panel"><div className="panel-head"><div><h3>Evolución de ingresos</h3><p>Comportamiento diario durante el período seleccionado</p></div></div>
      <div className="demo-daily-bars">{metrics.daily.map(([date,value])=><div key={date} title={date+" · "+money(value)}><i style={{height:(value/maxDaily*100)+"%"}}/><small>{date.slice(5)}</small></div>)}</div>
     </section>
     <div className="demo-two-col">
      <section className="panel"><div className="panel-head"><div><h3>Ingresos por departamento</h3><p>Distribución por categoría</p></div></div>{metrics.departmentsRows.map(([name,value])=><div className="demo-dept-row" key={name}><div><span>{name}</span><b>{money(value)}</b></div><i><span style={{width:(value/maxDepartment*100)+"%"}}/></i></div>)}</section>
      <section className="panel"><div className="panel-head"><div><h3>Productos destacados</h3><p>Los 10 productos con mayores ingresos</p></div></div><div className="pri-import-table"><table><thead><tr><th>Producto</th><th>Unidades</th><th>Ingresos</th></tr></thead><tbody>{metrics.productsRows.map(([name,v])=><tr key={name}><td>{name}</td><td>{number(v.units)}</td><td>{money(v.revenue)}</td></tr>)}</tbody></table></div></section>
     </div>
     <section className="panel"><div className="panel-head"><div><h3>Resumen mensual</h3><p>Comparación de ingresos entre meses</p></div><button className="outline-btn" onClick={download}><Download size={15}/> Descargar CSV</button></div>
      <div className="demo-months">{Object.entries(metrics.daily.reduce((acc,[date,value])=>{const month=date.slice(0,7);acc[month]=(acc[month]??0)+value;return acc;},{} as Record<string,number>)).sort((a,b)=>a[0].localeCompare(b[0])).map(([month,value])=><div key={month}><span>{month}</span><b>{money(value)}</b></div>)}</div>
     </section>
    </>}
   </>}
   <footer>PRI · Panama Retail Intelligence · Vista pública de demostración, de solo lectura. Fuente: dataset sintético incluido en el repositorio. No consulta ni modifica Supabase.</footer>
  </section>
 </main>;
}
