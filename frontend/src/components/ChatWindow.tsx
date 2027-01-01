import { useEffect, useRef } from "react";
import type { ChatMessage, SourceSelection, LanguageCode } from "../types";
import { AlertIcon, CloseIcon, MedicalCrossIcon } from "./Icons";
import { MessageBubble } from "./MessageBubble";
import { WelcomeState } from "./WelcomeState";

interface ChatWindowProps {
  messages: ChatMessage[];
  isLoading: boolean;
  isInitializing: boolean;
  error: string | null;
  canRetry: boolean;
  ttsAvailable?: boolean;
  language?: LanguageCode;
  readOnly?: boolean;
  onDismissError: () => void;
  onRetry: () => void;
  onSendSuggestion: (text: string) => void;
  onOpenSource: (selection: SourceSelection) => void;
}

export function ChatWindow({
  messages,
  isLoading,
  isInitializing,
  error,
  canRetry,
  ttsAvailable = false,
  language = "FR",
  readOnly = false,
  onDismissError,
  onRetry,
  onSendSuggestion,
  onOpenSource,
}: ChatWindowProps) {
  const endRef = useRef<HTMLDivElement>(null);
  const visibleMessages = messages.filter((message) => message.kind !== "welcome");
  const isEmpty = visibleMessages.length === 0;

  const lastMessage = visibleMessages[visibleMessages.length - 1];
  const lastTextLength = lastMessage?.text.length ?? 0;
  const isLastStreaming = Boolean(lastMessage?.isStreaming);

  useEffect(() => {
    if (isEmpty) return;
    endRef.current?.scrollIntoView?.({
      behavior: isLastStreaming ? "auto" : "smooth",
      block: "end",
    });
  }, [visibleMessages.length, lastTextLength, isLastStreaming, isLoading, error, isEmpty]);

  return (
    <div className="chat-window">
      <div
        className={`chat-window__scroll ${
          isEmpty ? "chat-window__scroll--empty" : ""
        }`}
        role={isEmpty ? undefined : "log"}
        aria-live={isEmpty ? undefined : "polite"}
        aria-relevant={isEmpty ? undefined : "additions text"}
      >
        {isEmpty ? (
          <>
            <WelcomeState
              disabled={isLoading || isInitializing || readOnly}
              language={language}
              onSelect={onSendSuggestion}
            />
            {isInitializing && !isLoading && (
              <p className="chat-window__status" role="status">
                Préparation de la conversation…
              </p>
            )}
          </>
        ) : (
          <>
            {visibleMessages.map((message) => (
              <MessageBubble
                key={message.id}
                message={message}
                ttsAvailable={ttsAvailable}
                onOpenSource={onOpenSource}
              />
            ))}

            {isLoading && (
              <div className="typing" aria-label="Analyse en cours">
                <div className="message__avatar" aria-hidden="true">
                  <MedicalCrossIcon width={15} height={15} />
                </div>
                <div className="typing__content">
                  <div className="typing__bubble">
                    <span />
                    <span />
                    <span />
                  </div>
                  <span className="typing__label">Analyse de la situation…</span>
                </div>
              </div>
            )}
          </>
        )}

        <div ref={endRef} />
      </div>

      {error && (
        <div className="chat-toast" role="alert">
          <span className="chat-toast__icon" aria-hidden="true">
            <AlertIcon width={15} height={15} />
          </span>
          <span className="chat-toast__text">{error}</span>
          {canRetry && (
            <button
              type="button"
              className="chat-toast__retry"
              onClick={onRetry}
            >
              Réessayer
            </button>
          )}
          <button
            type="button"
            className="chat-toast__close"
            onClick={onDismissError}
            aria-label="Fermer l'alerte"
          >
            <CloseIcon width={15} height={15} />
          </button>
        </div>
      )}
    </div>
  );
}
