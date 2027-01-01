import type { ChatMessage, DemoDocument, MessageResponse } from "../types";
import {
  CATEGORY_LABELS,
  FALLBACK_REASON_LABELS,
  LANGUAGE_LABELS,
  SOURCE_LABELS,
  STATE_LABELS,
  confidenceLabel,
} from "../utils/labels";
import { SpeakButton } from "./SpeakButton";

interface MessageBubbleProps {
  message: ChatMessage;
  /** Local TTS engine available (GET /voice/status). */
  ttsAvailable?: boolean;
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
  SECURITY_OVERRIDE: "Contrôle de sécurité",
};

function DocumentCard({
  document,
  score,
}: {
  document: DemoDocument;
  score: number | null;
}) {
  return (
    <div className="document-card">
      <div className="document-card__header">
        <span className="document-card__id">{document.document_id}</span>
        <span className="badge badge--approved">APPROVED_DEMO</span>
      </div>
      <dl className="document-card__meta">
        <div>
          <dt>Scénario</dt>
          <dd>{CATEGORY_LABELS[document.scenario]}</dd>
        </div>
        <div>
          <dt>Langue</dt>
          <dd>{LANGUAGE_LABELS[document.language]}</dd>
        </div>
        <div>
          <dt>Version</dt>
          <dd>{document.version}</dd>
        </div>
      </dl>
      <p className="document-card__source">Source : {document.source.startsWith("https://www.redcross.org.uk/") ? (
        <a href={document.source} target="_blank" rel="noopener noreferrer">British Red Cross — fiche d'origine</a>
      ) : document.source}</p>
      {score !== null && (
        <p className="document-card__score">
          Similarité indicative : {score.toFixed(3)} — référence de recherche,
          sans valeur médicale.
        </p>
      )}
    </div>
  );
}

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

export function MessageBubble({ message, ttsAvailable = false }: MessageBubbleProps) {
  if (message.kind === "notice") {
    return (
      <div className="chat-notice" role="status">
        {message.text}
      </div>
    );
  }

  if (message.role === "user") {
    return (
      <article className="message message--user" dir="auto">
        <p className="message__text">{message.text}</p>
        <time className="message__time" dateTime={message.timestamp}>
          {formatTime(message.timestamp)}
        </time>
      </article>
    );
  }

  const response = message.response;

  return (
    <article
      className={`message message--assistant ${
        response ? `message--${response.source_type.toLowerCase()}` : ""
      }`}
      aria-label="Réponse de l'assistant"
    >
      <div className="message__avatar" aria-hidden="true">
        AP
      </div>
      <div className="message__body">
        {response ? (
          <>
            <div className="message__badges">
              <span
                className={`badge badge--source badge--${response.source_type.toLowerCase()}`}
              >
                {SOURCE_LABELS[response.source_type]}
              </span>
              <span className="badge">
                {CATEGORY_LABELS[response.classification.category]}
              </span>
              <span className="badge">{LANGUAGE_LABELS[response.language]}</span>
              {response.uncertainty && (
                <span className="badge badge--warning">Incertain</span>
              )}
              {response.prompt_injection_suspected && (
                <span className="badge badge--danger">
                  Consigne hostile ignorée
                </span>
              )}
            </div>
            <p className="message__text" dir="auto">
              {message.text}
            </p>
            {ttsAvailable && (
              <SpeakButton text={message.text} language={response.language} />
            )}
            {response.heuristic_hint && (
              <p className="message__hint">
                <strong>Note :</strong> {response.heuristic_hint}
              </p>
            )}
            {response.document && (
              <DocumentCard
                document={response.document}
                score={response.retrieval_score}
              />
            )}
            <AssistantDetails response={response} />
            <p className="message__disclaimer">{response.disclaimer}</p>
          </>
        ) : (
          <p className="message__text" dir="auto">
            {message.text}
          </p>
        )}
        <time className="message__time" dateTime={message.timestamp}>
          {formatTime(message.timestamp)}
        </time>
      </div>
    </article>
  );
}
