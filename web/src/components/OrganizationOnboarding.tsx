import { useState, type FormEvent } from "react";
import { Building2, ChevronDown, ShieldCheck, Store } from "lucide-react";
import { supabase } from "../lib/supabase";

type Props = {
  fullName: string;
  email: string;
  onComplete: () => Promise<void>;
  onLogout: () => void;
};

const makeSlug = (value: string) =>
  value.trim().toLowerCase().normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");

export function OrganizationOnboarding({ fullName, email, onComplete, onLogout }: Props) {
  const [organizationName, setOrganizationName] = useState("");
  const [branchName, setBranchName] = useState("Sucursal principal");
  const [contactEmail, setContactEmail] = useState(email);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!supabase || busy) return;
    const name = organizationName.trim();
    const branch = branchName.trim();
    const slug = makeSlug(name);
    if (name.length < 2 || branch.length < 2 || !slug) {
      setError("Indica un nombre válido para la empresa y su primera sucursal.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const { error: createError } = await supabase.rpc("pri_create_first_organization", {
        p_name: name,
        p_slug: slug,
        p_contact_email: contactEmail.trim() || null,
        p_first_branch_name: branch,
      });
      if (createError) throw createError;
      await onComplete();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo crear la organización. Inténtalo nuevamente.");
    } finally {
      setBusy(false);
    }
  }

  return <main className="login-shell onboarding-shell">
    <section className="login-panel onboarding-panel">
      <div className="login-card">
        <div className="brand-mark">PRI<span>·</span></div>
        <div className="eyebrow">CONFIGURA TU ESPACIO DE TRABAJO</div>
        <h1>¡Bienvenido a PRI, {fullName.split(" ")[0] || "nuevo cliente"}!</h1>
        <p>Antes de entrar al panel, registra tu empresa y su primera sucursal. Tu cuenta será Owner de esta organización.</p>
        <form className="login-form" onSubmit={submit}>
          <label>Nombre de la empresa<input required minLength={2} maxLength={120} value={organizationName} onChange={e=>setOrganizationName(e.target.value)} placeholder="Ej. Supermercados Mi Empresa"/></label>
          <label>Primera sucursal<input required minLength={2} maxLength={120} value={branchName} onChange={e=>setBranchName(e.target.value)} placeholder="Ej. Sucursal principal"/></label>
          <label>Correo de contacto<input type="email" maxLength={254} value={contactEmail} onChange={e=>setContactEmail(e.target.value)} placeholder="contacto@empresa.com"/></label>
          {error && <div className="error-banner" role="alert">{error}</div>}
          <button className="primary-btn" disabled={busy}>{busy ? <><span className="button-spinner"/> Creando organización…</> : "Crear mi organización →"}</button>
        </form>

        <div className="onboarding-account-tools">
          <details className="onboarding-security-details">
            <summary>
              <span className="onboarding-security-summary-icon"><ShieldCheck size={18} aria-hidden="true"/></span>
              <span className="onboarding-security-summary-copy">
                <strong>Tu cuenta y tu organización están protegidas</strong>
                <small>Consulta la información de seguridad</small>
              </span>
              <ChevronDown className="onboarding-security-chevron" size={18} aria-hidden="true"/>
            </summary>
            <div className="onboarding-security-content">
              <div className="onboarding-security-item">
                <span className="onboarding-security-icon"><Building2 size={19}/></span>
                <p><strong>Creación coordinada.</strong> La organización y la primera sucursal se crean de forma atómica: ambas se registran juntas.</p>
              </div>
              <div className="onboarding-security-item">
                <span className="onboarding-security-icon"><Store size={19}/></span>
                <p><strong>Acceso limitado a tu empresa.</strong> Tu rol Owner administra esta organización; no concede acceso de plataforma ni a otras empresas.</p>
              </div>
              <div className="onboarding-security-item">
                <span className="onboarding-security-icon"><ShieldCheck size={19}/></span>
                <p><strong>Acceso seguro.</strong> Tu cuenta está protegida por la autenticación y los permisos de PRI.</p>
              </div>
            </div>
          </details>
          <div className="onboarding-logout-wrap">
            <span>¿No eres tú?</span>
            <button type="button" className="back-login-link onboarding-logout" onClick={onLogout}>Cerrar sesión</button>
          </div>
        </div>
      </div>
    </section>
  </main>;
}
