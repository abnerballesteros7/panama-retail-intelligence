import type { ReactNode } from "react";

export type KpiStatus = "loading" | "empty" | "ready";
interface KpiCardProps {
  label: string;
  icon: ReactNode;
  status: KpiStatus;
  value?: string;
  hint?: string;
  emptyHint?: string;
  tone?: "default" | "warning";
  live?: boolean;
  onEmptyAction?: () => void;
  emptyActionLabel?: string;
}

export function KpiCard({
  label, icon, status, value, hint, emptyHint, tone = "default",
  live = false, onEmptyAction, emptyActionLabel,
}: KpiCardProps) {
  return (
    <article className="pri-kpi" aria-busy={status === "loading"}>
      <header className="pri-kpi__head">
        <span className="pri-kpi__label">{label}</span>
        <span className={`pri-kpi__icon pri-kpi__icon--${tone}`} aria-hidden="true">{icon}</span>
      </header>
      {status === "loading" && (
        <div className="pri-kpi__body" aria-label="Cargando">
          <span className="pri-skeleton pri-skeleton--value" />
          <span className="pri-skeleton pri-skeleton--text" />
        </div>
      )}
      {status === "empty" && (
        <div className="pri-kpi__body">
          <span className="pri-kpi__value pri-kpi__value--empty">Sin datos</span>
          {emptyHint && <span className="pri-kpi__hint">{emptyHint}</span>}
          {onEmptyAction && emptyActionLabel && (
            <button type="button" className="pri-link" onClick={onEmptyAction}>{emptyActionLabel}</button>
          )}
        </div>
      )}
      {status === "ready" && (
        <div className="pri-kpi__body">
          <span className="pri-kpi__value">{value ?? "—"}</span>
          <span className="pri-kpi__hint">
            {hint}
            {live && <span className="pri-badge pri-badge--live">En vivo</span>}
          </span>
        </div>
      )}
    </article>
  );
}
