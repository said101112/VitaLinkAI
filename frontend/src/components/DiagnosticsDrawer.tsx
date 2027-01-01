import { useEscapeKey } from "../hooks/useEscapeKey";
import type { HealthResponse, VoiceStatus } from "../types";
import { SERVICE_STATUS_LABELS } from "../utils/labels";
import { CloseIcon, RefreshIcon } from "./Icons";

interface DiagnosticsDrawerProps {
  open: boolean;
  onClose: () => void;
  health: HealthResponse | null;
  error: string | null;
  isChecking: boolean;
  onRefresh: () => void;
  sessionId: string | null;
  messageCount: number;
  lastLatencyMs: number | null;
  voiceStatus?: VoiceStatus | null;
}

function providerLabel(provider: string | undefined): string {
  if (!provider) {
    return "—";
  }
  switch (provider) {
    case "ollama":
      return "Ollama (local)";
    case "groq":
      return "Groq";
    case "opencode":
      return "OpenCode";
    case "openai_compatible":
      return "API compatible OpenAI";
    default:
      return provider;
  }
}

function serviceTone(status: string | undefined): "ok" | "warn" | "down" | "unknown" {
  if (status === "available") {
    return "ok";
  }
  if (status === "model_missing") {
    return "warn";
  }
  if (status === "unavailable") {
    return "down";
  }
  return "unknown";
}

function statusLabel(status: string | undefined): string {
  if (!status) {
    return "Inconnu";
  }
  const label = SERVICE_STATUS_LABELS[status] ?? status;
  return label.charAt(0).toUpperCase() + label.slice(1);
}

function formatTimestamp(timestamp: string | undefined): string {
  if (!timestamp) {
    return "—";
  }
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) {
    return "—";
  }
  return date.toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export function DiagnosticsDrawer({
  open,
  onClose,
  health,
  error,
  isChecking,
  onRefresh,
  sessionId,
  messageCount,
  lastLatencyMs,
  voiceStatus,
}: DiagnosticsDrawerProps) {
  useEscapeKey(open, onClose);

  if (!open) {
    return null;
  }

  const overall = health
    ? health.status === "healthy"
      ? "healthy"
      : "degraded"
    : error
      ? "offline"
      : "checking";

  const overallLabel =
    overall === "healthy"
      ? "Tous les services répondent normalement."
      : overall === "degraded"
        ? "Mode dégradé : certaines fonctions se replient de façon sécurisée."
        : overall === "offline"
          ? "Service momentanément injoignable."
          : "Vérification en cours…";

  const provider = providerLabel(health ? "ollama" : undefined);
  const services = health?.services;

  const rows: Array<{ name: string; tech: string; status: string | undefined }> = [
    {
      name: "API",
      tech: "FastAPI",
      status: services?.api,
    },
    {
      name: "Service d'analyse",
      tech: health?.ollama_model
        ? `${provider} · ${health.ollama_model}`
        : provider,
      status: services?.ollama,
    },
    {
      name: "Corpus documentaire",
      tech: health?.collection ? `Qdrant · ${health.collection}` : "Qdrant",
      status: services?.qdrant,
    },
    ...(voiceStatus ? [
      { name: "Reconnaissance vocale", tech: voiceStatus.stt.model ?? voiceStatus.stt.provider, status: voiceStatus.stt.available ? "available" : "unavailable" },
      { name: "Synthèse vocale", tech: voiceStatus.tts.model ?? voiceStatus.tts.provider, status: voiceStatus.tts.available ? "available" : "unavailable" },
    ] : []),
  ];

  return (
    <div className="overlay drawer-layer">
      <button
        type="button"
        className="overlay__backdrop"
        onClick={onClose}
        aria-label="Fermer les diagnostics"
      />
      <aside
        className="drawer diagnostics-drawer"
        role="dialog"
        aria-modal="true"
        aria-label="Diagnostics et système"
      >
        <header className="drawer__header">
          <div>
            <p className="drawer__eyebrow">Système</p>
            <h2 className="drawer__title">Diagnostics &amp; système</h2>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label="Fermer les diagnostics"
            autoFocus
          >
            <CloseIcon width={18} height={18} />
          </button>
        </header>

        <div className="drawer__body">
          <div className={`diag-summary diag-summary--${overall}`}>
            <span className="diag-dot" aria-hidden="true" />
            <div>
              <strong className="diag-summary__title">
                {overall === "healthy"
                  ? "Système opérationnel"
                  : overall === "degraded"
                    ? "Mode dégradé"
                    : overall === "offline"
                      ? "Hors ligne"
                      : "Vérification"}
              </strong>
              <p className="diag-summary__text">{overallLabel}</p>
            </div>
          </div>

          {error && (
            <p className="diag-error" role="alert">
              {error}
            </p>
          )}

          <section>
            <h3 className="drawer-section-title">État des services</h3>
            <div className="diag-list">
              {rows.map((row) => {
                const tone = serviceTone(row.status);
                return (
                  <div className="diag-row" key={row.name}>
                    <div className="diag-row__info">
                      <span className="diag-row__name">{row.name}</span>
                      <span className="diag-row__tech">{row.tech}</span>
                    </div>
                    <span className={`diag-status diag-status--${tone}`}>
                      <span className="diag-dot" aria-hidden="true" />
                      {statusLabel(row.status)}
                    </span>
                  </div>
                );
              })}
            </div>
          </section>

          <section>
            <h3 className="drawer-section-title">Métriques de session</h3>
            <div className="diag-metrics">
              <div className="metric">
                <span className="metric__label">Fournisseur LLM</span>
                <span className="metric__value">{provider}</span>
              </div>
              <div className="metric">
                <span className="metric__label">Modèle actif</span>
                <span className="metric__value metric__value--mono">
                  {health?.ollama_model ?? "—"}
                </span>
              </div>
              <div className="metric">
                <span className="metric__label">Version</span>
                <span className="metric__value">
                  {health?.version ? `v${health.version}` : "—"}
                </span>
              </div>
              <div className="metric">
                <span className="metric__label">Environnement</span>
                <span className="metric__value">
                  {health?.environment ?? "—"}
                </span>
              </div>
              <div className="metric">
                <span className="metric__label">Dernière réponse</span>
                <span className="metric__value">
                  {lastLatencyMs !== null ? `${lastLatencyMs} ms` : "—"}
                </span>
              </div>
              <div className="metric">
                <span className="metric__label">Messages</span>
                <span className="metric__value">{messageCount}</span>
              </div>
              <div className="metric metric--wide">
                <span className="metric__label">Session en cours</span>
                <span className="metric__value metric__value--mono" title={sessionId ?? undefined}>
                  {sessionId ?? "—"}
                </span>
              </div>
              <div className="metric metric--wide">
                <span className="metric__label">Dernière vérification</span>
                <span className="metric__value">
                  {formatTimestamp(health?.timestamp)}
                </span>
              </div>
            </div>
          </section>

          <div className="diag-actions">
            <button
              type="button"
              className="button button--ghost"
              onClick={onRefresh}
              disabled={isChecking}
            >
              <RefreshIcon
                width={15}
                height={15}
                className={isChecking ? "spin" : undefined}
              />
              {isChecking ? "Vérification…" : "Actualiser"}
            </button>
          </div>

          <p className="drawer__note">
            Le fournisseur d'analyse est configuré côté serveur. En cas
            d'indisponibilité, l'API renvoie une réponse de repli sécurisée :
            aucun contenu médical n'est inventé.
          </p>
        </div>
      </aside>
    </div>
  );
}
