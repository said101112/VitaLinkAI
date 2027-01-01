import { DemoCases } from "./components/DemoCases";
import { Handover } from "./components/Handover";
import { ChatWindow } from "./components/ChatWindow";
import { EmergencyBanner } from "./components/EmergencyBanner";
import { LanguageSelector } from "./components/LanguageSelector";
import { MessageInput } from "./components/MessageInput";
import { StatusIndicator } from "./components/StatusIndicator";
import { useChat } from "./hooks/useChat";
import { useHealth } from "./hooks/useHealth";
import { useVoiceStatus } from "./hooks/useVoiceStatus";
import { VoiceInput } from "./components/VoiceInput";
import { SERVICE_STATUS_LABELS } from "./utils/labels";

const SERVICE_NAMES: Record<string, string> = {
  api: "API FastAPI",
  ollama: "Analyse locale (Ollama)",
  qdrant: "Corpus de démonstration (Qdrant)",
};

function formatSessionLabel(sessionId: string | undefined): string {
  if (!sessionId) {
    return "Session en cours d'initialisation";
  }
  return `Session ${sessionId.slice(0, 8)}`;
}

export default function App() {
  const chat = useChat();
  const healthState = useHealth();
  const voice = useVoiceStatus();
  const busy = chat.isLoading || chat.isInitializing;

  const services = healthState.health?.services ?? {
    api: "unknown",
    ollama: "unknown",
    qdrant: "unknown",
  };

  return (
    <div className="app-shell">
      <a className="skip-link" href="#conversation">
        Aller à la conversation
      </a>

      <header className="app-header">
        <div className="brand">
          <div className="brand__mark" aria-hidden="true">
            AP
          </div>
          <div className="brand__text">
            <p className="brand__eyebrow">Prototype académique · Démonstration finale</p>
            <h1>VitaLinkAI</h1>
            <p className="brand__subtitle">
              Chatbot agentique de premiers secours et d'assistance
              pré-hospitalière
            </p>
          </div>
        </div>

        <div className="app-header__controls">
          <StatusIndicator
            health={healthState.health}
            error={healthState.error}
            isChecking={healthState.isChecking}
            onRefresh={() => void healthState.refresh()}
          />
          <LanguageSelector
            value={chat.preferredLanguage}
            onChange={chat.setPreferredLanguage}
            disabled={chat.isLoading}
          />
          <button
            type="button"
            className="button button--ghost"
            onClick={() => void chat.clearConversation()}
            disabled={busy}
            title="Ouvre une nouvelle session et efface la conversation affichée"
          >
            Nouvelle conversation
          </button>
        </div>
      </header>

      <EmergencyBanner />

      <main className="app-main">
        <section
          className="chat-panel"
          id="conversation"
          aria-label="Conversation avec l'assistant"
        >
          <div className="chat-panel__heading">
            <div>
              <h2>Conversation</h2>
              <p>
                {formatSessionLabel(chat.session?.session_id)} · la langue du
                message est détectée automatiquement
              </p>
            </div>
            <span className="chat-panel__badge">Analyse locale</span>
          </div>

          <ChatWindow
            messages={chat.messages}
            isLoading={chat.isLoading}
            isInitializing={chat.isInitializing}
            error={chat.error}
            onDismissError={chat.dismissError}
            ttsAvailable={voice.ttsAvailable}
          />

          <VoiceInput
            language={chat.preferredLanguage}
            available={voice.sttAvailable}
            disabled={busy}
            maxSeconds={voice.status?.max_audio_seconds ?? 60}
            onConfirm={(text) => void chat.sendMessage(text)}
            onFallbackToText={() =>
              document.getElementById("message-field")?.focus()
            }
          />

          <MessageInput
            onSend={(text) => void chat.sendMessage(text)}
            disabled={busy}
            isSending={chat.isLoading}
          />
        </section>

        <aside className="info-panel" aria-label="Bilan et informations sur le prototype">
          <DemoCases language={chat.preferredLanguage} busy={busy} onSend={(text) => void chat.sendMessage(text)} />
          <Handover
            key={chat.session?.session_id}
            sessionId={chat.session?.session_id ?? ""}
            busy={busy}
          />
          <section className="info-card">
            <h2>Périmètre du prototype</h2>
            <ul>
              <li>
                Le modèle local <strong>interprète</strong> uniquement le
                message et renvoie un JSON strict.
              </li>
              <li>
                Les décisions et les filtres documentaires sont{" "}
                <strong>déterministes</strong>, jamais décidés par le modèle.
              </li>
              <li>
                Seules des fiches pédagogiques sourcées{" "}
                <strong>APPROVED_DEMO</strong> du même scénario et de la même
                langue peuvent être affichés.
              </li>
            </ul>
          </section>

          <section className="info-card">
            <h2>État des services</h2>
            <ul className="service-list">
              {Object.entries(services).map(([name, status]) => (
                <li key={name} className="service-row">
                  <span className="service-row__name">
                    {SERVICE_NAMES[name] ?? name}
                  </span>
                  <span
                    className={`service-row__value service-row__value--${status}`}
                  >
                    {SERVICE_STATUS_LABELS[status] ?? status}
                  </span>
                </li>
              ))}
            </ul>
            <p className="info-card__note">
              Si Ollama ou Qdrant sont indisponibles, l'API reste active et
              renvoie un repli sécurisé. Aucun contenu médical n'est inventé.
            </p>
          </section>

          <section className="info-card info-card--muted">
            <h2>Ce que l'assistant ne fait pas</h2>
            <ul>
              <li>Pas de diagnostic et pas de pronostic.</li>
              <li>Pas de prescription ni de posologie.</li>
              <li>Pas d'instructions de premiers secours inventées.</li>
              <li>Pas d'appel automatique aux services d'urgence.</li>
            </ul>
          </section>
        </aside>
      </main>

      <footer className="app-footer">
        <p>
          Prototype académique — non validé médicalement. Le contenu affiché
          provient de fiches pédagogiques sourcées, sans validation clinique.
        </p>
        <p>Version finale · FastAPI · React · Qdrant · Ollama</p>
      </footer>
    </div>
  );
}
