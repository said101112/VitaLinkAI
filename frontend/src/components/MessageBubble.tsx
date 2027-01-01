import type { ChatMessage, SourceSelection, MessageResponse } from "../types";
import { SOURCE_LABELS, CATEGORY_LABELS, LANGUAGE_LABELS, FALLBACK_REASON_LABELS, STATE_LABELS, confidenceLabel } from "../utils/labels";
import { SpeakButton } from "./SpeakButton";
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
  ttsAvailable?: boolean;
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

const CLASSIFICATION_SOURCE_LABELS: Record<string, string> = {
  LLM: "Modèle local (LLM)",
  HEURISTIC_FALLBACK: "Repli heuristique déterministe",
  CONTROL: "Commande de guidage",
  SECURITY_OVERRIDE: "Contrôle de sécurité",
};

function AssistantDetails({ response }: { response: MessageResponse }) {
  return (
    <details className="message__details">
      <summary>Détails d'analyse</summary>
      <dl>
        <div>
          <dt>Source de classification</dt>
          <dd>
            {CLASSIFICATION_SOURCE_LABELS[response.classification_source] ??
              response.classification_source}
          </dd>
        </div>
        <div>
          <dt>Confiance</dt>
          <dd>
            {confidenceLabel(
              response.classification_source,
              response.confidence,
            )}
          </dd>
        </div>
        <div>
          <dt>Langue détectée</dt>
          <dd>{LANGUAGE_LABELS[response.language]}</dd>
        </div>
        <div>
          <dt>Catégorie</dt>
          <dd>{CATEGORY_LABELS[response.classification.category]}</dd>
        </div>
        {response.fallback_reason && (
          <div>
            <dt>Motif de repli</dt>
            <dd>
              {FALLBACK_REASON_LABELS[response.fallback_reason] ??
                response.fallback_reason}
            </dd>
          </div>
        )}
        <div>
          <dt>Étapes du flux</dt>
          <dd className="message__states">
            {response.states_visited
              .map((state) => STATE_LABELS[state] ?? state)
              .join(" → ")}
          </dd>
        </div>
        <div>
          <dt>Observations</dt>
          <dd>
            {response.classification.observations.length === 0
              ? "Aucune observation factuelle extraite"
              : response.classification.observations
                  .map((observation) => `${observation.field} : ${observation.value}`)
                  .join(" · ")}
          </dd>
        </div>
      </dl>
      <p className="message__details-note">
        Le score de confiance décrit uniquement la clarté de la classification
        JSON. Ce n'est pas une probabilité médicale.
      </p>
    </details>
  );
}


export function MessageBubble({
  message,
  isLatestAssistant = false,
  ttsAvailable = false,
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

  if (response?.source_type === "RETRIEVED_DEMO") {
    flags.push(
      <span key="reference" className="flag flag--ok">
        {SOURCE_LABELS.RETRIEVED_DEMO}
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

          {response?.step_number && (
            <strong className="step-label">Démo · Étape {response.step_number} sur {response.step_count}</strong>
          )}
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

          {response && !message.isStreaming && (
            <>
              <div className="message__flags">
                <span className="flag flag--neutral">{CATEGORY_LABELS[response.classification.category]}</span>
                <span className="flag flag--neutral">{LANGUAGE_LABELS[response.language]}</span>
              </div>
              <AssistantDetails response={response} />
              <p className="message__disclaimer">{response.disclaimer}</p>
              {ttsAvailable && <SpeakButton text={response.assistant_message} language={response.language} />}
            </>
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
                  Document de démonstration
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
