import { useEscapeKey } from "../hooks/useEscapeKey";
import { CloseIcon } from "./Icons";

interface LimitsDialogProps {
  open: boolean;
  onClose: () => void;
}

export function LimitsDialog({ open, onClose }: LimitsDialogProps) {
  useEscapeKey(open, onClose);

  if (!open) {
    return null;
  }

  return (
    <div className="overlay modal-layer">
      <button
        type="button"
        className="overlay__backdrop"
        onClick={onClose}
        aria-label="Fermer les mentions et limites"
      />
      <section
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="limits-title"
      >
        <header className="modal__header">
          <div>
            <p className="drawer__eyebrow">À savoir</p>
            <h2 id="limits-title">Mentions &amp; limites</h2>
          </div>
          <button
            type="button"
            className="icon-button"
            onClick={onClose}
            aria-label="Fermer les mentions et limites"
            autoFocus
          >
            <CloseIcon width={18} height={18} />
          </button>
        </header>

        <ul className="modal__list">
          <li>
            Cet outil est un prototype académique de démonstration. Il n'est pas
            validé médicalement.
          </li>
          <li>
            Les réponses proviennent de fiches pédagogiques sourcées, adaptées pour la démonstration. Aucun protocole n'est validé cliniquement.
          </li>
          <li>
            L'assistant ne pose pas de diagnostic, ne prescrit pas de traitement,
            ne génère pas de protocole médical personnalisé et n'appelle pas les
            secours.
          </li>
          <li>
            Il ne contacte pas automatiquement les services d'urgence. En cas
            d'urgence vitale, contactez immédiatement les secours locaux.
          </li>
          <li>
            L'historique des conversations est conservé localement dans ce
            navigateur, uniquement pour retrouver vos échanges fictifs. N’inscrivez aucune donnée personnelle réelle. Vous pouvez effacer l’historique local depuis la barre latérale.
          </li>
        </ul>

        <div className="modal__footer">
          <button type="button" className="button button--dark" onClick={onClose}>
            Fermer
          </button>
        </div>
      </section>
    </div>
  );
}
