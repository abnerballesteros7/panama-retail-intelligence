import type { ReactNode } from "react";

interface EmptyStateProps {
  icon: ReactNode;
  title: string;
  description?: string;
  actionLabel?: string;
  onAction?: () => void;
  size?: "default" | "compact";
}

export function EmptyState({
  icon, title, description, actionLabel, onAction, size = "default",
}: EmptyStateProps) {
  return (
    <div className={`pri-empty pri-empty--${size}`} role="status" aria-live="polite">
      <div className="pri-empty__icon" aria-hidden="true">{icon}</div>
      <p className="pri-empty__title">{title}</p>
      {description && <p className="pri-empty__desc">{description}</p>}
      {actionLabel && onAction && (
        <button type="button" className="pri-btn pri-btn--primary" onClick={onAction}>{actionLabel}</button>
      )}
    </div>
  );
}
