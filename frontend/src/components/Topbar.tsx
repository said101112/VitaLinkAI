import type { HealthResponse } from "../types";
import { PanelLeftIcon } from "./Icons";
import { StatusIndicator } from "./StatusIndicator";

interface TopbarProps {
  title: string;
  sidebarOpen: boolean;
  onToggleSidebar: () => void;
  health: HealthResponse | null;
  error: string | null;
  isChecking: boolean;
  onOpenDiagnostics: () => void;
}

export function Topbar({
  title,
  sidebarOpen,
  onToggleSidebar,
  health,
  error,
  isChecking,
  onOpenDiagnostics,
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
