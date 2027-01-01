import type { ConversationRecord, LanguageCode } from "../types";
import { CloseIcon, InfoIcon, MedicalCrossIcon, PlusIcon } from "./Icons";
import { LanguageSelector } from "./LanguageSelector";

interface SidebarProps {
  open: boolean;
  onClose: () => void;
  onNewConversation: () => void;
  conversations: ConversationRecord[];
  activeConversationId: string;
  onSelectConversation: (id: string) => void;
  onClearHistory?: () => void;
  preferredLanguage: LanguageCode;
  onLanguageChange: (language: LanguageCode) => void;
  busy: boolean;
}

function formatHistoryTime(isoDate: string): string {
  const date = new Date(isoDate);
  if (Number.isNaN(date.getTime())) {
    return "";
  }
  const now = new Date();
  const time = date.toLocaleTimeString("fr-FR", {
    hour: "2-digit",
    minute: "2-digit",
  });
  if (date.toDateString() === now.toDateString()) {
    return `Aujourd'hui · ${time}`;
  }
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (date.toDateString() === yesterday.toDateString()) {
    return `Hier · ${time}`;
  }
  return date.toLocaleDateString("fr-FR", {
    day: "2-digit",
    month: "short",
  });
}

export function Sidebar({
  open,
  onClose,
  onNewConversation,
  conversations,
  activeConversationId,
  onSelectConversation,
  onClearHistory,
  preferredLanguage,
  onLanguageChange,
  busy,
}: SidebarProps) {
  return (
    <aside
      className="sidebar"
      id="app-sidebar"
      aria-label="Navigation et historique des conversations"
      aria-hidden={open ? undefined : true}
    >
      <div className="sidebar__header">
        <div className="brand">
          <span className="brand__mark" aria-hidden="true">
            <MedicalCrossIcon width={19} height={19} />
          </span>
          <span className="brand__text">
            <span className="brand__name">VitaLinkAI</span>
            <span className="brand__tag">Assistant pré-hospitalier</span>
          </span>
        </div>
        <button
          type="button"
          className="icon-button sidebar__close"
          onClick={onClose}
          aria-label="Fermer la navigation"
        >
          <CloseIcon width={18} height={18} />
        </button>
      </div>

      <button
        type="button"
        className="sidebar__new"
        onClick={onNewConversation}
        disabled={busy}
      >
        <PlusIcon width={17} height={17} />
        <span>Nouvelle conversation</span>
      </button>

      <section className="sidebar__section" aria-label="Historique des conversations">
        <div className="sidebar__section-title">
          <span>Historique</span>
          {conversations.length > 0 && (
            <span className="sidebar__count">{conversations.length}</span>
          )}
        </div>

        {conversations.length === 0 ? (
          <p className="history__empty">
            Vos conversations apparaîtront ici dès votre premier message.
          </p>
        ) : (
          <ul className="history">
            {conversations.map((conversation) => {
              const active = conversation.id === activeConversationId;
              return (
                <li key={conversation.id}>
                  <button
                    type="button"
                    className={`history__item ${
                      active ? "history__item--active" : ""
                    }`}
                    onClick={() => onSelectConversation(conversation.id)}
                    disabled={busy}
                    aria-current={active ? "true" : undefined}
                    title={conversation.title}
                  >
                    <span className="history__title">{conversation.title}</span>
                    <span className="history__meta">
                      {formatHistoryTime(conversation.updatedAt)}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <div className="sidebar__footer">
        <LanguageSelector
          value={preferredLanguage}
          onChange={onLanguageChange}
          disabled={busy}
        />
        {onClearHistory && conversations.length > 0 && (
          <button type="button" className="button button--ghost history-clear" disabled={busy}
            onClick={() => { if (window.confirm("Effacer toutes les conversations conservées dans ce navigateur ?")) onClearHistory(); }}>
            Effacer l’historique
          </button>
        )}
        <p className="sidebar__note">
          <InfoIcon width={14} height={14} />
          <span>Historique local · utilisez uniquement des situations fictives.</span>
        </p>
      </div>
    </aside>
  );
}
