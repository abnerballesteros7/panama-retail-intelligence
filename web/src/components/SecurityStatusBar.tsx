import { CheckCircle2, ShieldCheck } from "lucide-react";

interface SecurityStatusBarProps {
  role: string;
  sessionVerified: boolean;
  profileVerified: boolean;
}

/** Detalle de verificación de sesión reservado para Super Admin. */
export function SecurityStatusBar({ role, sessionVerified, profileVerified }: SecurityStatusBarProps) {
  if (role !== "super_admin") return null;
  return (
    <div className="pri-statusbar" role="status" aria-live="polite">
      <ShieldCheck size={16} aria-hidden="true" />
      <span>{sessionVerified ? "Sesión autenticada" : "Sesión no verificada"}</span>
      <span>{profileVerified ? "Perfil PRI verificado" : "Perfil pendiente de verificación"}</span>
      {sessionVerified && profileVerified
        ? <CheckCircle2 size={16} aria-label="Verificaciones correctas" className="pri-statusbar__ok" />
        : <span className="pri-statusbar__pending">Verificación pendiente</span>}
    </div>
  );
}
