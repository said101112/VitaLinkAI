import type { HealthResponse } from "../types";

interface StatusIndicatorProps {
  health: HealthResponse | null;
  error: string | null;
  isChecking: boolean;
  onOpen: () => void;
}

export function StatusIndicator({
  health,
  error,
  isChecking,
  onOpen,
}: StatusIndicatorProps) {
  const state = health
    ? health.status === "healthy"
      ? "healthy"
      : "degraded"
    : error
      ? "offline"
      : "checking";

  const stateLabel =
    state === "healthy"
      ? "Services disponibles"
      : state === "degraded"
        ? "Mode dégradé"
        : state === "offline"
          ? "Service indisponible"
          : "Vérification en cours";

  return (
    <button
      type="button"
      className={`system-pill system-pill--${state}`}
      onClick={onOpen}
      aria-label={`${stateLabel} — ouvrir Diagnostics et système`}
      title={`${stateLabel} — ouvrir Diagnostics et système`}
    >
      <span className="system-pill__dot" aria-hidden="true" />
      <span className="system-pill__label">Système</span>
      {isChecking && (
        <span className="system-pill__spinner" aria-hidden="true" />
      )}
    </button>
  );
}
