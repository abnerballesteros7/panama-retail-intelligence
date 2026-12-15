import type { ReactNode } from "react";
import { formatLongDate, getGreeting } from "../lib/format";

interface DashboardHeaderProps {
  firstName: string;
  scopeSelector?: ReactNode;
}

/** Encabezado compacto: saludo, alcance y fecha de Panamá. */
export function DashboardHeader({ firstName, scopeSelector }: DashboardHeaderProps) {
  const now = new Date();
  return (
    <header className="pri-pageheader">
      <div className="pri-pageheader__intro">
        <div className="eyebrow">PANEL DE CONTROL <span className="live-dot" /> SESIÓN ACTIVA</div>
        <h1 className="pri-pageheader__title">{getGreeting()}, <span>{firstName}</span>.</h1>
        <p className="pri-pageheader__sub">Este es el resumen de tu espacio de trabajo.</p>
      </div>
      <div className="pri-pageheader__side">
        {scopeSelector}
        <time className="pri-chip" dateTime={new Intl.DateTimeFormat("en-CA", {timeZone:"America/Panama", year:"numeric", month:"2-digit", day:"2-digit"}).format(now)}>
          {formatLongDate(now)}
        </time>
      </div>
    </header>
  );
}
