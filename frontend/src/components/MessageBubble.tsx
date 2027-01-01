import type { ChatMessage, SourceSelection } from "../types";
import { SOURCE_LABELS } from "../utils/labels";
import {
  ChevronRightIcon,
  FileTextIcon,
  InfoIcon,
  MedicalCrossIcon,
} from "./Icons";
import { MarkdownText } from "./MarkdownText";
import { MessageActions } from "./MessageActions";

interface MessageBubbleProps {
  message: ChatMessage;
  isLatestAssistant?: boolean;
  onRetry?: () => void;
  onOpenSource?: (selection: SourceSelection) => void;
}

function formatTime(timestamp: string): string {
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  return date.toLocaleTimeString("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function MessageBubble({
  message,
  isLatestAssistant = false,
  onRetry,
  onOpenSource,
}: MessageBubbleProps) {
  if (message.kind === "notice") {
    return (
      <div className="chat-notice" role="status">
        <InfoIcon width={13} height={13} />
        <span>{message.text}</span>
      </div>
    );
  }

  if (message.role === "user") {
    return (
      <article className="message message--user" dir="auto">
        <div className="message__user-bubble">
          <p className="message__user-text">{message.text}</p>
        </div>
        <div className="message__meta message__meta--user">
          <MessageActions text={message.text} />
          <time className="message__time" dateTime={message.timestamp}>
            {formatTime(message.timestamp)}
          </time>
        </div>
      </article>
    );
  }

  const response = message.response;
  const sourceClass = response
    ? `message--${response.source_type.toLowerCase()}`
    : "";
  const flags: JSX.Element[] = [];

  if (response?.source_type === "RETRIEVED_REFERENCE") {
    flags.push(
      <span key="reference" className="flag flag--ok">
        {SOURCE_LABELS.RETRIEVED_REFERENCE}
      </span>,
    );
  }
  if (response?.source_type === "CLARIFICATION") {
    flags.push(
      <span key="clarification" className="flag flag--warning">
        {SOURCE_LABELS.CLARIFICATION}
      </span>,
    );
  }
  if (response?.source_type === "FALLBACK") {
    flags.push(
      <span key="fallback" className="flag flag--warning">
        {SOURCE_LABELS.FALLBACK}
      </span>,
    );
  }
  if (response?.uncertainty) {
    flags.push(
      <span key="uncertainty" className="flag flag--neutral">
        Incertain
      </span>,
    );
  }
  if (response?.prompt_injection_suspected) {
    flags.push(
      <span key="injection" className="flag flag--danger">
        Consigne hostile ignorée
      </span>,
    );
  }
  if (message.interrupted) {
    flags.push(
      <span key="interrupted" className="flag flag--neutral">
        Réponse interrompue
      </span>,
    );
  }

  const document = response?.document ?? null;
  const sourceSelection: SourceSelection | null = document
    ? { document, score: response?.retrieval_score ?? null }
    : null;
  const displayText = message.text;

  return (
    <article
      className={`message message--assistant ${sourceClass}`}
      aria-label="Réponse de l'assistant"
    >
      <div className="message__avatar" aria-hidden="true">
        <MedicalCrossIcon width={15} height={15} />
      </div>

      <div className="message__content">
        <div className="message__body">
          {flags.length > 0 && <div className="message__flags">{flags}</div>}

          {!displayText && message.interrupted ? (
            <p className="message__interrupted">
              La réponse a été interrompue avant son affichage.
            </p>
          ) : (
            <MarkdownText
              text={displayText}
              trailing={
                message.isStreaming ? (
                  <span className="stream-cursor" aria-hidden="true" />
                ) : undefined
              }
            />
          )}

          {response?.heuristic_hint && (
            <p className="message__hint">
              <strong>À noter :</strong> {response.heuristic_hint}
            </p>
          )}

          {document && (
            <div className="citations">
              <span className="citations__label">
                <FileTextIcon width={13} height={13} />
                Source
              </span>
              <button
                type="button"
                className="citation-chip"
                onClick={() => {
                  if (sourceSelection) {
                    onOpenSource?.(sourceSelection);
                  }
                }}
                aria-label={`Voir la source ${document.document_id}`}
                title="Ouvrir le document cité"
              >
                <span className="citation-chip__id">{document.document_id}</span>
                <span className="citation-chip__meta">
                  {document.status === "APPROVED_REFERENCE"
                    ? "Extrait de recommandations"
                    : "Document de démonstration"}
                </span>
                <ChevronRightIcon width={14} height={14} />
              </button>
            </div>
          )}
        </div>

        <div className="message__footer">
          {!message.isStreaming && (
            <MessageActions
              text={displayText || response?.assistant_message || ""}
              showRetry={Boolean(isLatestAssistant && onRetry)}
              onRetry={onRetry}
              showSources={Boolean(sourceSelection && onOpenSource)}
              onOpenSource={
                sourceSelection && onOpenSource
                  ? () => onOpenSource(sourceSelection)
                  : undefined
              }
            />
          )}
          <time className="message__time" dateTime={message.timestamp}>
            {formatTime(message.timestamp)}
          </time>
        </div>
      </div>
    </article>
  );
}
