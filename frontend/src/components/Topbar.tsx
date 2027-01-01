import type { HealthResponse } from "../types";
import { PanelLeftIcon, FileTextIcon } from "./Icons";
import { StatusIndicator } from "./StatusIndicator";

interface TopbarProps {
  title: string;
  sidebarOpen: boolean;
  onToggleSidebar: () => void;
  health: HealthResponse | null;
  error: string | null;
  isChecking: boolean;
  onOpenDiagnostics: () => void;
  onOpenHandover: () => void;
}

export function Topbar({
  title,
  sidebarOpen,
  onToggleSidebar,
  health,
  error,
  isChecking,
  onOpenDiagnostics,
  onOpenHandover,
}: TopbarProps) {
  return (
    <header className="topbar">
      <div className="topbar__left">
        <button
          type="button"
          className="icon-button"
          onClick={onToggleSidebar}
          aria-label={sidebarOpen ? "Masquer la navigation" : "Afficher la navigation"}
          aria-controls="app-sidebar"
          aria-expanded={sidebarOpen}
          title={sidebarOpen ? "Masquer la navigation" : "Afficher la navigation"}
        >
          <PanelLeftIcon width={19} height={19} />
        </button>
        <h1 className="topbar__title">{title}</h1>
      </div>

      <div className="topbar__right">
        <button type="button" className="button button--ghost topbar__handover" onClick={onOpenHandover} title="Bilan et localisation">
          <FileTextIcon width={16} height={16} /> <span>Bilan</span>
        </button>
        {import.meta.env.VITE_SECURE_AUTH === "true" && (
          <form action="/auth/logout" method="post">
            <button type="submit" className="button button--ghost" title="Se déconnecter">Déconnexion</button>
          </form>
        )}
        <StatusIndicator
          health={health}
          error={error}
          isChecking={isChecking}
          onOpen={onOpenDiagnostics}
        />
      </div>
    </header>
  );
}
