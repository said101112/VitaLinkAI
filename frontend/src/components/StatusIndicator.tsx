import type { HealthResponse } from "../types";
import { SERVICE_STATUS_LABELS } from "../utils/labels";

interface StatusIndicatorProps {
  health: HealthResponse | null;
  error: string | null;
  isChecking: boolean;
  onRefresh: () => void;
}

export function StatusIndicator({
  health,
  error,
  isChecking,
  onRefresh,
}: StatusIndicatorProps) {
  const state = health
    ? health.status === "healthy"
      ? "healthy"
      : "degraded"
    : error
      ? "offline"
      : "checking";

  const label =
    state === "healthy"
      ? "Services disponibles"
      : state === "degraded"
        ? "Mode dégradé"
        : state === "offline"
          ? "API indisponible"
          : "Vérification…";

  const detail = health
    ? `Ollama : ${SERVICE_STATUS_LABELS[health.services.ollama] ?? health.services.ollama} · Qdrant : ${
        SERVICE_STATUS_LABELS[health.services.qdrant] ?? health.services.qdrant
      }`
    : error
      ? "Le bandeau d'urgence reste accessible."
      : "Connexion au serveur local…";

  return (
    <div
      className={`status status--${state}`}
      role="status"
      aria-live="polite"
      title={health ? detail : error ?? detail}
    >
      <span className="status__dot" aria-hidden="true" />
      <span className="status__text">
        <span className="status__label">{label}</span>
        <span className="status__detail">{detail}</span>
      </span>
      <button
        type="button"
        className="status__refresh"
        onClick={onRefresh}
        disabled={isChecking}
        aria-label="Vérifier à nouveau les services"
      >
        {isChecking ? "…" : "↻"}
      </button>
    </div>
  );
}
