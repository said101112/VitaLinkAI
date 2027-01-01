import { useEffect, useState } from "react";
import { ChatWindow } from "./components/ChatWindow";
import { DiagnosticsDrawer } from "./components/DiagnosticsDrawer";
import { EmergencyBanner } from "./components/EmergencyBanner";
import { HandoverDrawer } from "./components/HandoverDrawer";
import { VoiceInput } from "./components/VoiceInput";
import { useVoiceStatus } from "./hooks/useVoiceStatus";
import { InfoIcon } from "./components/Icons";
import { LimitsDialog } from "./components/LimitsDialog";
import { MessageInput } from "./components/MessageInput";
import { Sidebar } from "./components/Sidebar";
import { SourcePanel } from "./components/SourcePanel";
import { Topbar } from "./components/Topbar";
import { useChat } from "./hooks/useChat";
import { useHealth } from "./hooks/useHealth";
import type { SourceSelection } from "./types";

const SIDEBAR_STORAGE_KEY = "vitalink.sidebar.v1";
const MOBILE_BREAKPOINT = 900;

function getInitialSidebarOpen(): boolean {
  if (typeof window === "undefined") {
    return true;
  }
  try {
    const stored = window.localStorage.getItem(SIDEBAR_STORAGE_KEY);
    if (stored === "open") {
      return true;
    }
    if (stored === "closed") {
      return false;
    }
  } catch {
    // Storage can be unavailable; fall back to viewport size.
  }
  return window.innerWidth > MOBILE_BREAKPOINT;
}

function isMobileViewport(): boolean {
  return typeof window !== "undefined" && window.innerWidth <= MOBILE_BREAKPOINT;
}

export default function App() {
  const chat = useChat();
  const [location, setLocation] = useState("");
  const current = chat.messages[chat.messages.length - 1]?.response;
  const answers = current?.language === "AR" ? ["نعم", "لا", "لا أعرف"]
    : current?.language === "DARIJA" ? ["إيه", "لا", "ماعرفتش"]
    : current?.language === "EN" ? ["Yes", "No", "Unsure"] : ["Oui", "Non", "Je ne sais pas"];
  const commands = current?.requires_answer ? answers : current?.language === "AR" ? ["تم", "أعد", "لا أستطيع"]
    : current?.language === "DARIJA" ? ["درت", "عاود", "ماقدرتش"]
    : current?.language === "EN" ? ["Done", "Repeat", "Unable"] : ["Fait", "Répéter", "Impossible"];
  const healthState = useHealth();
  const voice = useVoiceStatus();

  const [sidebarOpen, setSidebarOpen] = useState<boolean>(getInitialSidebarOpen);
  const [diagnosticsOpen, setDiagnosticsOpen] = useState(false);
  const [limitsOpen, setLimitsOpen] = useState(false);
  const [handoverOpen, setHandoverOpen] = useState(false);
  const [sourceSelection, setSourceSelection] =
    useState<SourceSelection | null>(null);

  useEffect(() => {
    try {
      window.localStorage.setItem(
        SIDEBAR_STORAGE_KEY,
        sidebarOpen ? "open" : "closed",
      );
    } catch {
      // Sidebar state persistence is optional.
    }
  }, [sidebarOpen]);

  const busy = chat.isGenerating || chat.isInitializing;
  const activeRecord = chat.conversations.find(
    (conversation) => conversation.id === chat.activeConversationId,
  );
  const conversationTitle = activeRecord?.title ?? "Nouvelle conversation";
  const degraded = healthState.health?.status === "degraded";
  const messageCount = chat.messages.filter(
    (message) => message.kind !== "welcome",
  ).length;

  const closeSidebarOnMobile = () => {
    if (isMobileViewport()) {
      setSidebarOpen(false);
    }
  };

  const openDiagnostics = () => {
    setHandoverOpen(false);
    setSourceSelection(null);
    setLimitsOpen(false);
    setDiagnosticsOpen(true);
  };

  const openLimits = () => {
    setHandoverOpen(false);
    setSourceSelection(null);
    setDiagnosticsOpen(false);
    setLimitsOpen(true);
  };

  const openSource = (selection: SourceSelection) => {
    setHandoverOpen(false);
    setDiagnosticsOpen(false);
    setLimitsOpen(false);
    setSourceSelection(selection);
  };

  const openHandover = () => {
    setLimitsOpen(false);
    setDiagnosticsOpen(false);
    setSourceSelection(null);
    setHandoverOpen(true);
  };

  const handleNewConversation = async () => {
    if (busy) {
      return;
    }
    setSourceSelection(null);
    setHandoverOpen(false);
    await chat.clearConversation();
    closeSidebarOnMobile();
  };

  const handleSelectConversation = async (id: string) => {
    if (busy) {
      return;
    }
    setSourceSelection(null);
    setHandoverOpen(false);
    await chat.selectConversation(id);
    closeSidebarOnMobile();
  };

  return (
    <div
      className={`app-shell ${
        sidebarOpen ? "app-shell--sidebar-open" : "app-shell--sidebar-closed"
      }`}
    >
      <a className="skip-link" href="#conversation">
        Aller à la conversation
      </a>

      <Sidebar
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        onNewConversation={() => void handleNewConversation()}
        conversations={chat.conversations}
        activeConversationId={chat.activeConversationId}
        onSelectConversation={(id) => void handleSelectConversation(id)}
        onClearHistory={() => { setHandoverOpen(false); setSourceSelection(null); void chat.clearHistory(); }}
        preferredLanguage={chat.preferredLanguage}
        onLanguageChange={chat.setPreferredLanguage}
        busy={busy}
      />

      {sidebarOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="Fermer la navigation"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <div className="workspace">
        <Topbar
          title={conversationTitle}
          sidebarOpen={sidebarOpen}
          onToggleSidebar={() => setSidebarOpen((previous) => !previous)}
          health={healthState.health}
          error={healthState.error}
          isChecking={healthState.isChecking}
          onOpenDiagnostics={openDiagnostics}
          onOpenHandover={openHandover}
        />

        <div>
          <EmergencyBanner onOpenLimits={openLimits} language={current?.language ?? chat.preferredLanguage} />
          {!chat.readOnly && <button className="gps-line" onClick={openHandover}>
            {location ? "Position à dicter · " + location : "Position GPS ou repère · Ouvrir le bilan"}
          </button>}
        </div>

        <main className="chat-stage" id="conversation">
          <div className="chat-column">
            {degraded && (
              <div className="system-notice" role="status">
                <InfoIcon width={15} height={15} />
                <span>
                  Mode dégradé : certaines fonctions se replient de façon
                  sécurisée.
                </span>
                <button type="button" onClick={openDiagnostics}>
                  Détails
                </button>
              </div>
            )}

            {chat.readOnly && (
              <div className="system-notice" role="status">
                <InfoIcon width={15} height={15} />
                <span>Historique en lecture seule : la session n’est plus confirmée. Démarrez une nouvelle conversation.</span>
                <button type="button" disabled={busy} onClick={() => void handleNewConversation()}>Nouvelle session</button>
              </div>
            )}
            <ChatWindow
              messages={chat.messages}
              isLoading={chat.isLoading}
              isInitializing={chat.isInitializing}
              error={chat.error}
              canRetry={chat.canRetry}
              onDismissError={chat.dismissError}
              onRetry={() => void chat.retryLast()}
              onSendSuggestion={(text) => void chat.sendMessage(text)}
              language={chat.preferredLanguage}
              ttsAvailable={voice.ttsAvailable}
              readOnly={chat.readOnly}
              onOpenSource={openSource}
            />

            {current?.step_number && !chat.readOnly && !busy && (
              <div className="step-actions">
                {commands.map(text => <button type="button" className="button button--ghost"
                  key={text} onClick={() => void chat.sendMessage(text)}>{text}</button>)}
              </div>
            )}
            <MessageInput
              onSend={(text) => void chat.sendMessage(text)}
              key={chat.activeConversationId}
              onStop={chat.isStreaming ? chat.stopGeneration : undefined}
              disabled={chat.isInitializing || chat.readOnly}
              isSending={chat.isGenerating}
              voiceControl={
                <VoiceInput
                  key={chat.activeConversationId}
                  language={chat.preferredLanguage}
                  available={voice.sttAvailable}
                  disabled={busy || chat.readOnly}
                  maxSeconds={voice.status?.max_audio_seconds ?? 60}
                  onConfirm={(text) => void chat.sendMessage(text)}
                  onFallbackToText={() => document.getElementById("message-field")?.focus()}
                />
              }
            />
          </div>
        </main>
      </div>

      <HandoverDrawer
        onLocation={setLocation}
        key={chat.activeConversationId}
        open={handoverOpen}
        onClose={() => setHandoverOpen(false)}
        sessionId={chat.readOnly ? "" : (chat.session?.session_id ?? "")}
        busy={busy}
      />

      <SourcePanel
        selection={sourceSelection}
        onClose={() => setSourceSelection(null)}
      />

      <DiagnosticsDrawer
        open={diagnosticsOpen}
        onClose={() => setDiagnosticsOpen(false)}
        health={healthState.health}
        error={healthState.error}
        isChecking={healthState.isChecking}
        onRefresh={() => void healthState.refresh()}
        sessionId={chat.session?.session_id ?? null}
        messageCount={messageCount}
        lastLatencyMs={chat.lastLatencyMs}
        voiceStatus={voice.status}
      />

      <LimitsDialog open={limitsOpen} onClose={() => setLimitsOpen(false)} />
    </div>
  );
}
