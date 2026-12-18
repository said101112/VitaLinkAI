import { useEffect, useRef } from "react";
import type { ChatMessage } from "../types";
import { MessageBubble } from "./MessageBubble";

interface ChatWindowProps {
  messages: ChatMessage[];
  isLoading: boolean;
  isInitializing: boolean;
  error: string | null;
  onDismissError: () => void;
  ttsAvailable?: boolean;
}

export function ChatWindow({
  messages,
  isLoading,
  isInitializing,
  error,
  onDismissError,
  ttsAvailable = false,
}: ChatWindowProps) {
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, isLoading, error]);

  return (
    <div
      className="chat-window"
      role="log"
      aria-live="polite"
      aria-relevant="additions text"
    >
      <div className="chat-window__messages">
        {messages.map((message) => (
          <MessageBubble
            key={message.id}
            message={message}
            ttsAvailable={ttsAvailable}
          />
        ))}

        {isLoading && (
          <div className="typing" aria-label="Analyse locale en cours">
            <div className="message__avatar" aria-hidden="true">
              AP
            </div>
            <div className="typing__content">
              <div className="typing__bubble">
                <span />
                <span />
                <span />
              </div>
              <span className="typing__label">Analyse locale en cours…</span>
            </div>
          </div>
        )}

        {isInitializing && !isLoading && (
          <p className="chat-window__status" role="status">
            Connexion au serveur local…
          </p>
        )}

        <div ref={endRef} />
      </div>

      {error && (
        <div className="chat-error" role="alert">
          <span className="chat-error__icon" aria-hidden="true">
            !
          </span>
          <span>{error}</span>
          <button
            type="button"
            className="chat-error__close"
            onClick={onDismissError}
            aria-label="Fermer l'alerte"
          >
            ×
          </button>
        </div>
      )}
    </div>
  );
}
