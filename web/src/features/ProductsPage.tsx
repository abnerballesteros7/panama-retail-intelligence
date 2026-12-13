import { useEffect, useMemo, useState } from "react";
import { Search, RefreshCw, Package, AlertCircle } from "lucide-react";
import { supabase } from "../lib/supabase";
import { can } from "../lib/workspace";
import type { Branch, Principal } from "../lib/workspace";

type Product = {
  id: number; supermarket_id: number; sku: string | null; barcode: string | null;
  name: string; brand: string | null; category: string | null; unit: string | null;
  is_active: boolean; created_at: string; updated_at: string;
};

export function ProductsPage({ principal, branches }: { principal: Principal; branches: Branch[] }) {
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [activeOnly, setActiveOnly] = useState(true);
  const [page, setPage] = useState(0);
  const pageSize = 50;
  const readable = useMemo(() => branches.filter(b => can(principal, "products.read", { branchId: b.id })), [branches, principal]);
  const branchNames = useMemo(() => new Map(branches.map(b => [b.id, b.name])), [branches]);

  useEffect(() => {
    let alive = true;
    async function load() {
      setLoading(true); setError("");
      if (!supabase) { setError("La conexión de PRI no está configurada."); setLoading(false); return; }
      if (!readable.length) { setProducts([]); setLoading(false); return; }
      const rows: Product[] = [];
      let queryError: Error | null = null;
      for (let from = 0; from < 50000; from += 1000) {
        const result = await supabase.from("products")
          .select("id,supermarket_id,sku,barcode,name,brand,category,unit,is_active,created_at,updated_at")
          .in("supermarket_id", readable.map(b => b.id))
          .order("name", { ascending: true })
          .range(from, from + 999);
        if (result.error) { queryError = result.error; break; }
        const batch = (result.data ?? []) as Product[];
        rows.push(...batch);
        if (batch.length < 1000) break;
      }
      if (!alive) return;
      if (queryError) { setError("No se pudo consultar el catálogo autorizado. Revisa tu conexión y permisos."); setProducts([]); }
      else setProducts(rows);
      setLoading(false);
    }
    void load();
    return () => { alive = false; };
  }, [readable]);

  const filtered = useMemo(() => {
    const needle = search.trim().toLocaleLowerCase();
    return products.filter(p => (!activeOnly || p.is_active) && (!needle || [p.name,p.sku,p.barcode,p.brand,p.category].some(v => String(v ?? "").toLocaleLowerCase().includes(needle))));
  }, [products, search, activeOnly]);
  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const visible = filtered.slice(page * pageSize, (page + 1) * pageSize);

  return <section className="content products-page">
    <div className="welcome-row"><div><div className="eyebrow">CATÁLOGO · DATOS DE TU ORGANIZACIÓN</div><h1>Productos</h1><p>Consulta productos de las sucursales a las que tienes acceso.</p></div><div className="date-chip"><Package size={16}/> {filtered.length.toLocaleString("es-PA")} registros</div></div>
    <div className="security-strip"><Package size={17}/><span>Consulta autenticada</span><b>·</b><span>Alcance por sucursal</span><b>·</b><span>RLS de Supabase</span></div>
    <div className="products-controls"><label className="products-search"><Search size={17}/><input value={search} onChange={e=>{setSearch(e.target.value);setPage(0);}} placeholder="Buscar nombre, SKU, código de barras o marca"/></label><label className="products-active"><input type="checkbox" checked={activeOnly} onChange={e=>{setActiveOnly(e.target.checked);setPage(0);}}/> Solo activos</label><button className="outline-btn" onClick={()=>setPage(0)}><RefreshCw size={15}/> Reiniciar página</button></div>
    {error && <div className="error-banner"><AlertCircle size={16}/>{error}</div>}
    {!loading && !error && readable.length === 0 && <div className="panel empty-products"><b>Sin permiso de consulta</b><p>Tu cuenta no tiene products.read en las sucursales seleccionadas.</p></div>}
    {loading ? <div className="panel empty-products">Consultando catálogo autorizado…</div> : !error && readable.length > 0 && <div className="panel products-table-panel">
      <div className="products-table-wrap"><table className="products-table"><thead><tr><th>Producto</th><th>SKU</th><th>Código de barras</th><th>Marca</th><th>Categoría</th><th>Unidad</th><th>Sucursal</th><th>Estado</th></tr></thead><tbody>
      {visible.map(p=><tr key={p.id}><td><b>{p.name}</b></td><td>{p.sku || "—"}</td><td>{p.barcode || "—"}</td><td>{p.brand || "—"}</td><td>{p.category || "—"}</td><td>{p.unit || "—"}</td><td>{branchNames.get(p.supermarket_id) ?? ("Sucursal #" + p.supermarket_id)}</td><td><span className={p.is_active ? "status-pill active" : "status-pill"}>{p.is_active ? "Activo" : "Inactivo"}</span></td></tr>)}
      </tbody></table></div>
      {!visible.length && <div className="empty-products">No hay productos que coincidan con tu búsqueda.</div>}
      <div className="products-pagination"><span>Mostrando {filtered.length ? page*pageSize+1 : 0}–{Math.min((page+1)*pageSize,filtered.length)} de {filtered.length.toLocaleString("es-PA")}</span><div><button className="outline-btn" disabled={page===0} onClick={()=>setPage(p=>p-1)}>Anterior</button><span>Página {page+1} de {pageCount}</span><button className="outline-btn" disabled={page+1>=pageCount} onClick={()=>setPage(p=>p+1)}>Siguiente</button></div></div>
    </div>}
  </section>;
}
