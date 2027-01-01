import { useEscapeKey } from "../hooks/useEscapeKey";
import type { SourceSelection } from "../types";
import { CATEGORY_LABELS, LANGUAGE_LABELS } from "../utils/labels";
import { CloseIcon, FileTextIcon } from "./Icons";

interface SourcePanelProps {
  selection: SourceSelection | null;
  onClose: () => void;
}

export function SourcePanel({ selection, onClose }: SourcePanelProps) {
  useEscapeKey(Boolean(selection), onClose);

  if (!selection) {
    return null;
  }

  const { document, score } = selection;

  return (
    <div className="overlay drawer-layer">
      <button
        type="button"
        className="overlay__backdrop"
        onClick={onClose}
        aria-label="Fermer le panneau des sources"
      />
      <aside
        className="drawer source-panel"
        role="dialog"
        aria-modal="true"
        aria-label={`Source ${document.document_id}`}
      >
        <header className="drawer__header">
          <div>
            <p className="drawer__eyebrow">
              <FileTextIcon width={13} height={13} />
              Source citée
            </p>
            <h2 className="drawer__title">{document.document_id}</h2>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label="Fermer le panneau des sources"
            autoFocus
          >
            <CloseIcon width={18} height={18} />
          </button>
        </header>

        <div className="drawer__body">
          <div className="source-panel__summary">
            <span className="flag flag--ok">
              Document de démonstration approuvé
            </span>
            <p className="source-panel__lead">
              Fiche pédagogique sourcée, adaptée pour la démonstration.
            </p>
          </div>

          <dl className="source-meta">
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
            <div>
              <dt>Source</dt>
              <dd>{document.source.startsWith("https://www.redcross.org.uk/") ? <a href={document.source} target="_blank" rel="noopener noreferrer">British Red Cross — fiche d’origine</a> : document.source}</dd>
            </div>
          </dl>

          {score !== null && (
            <div className="source-score">
              <div className="source-score__row">
                <span className="source-score__label">
                  Pertinence de recherche
                </span>
                <span className="source-score__value">{score.toFixed(3)}</span>
              </div>
              <p>Indicateur de similarité, sans valeur médicale.</p>
            </div>
          )}

          <section aria-label="Extrait du document">
            <h3 className="drawer-section-title">Extrait du document</h3>
            <div className="source-excerpt" dir="auto">
              {document.content}
            </div>
          </section>

          <p className="drawer__note">
            Fiche pédagogique de démonstration, non validée médicalement. Consultez la source originale pour le contexte.
          </p>

          <details className="source-raw">
            <summary>Détails techniques</summary>
            <dl>
              <div>
                <dt>Identifiant</dt>
                <dd>{document.document_id}</dd>
              </div>
              <div>
                <dt>Statut</dt>
                <dd>{document.status}</dd>
              </div>
              <div>
                <dt>Scénario (code)</dt>
                <dd>{document.scenario}</dd>
              </div>
              <div>
                <dt>Langue (code)</dt>
                <dd>{document.language}</dd>
              </div>
              <div>
                <dt>Date d'approbation</dt>
                <dd>{document.approved_at ?? "Non renseignée"}</dd>
              </div>
              {score !== null && (
                <div>
                  <dt>Score de similarité</dt>
                  <dd>{score.toFixed(4)}</dd>
                </div>
              )}
            </dl>
          </details>
        </div>
      </aside>
    </div>
  );
}
