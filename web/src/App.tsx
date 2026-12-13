import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { Session, User } from "@supabase/supabase-js";
import {
  Activity, AlertTriangle, ArrowDownRight, ArrowUpRight, BarChart3,
  Bell, Boxes, Building2, CheckCircle2, ChevronDown, CircleHelp,
  ClipboardList, Command, FileChartColumn, LayoutDashboard, LockKeyhole,
  LogOut, Menu, Package, Search, Settings2, ShieldCheck, Sparkles,
  TrendingUp, Users, X,
} from "lucide-react";
import { supabase, supabaseConfigured } from "./lib/supabase";

type Profile = {
  id: string;
  full_name: string | null;
  role: string;
  is_active: boolean;
  supermarket_id: number | null;
};

const nav = [
  { label: "General", items: [{ name: "Panel principal", icon: LayoutDashboard }] },
  { label: "Operaciones", items: [
    { name: "Inventario", icon: Boxes }, { name: "Productos", icon: Package },
    { name: "Ventas", icon: TrendingUp }, { name: "Precios", icon: BarChart3 },
    { name: "Importaciones", icon: ClipboardList },
  ]},
  { label: "Inteligencia", items: [
    { name: "Análisis", icon: Activity }, { name: "Reportes", icon: FileChartColumn },
  ]},
];

function Login({ onLogin }: { onLogin: (email: string, password: string) => Promise<void> }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError("");
    try { await onLogin(email.trim(), password); }
    catch (err) { setError(err instanceof Error ? err.message : "No se pudo iniciar sesión."); }
    finally { setBusy(false); }
  }
  return <main className="login-shell">
    <div className="login-glow" />
    <section className="login-card">
      <div className="brand-mark">PRI<span>·</span></div>
      <div className="eyebrow">PANAMA RETAIL INTELLIGENCE</div>
      <h1>Tu operación,<br/><em>bajo control.</em></h1>
      <p className="login-copy">Inteligencia y control para cada parte de tu negocio.</p>
      <form onSubmit={submit} className="login-form">
        <label>Correo electrónico<input type="email" autoComplete="username" required value={email} onChange={e=>setEmail(e.target.value)} placeholder="nombre@empresa.com"/></label>
        <label>Contraseña<input type="password" autoComplete="current-password" required value={password} onChange={e=>setPassword(e.target.value)} placeholder="Tu contraseña"/></label>
        {error && <div className="error-banner"><AlertTriangle size={16}/>{error}</div>}
        <button className="primary-btn" disabled={busy}>{busy ? "Verificando acceso…" : "Iniciar sesión"} <span>→</span></button>
      </form>
      <div className="login-security"><ShieldCheck size={15}/> Acceso protegido por Supabase Auth y permisos PRI</div>
    </section>
    <footer className="login-footer">PRI · PANAMA RETAIL INTELLIGENCE <span>PLATAFORMA EMPRESARIAL</span></footer>
  </main>;
}

function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const [profileError, setProfileError] = useState("");
  const [active, setActive] = useState("Panel principal");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (!supabase) { setLoading(false); return; }
    let alive = true;
    supabase.auth.getSession().then(({ data }) => {
      if (alive) setSession(data.session);
    }).finally(() => { if (alive) setLoading(false); });
    const { data: listener } = supabase.auth.onAuthStateChange((_event, next) => setSession(next));
    return () => { alive = false; listener.subscription.unsubscribe(); };
  }, []);

  useEffect(() => {
    let alive = true;
    async function loadProfile(user: User) {
      if (!supabase) return;
      setProfileError("");
      const { data, error } = await supabase.from("profiles")
        .select("id,full_name,role,is_active,supermarket_id")
        .eq("id", user.id).maybeSingle();
      if (!alive) return;
      if (error) { setProfile(null); setProfileError("No fue posible validar tu perfil PRI. Contacta al administrador."); return; }
      if (!data || !data.is_active) { setProfile(null); setProfileError("La cuenta no tiene un perfil PRI activo."); return; }
      setProfile(data as Profile);
    }
    if (session?.user) void loadProfile(session.user);
    else { setProfile(null); setProfileError(""); }
    return () => { alive = false; };
  }, [session]);

  async function login(email: string, password: string) {
    if (!supabase) throw new Error("La conexión de PRI no está configurada.");
    const { error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw error;
  }
  async function logout() {
    if (!supabase) return;
    const { error } = await supabase.auth.signOut();
    if (error) setNotice("No se pudo cerrar la sesión. Intenta nuevamente.");
  }

  if (!supabaseConfigured) return <main className="setup-screen"><div className="brand-mark">PRI<span>·</span></div><h1>Configuración pendiente</h1><p>Define VITE_SUPABASE_URL y VITE_SUPABASE_ANON_KEY en el entorno de despliegue. No uses la clave service_role en el navegador.</p></main>;
  if (loading || (session && !profile && !profileError)) return <div className="loading-screen"><div className="loader"/>Verificando sesión segura…</div>;
  if (!session) return <Login onLogin={login}/>;
  if (!profile) return <main className="setup-screen"><ShieldCheck size={34}/><h1>Acceso no validado</h1><p>{profileError || "No encontramos un perfil activo asociado a tu cuenta."}</p><button className="secondary-btn" onClick={logout}>Cerrar sesión</button></main>;

  const roleLabel = profile.role === "super_admin" ? "Super Admin" : profile.role;
  const displayName = profile.full_name || session.user.email?.split("@")[0] || "Usuario PRI";
  const initials = displayName.split(" ").slice(0,2).map(s=>s[0]).join("").toUpperCase();

  return <div className="app-shell">
    {mobileOpen && <button className="mobile-scrim" onClick={()=>setMobileOpen(false)} aria-label="Cerrar menú"/>}
    <aside className={mobileOpen ? "sidebar open" : "sidebar"}>
      <div className="sidebar-brand"><div className="brand-mark">PRI<span>·</span></div><div><b>PANAMA RETAIL</b><small>INTELLIGENCE</small></div><button className="icon-btn mobile-close" onClick={()=>setMobileOpen(false)}><X size={18}/></button></div>
      <div className="workspace-switch"><div className="workspace-icon"><Building2 size={17}/></div><div><small>ESPACIO DE TRABAJO</small><b>Mi organización</b></div><ChevronDown size={15}/></div>
      <div className="nav-scroll">{nav.map(group=><div className="nav-group" key={group.label}><div className="nav-label">{group.label}</div>{group.items.map(item=>{const Icon=item.icon;return <button key={item.name} className={active===item.name?"nav-item selected":"nav-item"} onClick={()=>{setActive(item.name);setMobileOpen(false);if(item.name!=="Panel principal")setNotice("Este módulo se conectará en la siguiente etapa de migración funcional.");}}><Icon size={17}/><span>{item.name}</span>{active===item.name&&<i/>}</button>;})}</div>)}</div>
      <div className="sidebar-bottom"><div className="help-card"><CircleHelp size={17}/><div><b>¿Necesitas ayuda?</b><small>Centro de soporte PRI</small></div></div><div className="user-mini"><div className="avatar">{initials}</div><div className="user-mini-info"><b>{displayName}</b><small>{roleLabel}</small></div><button className="icon-btn" onClick={logout} title="Cerrar sesión"><LogOut size={17}/></button></div></div>
    </aside>
    <main className="main-area">
      <header className="topbar"><button className="icon-btn menu-toggle" onClick={()=>setMobileOpen(true)}><Menu size={19}/></button><div className="breadcrumbs">PRI <span>/</span> {active}</div><div className="top-actions"><div className="search-box"><Search size={16}/><span>Buscar en PRI</span><kbd>⌘ K</kbd></div><button className="icon-btn" title="Notificaciones"><Bell size={18}/><i className="notification-dot"/></button><div className="top-avatar">{initials}</div></div></header>
      <div className="content">
        <div className="welcome-row"><div><div className="eyebrow">PANEL DE CONTROL <span className="live-dot"/> SESIÓN ACTIVA</div><h1>Buenos días, {displayName.split(" ")[0]}.</h1><p>Este es el resumen de tu espacio de trabajo.</p></div><div className="date-chip">{new Intl.DateTimeFormat("es-PA",{dateStyle:"full"}).format(new Date())}</div></div>
        {notice && <div className="notice"><span>{notice}</span><button onClick={()=>setNotice("")}><X size={15}/></button></div>}
        <div className="security-strip"><ShieldCheck size={17}/><span>Sesión autenticada</span><b>·</b><span>Perfil activo</span><b>·</b><span>Consultas protegidas por RLS de Supabase</span><CheckCircle2 size={16}/></div>
        <section className="section-heading"><div><h2>Vista general</h2><p>Indicadores operativos de tu organización</p></div><button className="outline-btn" onClick={()=>setNotice("Los indicadores aparecerán cuando se conecten las consultas autorizadas de cada módulo.")}><Settings2 size={15}/> Configurar vista</button></section>
        <div className="kpi-grid">
          <article className="kpi-card"><div className="kpi-top"><span>Ventas netas</span><span className="kpi-icon"><TrendingUp size={17}/></span></div><div className="kpi-value">—</div><div className="kpi-foot">Sin datos consultados <span>Real</span></div></article>
          <article className="kpi-card"><div className="kpi-top"><span>Productos activos</span><span className="kpi-icon"><Package size={17}/></span></div><div className="kpi-value">—</div><div className="kpi-foot">Sin datos consultados <span>Real</span></div></article>
          <article className="kpi-card"><div className="kpi-top"><span>Alertas de inventario</span><span className="kpi-icon warning"><AlertTriangle size={17}/></span></div><div className="kpi-value">—</div><div className="kpi-foot">Sin datos consultados <span>Real</span></div></article>
          <article className="kpi-card"><div className="kpi-top"><span>Organización</span><span className="kpi-icon"><Building2 size={17}/></span></div><div className="kpi-value org-value">{profile.supermarket_id ? "Asignada" : profile.role==="super_admin" ? "Plataforma" : "Pendiente"}</div><div className="kpi-foot">Contexto por validar <span>Seguro</span></div></article>
        </div>
        <div className="dashboard-grid"><section className="panel chart-panel"><div className="panel-head"><div><h3>Actividad comercial</h3><p>Ventas registradas por período</p></div><span className="panel-tag">DATOS REALES · PENDIENTE</span></div><div className="empty-chart"><div className="empty-chart-icon"><FileChartColumn size={23}/></div><b>Aún no hay indicadores conectados</b><p>Los gráficos se habilitarán al integrar las consultas de ventas con los permisos de tu organización.</p></div></section><section className="panel activity-panel"><div className="panel-head"><div><h3>Actividad reciente</h3><p>Eventos de tu espacio</p></div><button className="icon-btn"><ArrowUpRight size={16}/></button></div><div className="empty-activity"><Activity size={21}/><span>Sin eventos consultados</span></div></section></div>
        <div className="footer-note"><LockKeyhole size={14}/> PRI protege los datos mediante autenticación y políticas de acceso de la base de datos.</div>
      </div>
    </main>
  </div>;
}

export default App;
