import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { Session, User } from "@supabase/supabase-js";
import {
  Activity, AlertTriangle, ArrowRight, BarChart3, Bell, Boxes, Building2, CheckCircle2,
  ChevronDown, CircleHelp, ClipboardList, Eye, EyeOff, FileChartColumn,
  LayoutDashboard, LockKeyhole, LogOut, Menu, Package, Search, Settings2,
  ShieldCheck, TrendingUp, X, Store, Users, Blocks, ScrollText, Settings, BrainCircuit,
} from "lucide-react";
import { supabase, supabaseConfigured } from "./lib/supabase";
import { can, resolvePrincipal } from "./lib/workspace";
import type { Principal } from "./lib/workspace";
import { ProductsPage } from "./features/ProductsPage";
import { DashboardHeader } from "./components/DashboardHeader";
import { KpiCard } from "./components/KpiCard";
import { EmptyState } from "./components/EmptyState";
import { SecurityStatusBar } from "./components/SecurityStatusBar";
import { getShortcutLabel } from "./lib/format";
import { SuperAdminCenter } from "./components/SuperAdminCenter";
import { UserAccessCenter } from "./components/UserAccessCenter";
import { OwnerOrganizationCenter } from "./components/OwnerOrganizationCenter";
import { OwnerDashboard } from "./components/OwnerDashboard";
import { FoodTracePage } from "./features/FoodTracePage";
import { SuperAdminExtended } from "./components/SuperAdminExtended";
import { OrganizationOnboarding } from "./components/OrganizationOnboarding";
import { PriAIPage } from "./features/PriAIPage";
import { PriAIFloatingAssistant } from "./components/PriAIFloatingAssistant";
import { IntelligencePage } from "./features/IntelligencePage";
import { ImportCenter } from "./features/ImportCenter";
import { SalesPage } from "./features/SalesPage";
import { PricesPage } from "./features/PricesPage";
import { ReportsPage } from "./features/ReportsPage";

type Profile = Principal;

function authErrorMessage(error: unknown): string {
  const value = error as { message?: string; code?: string; status?: number };
  const message = String(value?.message ?? "").toLowerCase();
  const code = String(value?.code ?? "").toLowerCase();
  if (code.includes("email_not_confirmed") || message.includes("email not confirmed"))
    return "Tu correo todavía no está confirmado. Abre el enlace de confirmación más reciente que recibiste y vuelve a iniciar sesión.";
  if (code.includes("invalid_credentials") || message.includes("invalid login credentials"))
    return "El correo o la contraseña no coinciden. Comprueba ambos datos e inténtalo de nuevo.";
  if (message.includes("user not found"))
    return "No encontramos una cuenta con ese correo. Comprueba la dirección o crea una cuenta.";
  if (message.includes("already registered") || message.includes("user already exists"))
    return "Ya existe una cuenta con ese correo. Inicia sesión o utiliza la opción para recuperar tu contraseña.";
  if (message.includes("invalid email") || message.includes("email address"))
    return "El formato del correo no es válido. Revisa la dirección e inténtalo nuevamente.";
  if (message.includes("too many") || message.includes("rate limit") || value?.status === 429)
    return "Se realizaron demasiados intentos. Espera unos minutos antes de volver a intentarlo.";
  if (message.includes("captcha") || message.includes("security check"))
    return "La verificación de seguridad venció o no fue aceptada. Completa nuevamente el CAPTCHA.";
  if (message.includes("network") || message.includes("fetch") || message.includes("timeout"))
    return "No pudimos conectar con PRI. Comprueba tu conexión y vuelve a intentarlo.";
  if (message.includes("password should") || message.includes("password is") || message.includes("weak password"))
    return "La contraseña no cumple los requisitos de seguridad. Usa al menos 8 caracteres y combina mayúsculas, minúsculas, números y símbolos.";
  return "No se pudo completar el acceso. Inténtalo nuevamente; si el problema continúa, contacta al administrador de PRI.";
}

const nav = [
  { label: "General", items: [{ name: "Panel principal", icon: LayoutDashboard }] },
  { label: "Administración", items: [{ name: "Mi organización", icon: Building2 }, { name: "Usuarios y accesos", icon: Users }] },
  { label: "Centro de control", items: [
    { name: "Resumen de plataforma", icon: ShieldCheck },
    { name: "Organizaciones", icon: Building2 },
    { name: "Sucursales", icon: Store },
    { name: "Usuarios y accesos", icon: Users },
    { name: "Módulos y licencias", icon: Blocks },
    { name: "Auditoría", icon: ScrollText },
    { name: "Configuración global", icon: Settings },
    { name: "Vista previa del Workspace", icon: Eye },
    { name: "Diagnóstico de PRI AI", icon: BrainCircuit },
  ]},
  { label: "Operaciones", items: [
    { name: "Catálogo e Inventario", icon: Boxes },
    { name: "Ventas", icon: TrendingUp }, { name: "Precios", icon: BarChart3 },
    { name: "Importaciones", icon: ClipboardList }, { name: "FoodTrace", icon: ClipboardList },
  ]},
  { label: "Inteligencia", items: [
    { name: "Análisis", icon: Activity }, { name: "Reportes", icon: FileChartColumn }, { name: "PRI AI", icon: BrainCircuit },
  ]},
];

function Login({ onLogin, onSignUp }: { onLogin: (email: string, password: string, captchaToken: string) => Promise<void>; onSignUp: (fullName: string, email: string, password: string, captchaToken: string) => Promise<void> }) {
  const [email, setEmail] = useState("");
  const [registering, setRegistering] = useState(false);
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [captchaToken, setCaptchaToken] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [recovering, setRecovering] = useState(false);
  const [recoveryStep, setRecoveryStep] = useState<"email" | "code">("email");
  const [recoveryCode, setRecoveryCode] = useState("");
  const [notice, setNotice] = useState("");
  const siteKey = import.meta.env.VITE_TURNSTILE_SITE_KEY as string | undefined;
  useEffect(() => {
    if (!siteKey) return;
    let widgetId: string | undefined;
    const render = () => {
      const target = document.getElementById("pri-turnstile");
      if (!target || !window.turnstile || widgetId) return;
      widgetId = window.turnstile.render(target, {
        sitekey: siteKey, theme: "dark", size: "flexible", appearance: "always",
        callback: token => setCaptchaToken(token),
        "expired-callback": () => setCaptchaToken(""),
        "error-callback": () => setCaptchaToken(""),
      });
    };
    const script = document.querySelector<HTMLScriptElement>("script[data-pri-turnstile]");
    if (window.turnstile) render();
    else script?.addEventListener("load", render);
    return () => {
      script?.removeEventListener("load", render);
      if (widgetId && window.turnstile) window.turnstile.remove(widgetId);
    };
  }, [siteKey]);
  async function submit(e: FormEvent) {
    e.preventDefault(); setBusy(true); setError(""); setNotice("");
    const needsCaptcha = !recovering || recoveryStep === "email";
    if (needsCaptcha && !captchaToken) { setError("Completa la verificación de seguridad para continuar."); setBusy(false); return; }
    try {
      if (recovering && recoveryStep === "email") {
        if (!supabase) throw new Error("La conexión de PRI no está configurada.");
        const { error } = await supabase.auth.resetPasswordForEmail(email.trim(), { redirectTo: `${window.location.origin}/`, captchaToken });
        if (error) throw error;
        setRecoveryStep("code");
        setNotice("Si el correo está registrado, recibirás un código. Introdúcelo aquí para continuar.");
      } else if (recovering) {
        if (!supabase) throw new Error("La conexión de PRI no está configurada.");
        const { error } = await supabase.auth.verifyOtp({ email: email.trim(), token: recoveryCode.trim(), type: "recovery" });
        if (error) throw error;
      } else if (registering) {
        if (fullName.trim().length < 2) throw new Error("Indica tu nombre completo.");
        await onSignUp(fullName.trim(), email.trim(), password, captchaToken);
        setNotice("Cuenta creada. Si el correo requiere confirmación, revisa tu bandeja de entrada para activar el acceso a PRI. Abre el enlace en este mismo navegador.");
        setRegistering(false);
        setPassword("");
        setCaptchaToken("");
        const captchaTarget = document.getElementById("pri-turnstile");
        if (captchaTarget && window.turnstile) window.turnstile.reset(captchaTarget);
      } else await onLogin(email.trim(), password, captchaToken);
    }
    catch (err) {
      setError(recovering && recoveryStep === "code"
        ? "El código no es válido o ha vencido. Comprueba el correo o solicita uno nuevo."
        : recovering
          ? authErrorMessage(err)
          : registering
            ? authErrorMessage(err)
            : authErrorMessage(err));
      if (needsCaptcha) {
        setCaptchaToken("");
        const target = document.getElementById("pri-turnstile");
        if (target && window.turnstile) window.turnstile.reset(target);
      }
    } finally { setBusy(false); }
  }
  return <main className="login-shell login-layout">
    <section className="login-showcase">
      <div className="showcase-orbit orbit-one"/><div className="showcase-orbit orbit-two"/>
      <div className="showcase-brand"><div className="brand-mark">PRI<span>·</span></div><div><b>PANAMA RETAIL</b><small>INTELLIGENCE</small></div></div>
      <div className="showcase-copy">
        <div className="eyebrow"><span className="live-dot"/> INTELIGENCIA PARA EL RETAIL</div>
        <h1>Tu negocio.<br/><em>Una visión más clara.</em></h1>
        <p>Conecta las operaciones de tu empresa en un solo espacio: productos, inventario, ventas e inteligencia comercial.</p>
      </div>
      <div className="showcase-preview">
        <div className="preview-top"><div><span className="preview-kicker">PRI WORKSPACE</span><b>Centro de operaciones</b></div><span className="preview-status"><i/> PLATAFORMA</span></div>
        <div className="preview-modules">
          <div className="preview-module"><span className="preview-icon"><Boxes size={17}/></span><span><b>Inventario</b><small>Existencias y movimientos</small></span></div>
          <div className="preview-module"><span className="preview-icon"><Package size={17}/></span><span><b>Productos</b><small>Catálogo centralizado</small></span></div>
          <div className="preview-module"><span className="preview-icon"><TrendingUp size={17}/></span><span><b>Ventas</b><small>Rendimiento comercial</small></span></div>
          <div className="preview-module"><span className="preview-icon"><Activity size={17}/></span><span><b>PRI Intelligence</b><small>Análisis para decidir mejor</small></span></div>
        </div>
        <div className="preview-foot"><ShieldCheck size={15}/> Acceso por organización, sucursal y permisos</div>
      </div>
      <div className="showcase-bottom"><span>CONTROL OPERATIVO</span><i/><span>DATOS PROTEGIDOS</span><i/><span>DECISIONES INFORMADAS</span></div>
    </section>
    <section className="login-panel">
      <div className="login-card">
        <div className="login-mobile-brand"><div className="brand-mark">PRI<span>·</span></div></div>
        <div className="login-heading"><div className="eyebrow">{registering ? "COMIENZA CON PRI" : "BIENVENIDO DE NUEVO"}</div><h2>{registering ? "Crea tu cuenta" : "Inicia sesión"}</h2><p>{registering ? "Registra tu cuenta y después crea tu organización y primera sucursal." : "Accede al espacio de trabajo de tu organización."}</p></div>
        <form onSubmit={submit} className="login-form">
          {registering && <label>Nombre completo<input type="text" autoComplete="name" required minLength={2} maxLength={120} value={fullName} onChange={e=>{setFullName(e.target.value);setError("");}} placeholder="Tu nombre y apellido"/></label>}
          <label>Correo electrónico<input type="email" autoComplete="email" required value={email} readOnly={recovering && recoveryStep === "code"} onChange={e=>{setEmail(e.target.value);setError("");}} placeholder="nombre@empresa.com" aria-invalid={!!error}/></label>
          {!recovering && <label className="password-label"><span>Contraseña<button type="button" className="forgot-link" onClick={()=>{setRecovering(true);setRegistering(false);setError("");setNotice("");}}>¿Olvidaste tu contraseña?</button></span><span className="password-field"><input type={showPassword ? "text" : "password"} autoComplete={registering ? "new-password" : "current-password"} required minLength={registering ? 8 : undefined} value={password} onChange={e=>{setPassword(e.target.value);setError("");}} placeholder="Tu contraseña" aria-invalid={!!error}/><button type="button" className="password-toggle" onClick={()=>setShowPassword(v=>!v)} aria-label={showPassword ? "Ocultar contraseña" : "Mostrar contraseña"}>{showPassword ? <EyeOff size={17}/> : <Eye size={17}/>}</button></span></label>}
          {recovering && (recoveryStep === "email"
            ? <p className="recovery-hint">Te enviaremos un código al correo para verificar tu identidad.</p>
            : <><p className="recovery-hint">Introduce el código que enviamos a <b>{email}</b>.</p><label>Código de recuperación<input type="text" inputMode="numeric" autoComplete="one-time-code" required maxLength={8} value={recoveryCode} onChange={e=>{setRecoveryCode(e.target.value.replace(/\s/g, ""));setError("");}} placeholder="Pega aquí el código"/></label></>)}
          <div className="turnstile-wrap" style={{ display: !recovering || recoveryStep === "email" ? undefined : "none" }}><div id="pri-turnstile"/>{!siteKey && <small>Falta configurar VITE_TURNSTILE_SITE_KEY.</small>}</div>
          {error && <div className="error-banner" role="alert"><AlertTriangle size={16}/>{error}</div>}
          {notice && <div className="success-banner" role="status">{notice}</div>}
          <button className="primary-btn" disabled={busy || !email.trim() || (recovering ? recoveryStep === "email" ? !siteKey || !captchaToken : !recoveryCode.trim() : !siteKey || !captchaToken)}>{busy ? <><span className="button-spinner"/> {recovering ? recoveryStep === "email" ? "Enviando…" : "Verificando…" : "Entrando…"}</> : recovering ? recoveryStep === "email" ? "Enviar código" : "Verificar código" : registering ? "Crear cuenta" : "Entrar a PRI"} {!busy && <span>→</span>}</button>
          {!recovering && <button type="button" className="back-login-link" onClick={()=>{setRegistering(v=>!v);setError("");setNotice("");setPassword("");setFullName("");}}>{registering ? "¿Ya tienes cuenta? Inicia sesión" : "¿Nuevo en PRI? Crea tu cuenta"}</button>}
          {recovering && <button type="button" className="back-login-link" onClick={()=>{setRecovering(false);setRecoveryStep("email");setRecoveryCode("");setError("");setNotice("");}}>Volver a iniciar sesión</button>}
        </form>
        <div className="login-security"><ShieldCheck size={15}/> Acceso protegido por Supabase Auth y permisos PRI</div>
      </div>
      <footer className="login-panel-footer"><span>PRI · PANAMA RETAIL INTELLIGENCE</span><span>PLATAFORMA EMPRESARIAL</span></footer>
    </section>
  </main>;
}

function RecoveryPassword() {
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  async function save(e: FormEvent) {
    e.preventDefault(); setError("");
    if (password.length < 8) { setError("La contraseña debe tener al menos 8 caracteres."); return; }
    if (password !== confirm) { setError("Las contraseñas no coinciden."); return; }
    if (!supabase) { setError("La conexión de PRI no está configurada."); return; }
    setBusy(true);
    const { error: updateError } = await supabase.auth.updateUser({ password });
    if (updateError) {
      const message = updateError.message.toLowerCase();
      if (message.includes("should contain at least one character") || message.includes("password does not meet")) {
        setError("La contraseña debe incluir al menos una minúscula, una mayúscula, un número y un símbolo (por ejemplo: ! o #).");
      } else if (message.includes("same_password") || message.includes("different from the old password")) {
        setError("La nueva contraseña debe ser diferente de la que usas actualmente.");
      } else {
        setError(updateError.message || "No se pudo actualizar la contraseña. Solicita un nuevo código e inténtalo otra vez.");
      }
      setBusy(false);
      return;
    }
    setDone(true);
    await supabase.auth.signOut();
    setBusy(false);
  }
  return <main className="recovery-screen"><form className="recovery-card" onSubmit={save}>
    <div className="brand-mark">PRI<span>·</span></div>
    <div className="eyebrow">SEGURIDAD DE CUENTA</div>
    <h1>Crear nueva contraseña</h1>
    <p>Elige una contraseña nueva para volver a acceder a PRI. Debe incluir mayúscula, minúscula, número y símbolo; mínimo 8 caracteres.</p>
    {done ? <div className="success-banner">Tu contraseña se actualizó. Ya puedes iniciar sesión con tus nuevos datos.</div> : <>
      <label>Nueva contraseña<input type="password" autoComplete="new-password" minLength={8} required value={password} onChange={e=>setPassword(e.target.value)} placeholder="Mínimo 8 caracteres"/></label>
      <label>Confirmar contraseña<input type="password" autoComplete="new-password" minLength={8} required value={confirm} onChange={e=>setConfirm(e.target.value)} placeholder="Repite la contraseña"/></label>
      {error && <div className="error-banner" role="alert">{error}</div>}
      <button className="primary-btn" disabled={busy}>{busy ? <><span className="button-spinner"/> Actualizando…</> : "Guardar contraseña"}</button>
    </>}
  </form></main>;
}

function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [recoveryMode, setRecoveryMode] = useState(false);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [selectedOrganizationId, setSelectedOrganizationId] = useState<number | "all">("all");
  const [selectedBranchId, setSelectedBranchId] = useState<number | "all">("all");
  const [loading, setLoading] = useState(true);
  const [profileError, setProfileError] = useState("");
  const [profileRetry, setProfileRetry] = useState(0);
  const [active, setActive] = useState("Panel principal");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const [authSuccessNotice, setAuthSuccessNotice] = useState("");

  useEffect(() => {
    if (!supabase) { setLoading(false); return; }
    let alive = true;
    const { data: listener } = supabase.auth.onAuthStateChange((event, next) => {
      if (!alive) return;
      setSession(next);
      if (event === "SIGNED_IN" && next?.user) {
        const pendingEmail = window.localStorage.getItem("pri_pending_email_confirmation");
        if (pendingEmail && pendingEmail.toLowerCase() === (next.user.email ?? "").toLowerCase() && next.user.email_confirmed_at) {
          window.localStorage.removeItem("pri_pending_email_confirmation");
          setAuthSuccessNotice("¡Registro completado con éxito! Tu correo electrónico ha sido verificado. Ya puedes comenzar a configurar tu espacio de trabajo en PRI.");
        }
      }
      if (event === "PASSWORD_RECOVERY") setRecoveryMode(true);
      if (event === "SIGNED_OUT") { setRecoveryMode(false); setProfile(null); setProfileError(""); }
    });
    void supabase.auth.getSession().then(({ data, error }) => {
      if (!alive) return;
      if (error) setProfileError("No pudimos recuperar la sesión guardada. Recarga la página e inténtalo nuevamente.");
      setSession(data.session);
      const pendingEmail = window.localStorage.getItem("pri_pending_email_confirmation");
      if (data.session?.user && pendingEmail && pendingEmail.toLowerCase() === (data.session.user.email ?? "").toLowerCase() && data.session.user.email_confirmed_at) {
        window.localStorage.removeItem("pri_pending_email_confirmation");
        setAuthSuccessNotice("¡Registro completado con éxito! Tu correo electrónico ha sido verificado. Ya puedes comenzar a configurar tu espacio de trabajo en PRI.");
      }
    }).catch(() => {
      if (alive) setProfileError("No pudimos comprobar tu sesión por un problema de conexión.");
    }).finally(() => { if (alive) setLoading(false); });
    return () => { alive = false; listener.subscription.unsubscribe(); };
  }, []);

  // End authenticated sessions after 30 minutes without user activity.
  // Supabase's persistent browser storage lets email confirmation complete
  // PKCE even when the mail client opens a separate tab.
  useEffect(() => {
    const authClient = supabase;
    if (!session?.user || !authClient || recoveryMode) return;
    const IDLE_TIMEOUT_MS = 30 * 60 * 1000;
    let timeoutId: number | undefined;

    const signOutAfterInactivity = () => {
      void authClient.auth.signOut();
    };
    const resetIdleTimeout = () => {
      if (timeoutId !== undefined) window.clearTimeout(timeoutId);
      timeoutId = window.setTimeout(signOutAfterInactivity, IDLE_TIMEOUT_MS);
    };
    const activityEvents: Array<keyof WindowEventMap> = [
      "pointerdown", "pointermove", "keydown", "scroll", "touchstart",
    ];

    resetIdleTimeout();
    activityEvents.forEach(eventName =>
      window.addEventListener(eventName, resetIdleTimeout, { passive: true }),
    );

    return () => {
      if (timeoutId !== undefined) window.clearTimeout(timeoutId);
      activityEvents.forEach(eventName =>
        window.removeEventListener(eventName, resetIdleTimeout),
      );
    };
  }, [session?.user.id, recoveryMode]);

  useEffect(() => {
    let alive = true;
    async function loadProfile(user: User) {
      if (!supabase) return;
      setProfile(null);
      setProfileError("");
      try {
        const resolved = await resolvePrincipal(user);
        if (alive) setProfile(resolved);
      } catch (err) {
        if (!alive) return;
        setProfile(null);
        setProfileError(err instanceof Error ? err.message : "No fue posible verificar tu autorización PRI.");
        // Do not destroy a valid Supabase session because a profile/RLS query
        // failed. Keep the user signed in and offer a safe retry.
      }
    }
    if (session?.user && !recoveryMode) void loadProfile(session.user);
    else if (!session?.user) { setProfile(null); setProfileError(""); setSelectedOrganizationId("all"); setSelectedBranchId("all"); }
    return () => { alive = false; };
  }, [session?.user?.id, recoveryMode, profileRetry]);

  async function login(email: string, password: string, captchaToken: string) {
    if (!supabase) throw new Error("La conexión de PRI no está configurada.");
    const { error } = await supabase.auth.signInWithPassword({ email, password, options: { captchaToken } });
    if (error) throw error;
  }
  async function signUp(fullName: string, email: string, password: string, captchaToken: string) {
    if (!supabase) throw new Error("La conexión de PRI no está configurada.");
    const { data, error } = await supabase.auth.signUp({ email, password, options: { data: { full_name: fullName }, captchaToken, emailRedirectTo: `${window.location.origin}/` } });
    if (error) throw error;
    if (!data.session) window.localStorage.setItem("pri_pending_email_confirmation", email.trim().toLowerCase());
  }
  async function refreshPrincipal() {
    if (!session?.user) return;
    setProfile(await resolvePrincipal(session.user));
  }
  async function logout() {
    if (!supabase) return;
    const { error } = await supabase.auth.signOut();
    if (error) setNotice("No se pudo cerrar la sesión. Intenta nuevamente.");
  }

  if (!supabaseConfigured) return <main className="setup-screen"><div className="brand-mark">PRI<span>·</span></div><h1>Configuración pendiente</h1><p>Define VITE_SUPABASE_URL y VITE_SUPABASE_ANON_KEY en el entorno de despliegue. No uses la clave service_role en el navegador.</p></main>;
  if (recoveryMode && session) return <RecoveryPassword/>;
  if (loading || (session && !profile && !profileError)) return <div className="loading-screen"><div className="loader"/><span>{authSuccessNotice ? "¡Correo verificado! Estamos preparando tu espacio de trabajo…" : "Verificando sesión segura…"}</span></div>;
  if (!session) return <Login onLogin={login} onSignUp={signUp}/>;
  if (!profile) return <main className="setup-screen"><ShieldCheck size={34}/><h1>No pudimos validar tu espacio de trabajo</h1><p>{profileError || "No encontramos un perfil activo asociado a tu cuenta."}</p><div className="setup-actions"><button className="primary-btn" onClick={()=>{setProfileError("");setProfileRetry(value=>value+1);}}>Reintentar validación</button><button className="secondary-btn" onClick={logout}>Cerrar sesión</button></div><p className="setup-help">Tu sesión se mantiene protegida. Si el problema continúa, comparte este mensaje con soporte PRI.</p></main>;

  if (profile.needs_organization_setup && authSuccessNotice) return <main className="email-verified-screen">
    <div className="email-verified-glow email-verified-glow-one"/>
    <div className="email-verified-glow email-verified-glow-two"/>
    <section className="email-verified-card" role="status" aria-live="polite">
      <div className="email-verified-brand"><div className="brand-mark">PRI<span>·</span></div><div><b>PANAMA RETAIL</b><small>INTELLIGENCE</small></div></div>
      <div className="email-verified-icon"><CheckCircle2 size={34} strokeWidth={2.2}/></div>
      <div className="eyebrow">VERIFICACIÓN COMPLETADA</div>
      <h1>¡Tu correo está<br/><em>verificado!</em></h1>
      <p className="email-verified-lead">Tu cuenta PRI está lista. Ya puedes configurar el espacio de trabajo de tu empresa y comenzar a conectar tus operaciones.</p>
      <div className="email-verified-detail"><ShieldCheck size={18}/><span><b>Cuenta confirmada</b><small>Tu dirección de correo fue validada de forma segura.</small></span></div>
      <button className="email-verified-continue" onClick={() => setAuthSuccessNotice("")}>Configurar mi espacio de trabajo <ArrowRight size={18}/></button>
      <div className="email-verified-footer">PRI · PANAMA RETAIL INTELLIGENCE</div>
    </section>
  </main>;
  if (profile.needs_organization_setup) return <OrganizationOnboarding fullName={profile.full_name} email={profile.email} onComplete={refreshPrincipal} onLogout={logout}/>;

  const selectedRoleSlugs = profile.organization_roles
    .filter(role => selectedOrganizationId === "all" || role.organization_id === selectedOrganizationId)
    .map(role => role.role_slug);
  const uniqueSelectedRoles = [...new Set(selectedRoleSlugs)];
  const activeRoleSlug = profile.is_super_admin
    ? "super_admin"
    : uniqueSelectedRoles.length === 1 ? uniqueSelectedRoles[0] : uniqueSelectedRoles.length > 1 ? "multi" : "employee";
  const roleLabels: Record<string, string> = {
    super_admin: "Super Admin", owner: "Owner", manager: "Manager",
    analyst: "Analyst", employee: "Employee", multi: "Acceso multi-organización",
  };
  const roleLabel = roleLabels[activeRoleSlug] ?? "Employee";
  const roleWorkspace = (() => {
    if (activeRoleSlug === "super_admin") return {
      title: "Centro de control",
      subtitle: "Administración global de PRI. El acceso comercial a cada organización requiere autorización independiente.",
      scope: "Plataforma"
    };
    if (activeRoleSlug === "owner") return {
      title: "Workspace del Owner",
      subtitle: "Supervisa tu organización, sus sucursales, usuarios y operación desde un único espacio.",
      scope: "Organización autorizada"
    };
    if (activeRoleSlug === "manager") return {
      title: "Workspace del Manager",
      subtitle: "Gestiona la operación diaria y los indicadores de las sucursales que tienes asignadas.",
      scope: "Sucursales asignadas"
    };
    if (activeRoleSlug === "analyst") return {
      title: "Workspace del Analyst",
      subtitle: "Consulta ventas, productos, inventario e inteligencia dentro del alcance autorizado.",
      scope: "Análisis de solo lectura"
    };
    if (activeRoleSlug === "multi") return {
      title: "Workspace multi-organización",
      subtitle: "Selecciona una organización para ver la experiencia y el alcance de tu rol en ella.",
      scope: "Varias organizaciones"
    };
    return {
      title: "Workspace del Employee",
      subtitle: "Accede a las herramientas operativas habilitadas para tus tareas y sucursales asignadas.",
      scope: "Operación asignada"
    };
  })();
  const displayName = profile.full_name || session.user.email?.split("@")[0] || "Usuario PRI";
  const initials = displayName.split(" ").slice(0,2).map(s=>s[0]).join("").toUpperCase();
  const selectedOrganization = selectedOrganizationId === "all"
    ? null
    : profile.organizations.find(org => org.id === selectedOrganizationId) ?? null;
  const organizationBranches = selectedOrganization
    ? profile.branches.filter(branch => branch.organization_id === selectedOrganization.id)
    : profile.branches;
  const visibleBranches = selectedBranchId === "all"
    ? organizationBranches
    : organizationBranches.filter(branch => branch.id === selectedBranchId);
  const canImport = profile.is_super_admin || visibleBranches.some(branch => can(profile, "imports.read", { branchId: branch.id }));
  const hasPermission = (permission: string) => profile.is_super_admin
    || profile.organization_roles.some(role => role.role_slug === "owner"
      && (selectedOrganizationId === "all" || role.organization_id === selectedOrganizationId))
    || visibleBranches.some(branch => can(profile, permission, { branchId: branch.id }));
  const scopeOrganizationIds = [...new Set(visibleBranches.map(branch => branch.organization_id))];
  const scopedOrganizationIds = scopeOrganizationIds.length ? scopeOrganizationIds : profile.organizations.map(org => org.id);
  const moduleEnabled = (moduleKey: string) => profile.is_super_admin || (scopedOrganizationIds.length > 0 && scopedOrganizationIds.every(id => profile.enabled_modules_by_organization[String(id)]?.includes(moduleKey)));
  const visibleNav = nav.map(group => ({ ...group, items: group.items.filter(item => {
    if (group.label === "Centro de control") return profile.is_super_admin;
    if (group.label === "Administración") return !profile.is_super_admin && profile.organization_roles.some(role => role.role_slug === "owner" && (selectedOrganizationId === "all" || role.organization_id === selectedOrganizationId));
    // Catálogo e Inventario unifica las antiguas entradas de Productos e Inventario.
    // Debe mostrarse si el usuario puede consultar cualquiera de las dos áreas.
    if (item.name === "Catálogo e Inventario") return (hasPermission("products.read") || hasPermission("inventory.read")) && moduleEnabled("retail_core");
    if (item.name === "Reportes") return hasPermission("reports.read") && hasPermission("sales.read") && moduleEnabled("retail_core");
    const required: Record<string, string> = { Inventario: "inventory.read", Productos: "products.read", Ventas: "sales.read", Precios: "prices.read", Importaciones: "imports.read", FoodTrace: "inventory.read", Análisis: "intelligence.evaluations.read", Reportes: "reports.read" };
    const module = ["Análisis","PRI AI"].includes(item.name) ? "pri_intelligence" : item.name === "FoodTrace" ? "foodtrace" : ["Inventario","Productos","Ventas","Precios","Importaciones","Reportes"].includes(item.name) ? "retail_core" : null;
    if (item.name === "PRI AI") return moduleEnabled("pri_intelligence");
    return item.name === "Panel principal" || (required[item.name] ? hasPermission(required[item.name]) && (!module || moduleEnabled(module)) : false);
  }) })).filter(group => group.items.length > 0);

  const adminSections = ["Resumen de plataforma", "Organizaciones", "Sucursales", "Usuarios y accesos", "Módulos y licencias", "Auditoría", "Configuración global", "Vista previa del Workspace", "Diagnóstico de PRI AI"];
  const isAdminSection = profile.is_super_admin && adminSections.includes(active);

  return <div className="app-shell">
    {mobileOpen && <button className="mobile-scrim" onClick={()=>setMobileOpen(false)} aria-label="Cerrar menú"/>}
    <aside className={mobileOpen ? "sidebar open" : "sidebar"}>
      <div className="sidebar-brand"><div className="brand-mark">PRI<span>·</span></div><div><b>PANAMA RETAIL</b><small>INTELLIGENCE</small></div><button className="icon-btn mobile-close" onClick={()=>setMobileOpen(false)}><X size={18}/></button></div>
      <details className="workspace-menu">
        <summary className="workspace-switch" aria-label="Seleccionar organización">
          <span className="workspace-icon"><Building2 size={17}/></span>
          <span className="workspace-switch-copy">
            <small>ORGANIZACIÓN</small>
            <b>{selectedOrganization?.name ?? (profile.organizations.length === 1 ? profile.organizations[0].name : "Todas las organizaciones")}</b>
          </span>
          <ChevronDown size={15}/>
        </summary>
        <div className="workspace-options">
          {profile.organizations.length > 1 && <button type="button" className={selectedOrganizationId === "all" ? "workspace-option selected" : "workspace-option"} onClick={event=>{setSelectedOrganizationId("all");setSelectedBranchId("all");event.currentTarget.closest("details")?.removeAttribute("open");}}>
            <span>Todas las organizaciones</span>{selectedOrganizationId === "all" && <ShieldCheck size={15}/>}
          </button>}
          {profile.organizations.map(org=><button type="button" key={org.id} className={selectedOrganizationId === org.id ? "workspace-option selected" : "workspace-option"} onClick={event=>{setSelectedOrganizationId(org.id);setSelectedBranchId("all");setActive("Panel principal");setNotice("");event.currentTarget.closest("details")?.removeAttribute("open");}}>
            <span>{org.name}</span>{selectedOrganizationId === org.id && <ShieldCheck size={15}/>}
          </button>)}
        </div>
      </details>
      <div className="nav-scroll">{visibleNav.map(group=><div className="nav-group" key={group.label}><div className="nav-label">{group.label}</div>{group.items.map(item=>{const Icon=item.icon;return <button key={item.name} className={active===item.name?"nav-item selected":"nav-item"} onClick={()=>{setActive(item.name);setMobileOpen(false);if(adminSections.includes(item.name))setNotice("");else if(item.name==="Ventas")setNotice("");else if(item.name!=="Panel principal")setNotice("La autorización está verificada. La pantalla operativa se habilitará al completar su migración funcional.");else setNotice("");}}><Icon size={17}/><span>{item.name}</span>{active===item.name&&<i/>}</button>;})}</div>)}</div>
      <div className="sidebar-bottom"><div className="help-card"><CircleHelp size={17}/><div><b>¿Necesitas ayuda?</b><small>Centro de soporte PRI</small></div></div><div className="user-mini"><div className="avatar">{initials}</div><div className="user-mini-info"><b>{displayName}</b><small>{roleLabel}</small></div><button className="icon-btn" onClick={logout} title="Cerrar sesión"><LogOut size={17}/></button></div></div>
    </aside>
    <main className="main-area">
      {authSuccessNotice && <div className="success-banner" role="status">{authSuccessNotice}</div>}
      <header className="topbar"><button className="icon-btn menu-toggle" onClick={()=>setMobileOpen(true)}><Menu size={19}/></button><div className="breadcrumbs">PRI <span>/</span> {active}</div><div className="top-actions"><div className="search-box"><Search size={16}/><span>Buscar en PRI</span><kbd>{getShortcutLabel()}</kbd></div><button className="icon-btn" title="Notificaciones"><Bell size={18}/><i className="notification-dot"/></button><div className="top-avatar">{initials}</div></div></header>
      {active === "Mi organización" && !profile.is_super_admin ? <OwnerOrganizationCenter principal={profile} selectedOrganizationId={selectedOrganizationId}/> : active === "Panel principal" && activeRoleSlug === "owner" ? <OwnerDashboard branches={visibleBranches} selectedBranchId={selectedBranchId} organizationName={selectedOrganization?.name ?? (profile.organizations.length === 1 ? profile.organizations[0].name : "tus organizaciones")}/> : active === "Usuarios y accesos" ? <UserAccessCenter principal={profile} selectedOrganizationId={selectedOrganizationId}/> : ["Vista previa del Workspace", "Diagnóstico de PRI AI"].includes(active) && profile.is_super_admin ? <SuperAdminExtended section={active === "Diagnóstico de PRI AI" ? "PRI AI" : active}/> : isAdminSection ? <SuperAdminCenter section={active} organizations={profile.organizations} branches={profile.branches} onNavigate={setActive} principal={profile}/> : active === "PRI AI" && moduleEnabled("pri_intelligence") ? <PriAIPage key={profile.user_id} principal={profile} organizationName={selectedOrganization?.name ?? (profile.organizations.length === 1 ? profile.organizations[0].name : "Organizaciones autorizadas")} organizationId={selectedOrganization?.id ?? (profile.organizations.length === 1 ? profile.organizations[0].id : null)} branches={profile.branches} initialBranchId={selectedBranchId === "all" ? null : selectedBranchId}/> : active === "Análisis" && moduleEnabled("pri_intelligence") && hasPermission("intelligence.evaluations.read") ? <IntelligencePage branches={visibleBranches}/> : active === "Catálogo e Inventario" && moduleEnabled("retail_core") && (hasPermission("products.read") || hasPermission("inventory.read")) ? <ProductsPage principal={profile} branches={visibleBranches}/> : active === "FoodTrace" && moduleEnabled("foodtrace") && hasPermission("inventory.read") ? <FoodTracePage principal={profile} branches={visibleBranches}/> : active === "Ventas" && moduleEnabled("retail_core") && hasPermission("sales.read") ? <SalesPage principal={profile} branches={visibleBranches} selectedBranchId={selectedBranchId}/> : active === "Precios" && moduleEnabled("retail_core") && hasPermission("prices.read") ? <PricesPage principal={profile} branches={visibleBranches}/> : active === "Reportes" && moduleEnabled("retail_core") && hasPermission("reports.read") && hasPermission("sales.read") ? <ReportsPage principal={profile} branches={visibleBranches}/> : active === "Importaciones" && canImport ? <ImportCenter principal={profile} branches={visibleBranches} selectedBranchId={selectedBranchId}/> : <div className="content">
        <DashboardHeader
          firstName={displayName}
          scopeSelector={
            <label className="branch-select-label">
              <span className="branch-select-label__caption"><Store size={14} aria-hidden="true"/> Sucursal activa</span>
              <select aria-label="Seleccionar sucursal autorizada" value={selectedBranchId} onChange={e=>setSelectedBranchId(e.target.value === "all" ? "all" : Number(e.target.value))}>
                <option value="all">Todas las sucursales ({organizationBranches.length})</option>
                {organizationBranches.map(branch=><option key={branch.id} value={branch.id}>{branch.name}</option>)}
              </select>
            </label>
          }
        />
        {notice && <div className="notice"><span>{notice}</span><button onClick={()=>setNotice("")}><X size={15}/></button></div>}
        <section className="workspace-scope" aria-label="Alcance autorizado">
          <span className="workspace-scope__icon"><ShieldCheck size={18} aria-hidden="true"/></span>
          <span className="workspace-scope__copy"><small>ALCANCE AUTORIZADO</small><strong>{roleWorkspace.scope}</strong></span>
          <span className="workspace-scope__status">Verificado</span>
        </section>
        <SecurityStatusBar role={activeRoleSlug} sessionVerified={!!session.user.id} profileVerified={profile.user_id === session.user.id} />
        <section className="section-heading"><div><h2>{roleWorkspace.title}</h2><p>{roleWorkspace.subtitle}</p></div><button className="outline-btn" onClick={()=>setNotice("Los indicadores aparecerán cuando se conecten las consultas autorizadas de cada módulo.")}><Settings2 size={15}/> Configurar vista</button></section>
        <div className="kpi-grid">
          <KpiCard label="Ventas netas" icon={<TrendingUp size={17}/>} status="empty"
            emptyHint="Importa tus ventas para consultar este indicador."
            onEmptyAction={canImport ? ()=>{setActive("Importaciones");setNotice("");} : undefined}
            emptyActionLabel={canImport ? "Importar datos" : undefined} />
          <KpiCard label="Productos activos" icon={<Package size={17}/>} status="empty"
            emptyHint="Los productos aparecerán cuando exista información consultable."
            onEmptyAction={canImport ? ()=>{setActive("Importaciones");setNotice("");} : undefined}
            emptyActionLabel={canImport ? "Importar datos" : undefined} />
          <KpiCard label="Alertas de inventario" icon={<AlertTriangle size={17}/>} status="empty"
            emptyHint="Las alertas se mostrarán cuando el módulo tenga datos."
            tone="default"
            onEmptyAction={canImport ? ()=>{setActive("Importaciones");setNotice("");} : undefined}
            emptyActionLabel={canImport ? "Importar datos" : undefined} />
          <KpiCard label="Sucursales en alcance" icon={<Building2 size={17}/>} status="ready"
            value={String(visibleBranches.length)} hint="Según el alcance seleccionado" />
        </div>
        <div className="dashboard-grid"><section className="panel chart-panel"><div className="panel-head"><div><h3>Actividad comercial</h3><p>Ventas registradas por período</p></div></div><div className="empty-chart"><EmptyState icon={<FileChartColumn size={23}/>} title="Aún no hay actividad comercial" description="Importa tus datos de ventas para comenzar a visualizar su evolución." actionLabel={canImport ? "Importar datos" : undefined} onAction={canImport ? ()=>{setActive("Importaciones");setNotice("");} : undefined} /></div></section><section className="panel activity-panel"><div className="panel-head"><div><h3>Actividad reciente</h3><p>Eventos de tu espacio</p></div></div><div className="empty-activity"><EmptyState icon={<Activity size={21}/>} title="Aún no hay actividad registrada" description="Cuando se registren operaciones, aparecerán aquí." actionLabel={canImport ? "Importar datos" : undefined} onAction={canImport ? ()=>{setActive("Importaciones");setNotice("");} : undefined} /></div></section></div>
        <div className="footer-note"><LockKeyhole size={14}/> PRI protege los datos mediante autenticación y políticas de acceso de la base de datos.</div>
      </div>}
    </main>
    {organizationsForFloatingAssistant(profile) && <PriAIFloatingAssistant principal={profile}/>}
  </div>;
}

function organizationsForFloatingAssistant(profile: Profile): boolean {
  return profile.organizations.some(org => profile.enabled_modules_by_organization[String(org.id)]?.includes("pri_intelligence"));
}

export default App;
