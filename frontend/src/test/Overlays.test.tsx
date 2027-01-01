import { fireEvent, render, screen } from "@testing-library/react";
import { DiagnosticsDrawer } from "../components/DiagnosticsDrawer";
import { LimitsDialog } from "../components/LimitsDialog";
import { SourcePanel } from "../components/SourcePanel";
import type { HealthResponse, SourceSelection } from "../types";

const selection: SourceSelection = {
  score: 0.87,
  document: {
    document_id: "DEMO-007",
    scenario: "EXTERNAL_BLEEDING",
    language: "FR",
    version: "1.0.0",
    status: "APPROVED_DEMO",
    source: "demo_corpus.jsonl",
    content: "Situation synthétique de saignement externe.",
    approved_at: "2026-01-01T00:00:00Z",
  },
};

const health: HealthResponse = {
  status: "healthy",
  version: "1.0.0",
  environment: "test",
  services: {
    api: "available",
    ollama: "available",
    qdrant: "available",
  },
  llm_provider: "groq",
  ollama_model: "openai/gpt-oss-120b",
  collection: "demo_docs",
  timestamp: "2026-01-01T10:00:00Z",
};

describe("SourcePanel", () => {
  it("affiche le document cité et se ferme avec Échap", () => {
    const onClose = vi.fn();
    render(<SourcePanel selection={selection} onClose={onClose} />);

    expect(
      screen.getByRole("dialog", { name: "Source DEMO-007" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Document de démonstration approuvé"),
    ).toBeInTheDocument();
    expect(screen.getByText("Saignement externe")).toBeInTheDocument();
    expect(
      screen.getByText("Situation synthétique de saignement externe."),
    ).toBeInTheDocument();
    expect(screen.getByText("0.870")).toBeInTheDocument();

    fireEvent.keyDown(window, { key: "Escape" });
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("présente un extrait de référence officielle sans le libellé démo", () => {
    render(
      <SourcePanel
        selection={{
          score: 0.91,
          document: {
            ...selection.document,
            document_id: "REF-001",
            status: "APPROVED_REFERENCE",
            source: "IFRC 2020 (FR) — Brûlures, p. 228",
            content: "Refroidir la brûlure à l'eau courante pendant 20 minutes.",
          },
        }}
        onClose={vi.fn()}
      />,
    );

    expect(
      screen.getByText("Recommandations officielles (extrait)"),
    ).toBeInTheDocument();
    expect(
      screen.queryByText("Document de démonstration approuvé"),
    ).not.toBeInTheDocument();
    expect(
      screen.getByText(/consultez le document original/i),
    ).toBeInTheDocument();
  });

  it("ne rend rien sans sélection", () => {
    const { container } = render(
      <SourcePanel selection={null} onClose={vi.fn()} />,
    );
    expect(container).toBeEmptyDOMElement();
  });
});

describe("DiagnosticsDrawer", () => {
  it("affiche l'état des services et le fournisseur configuré", () => {
    const onRefresh = vi.fn();
    render(
      <DiagnosticsDrawer
        open
        onClose={vi.fn()}
        health={health}
        error={null}
        isChecking={false}
        onRefresh={onRefresh}
        sessionId="session-1"
        messageCount={3}
        lastLatencyMs={420}
      />,
    );

    expect(
      screen.getByRole("dialog", { name: "Diagnostics et système" }),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Tous les services répondent normalement."),
    ).toBeInTheDocument();
    expect(screen.getByText("Groq")).toBeInTheDocument();
    expect(
      screen.getByText("Groq · openai/gpt-oss-120b"),
    ).toBeInTheDocument();
    expect(screen.getByText("420 ms")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /actualiser/i }));
    expect(onRefresh).toHaveBeenCalledTimes(1);
  });

  it("ne rend rien lorsque le tiroir est fermé", () => {
    const { container } = render(
      <DiagnosticsDrawer
        open={false}
        onClose={vi.fn()}
        health={null}
        error={null}
        isChecking={false}
        onRefresh={vi.fn()}
        sessionId={null}
        messageCount={0}
        lastLatencyMs={null}
      />,
    );
    expect(container).toBeEmptyDOMElement();
  });
});

describe("LimitsDialog", () => {
  it("affiche les limites du prototype et se ferme", () => {
    const onClose = vi.fn();
    render(<LimitsDialog open onClose={onClose} />);

    expect(screen.getByRole("dialog")).toHaveAccessibleName(
      "Mentions & limites",
    );
    expect(screen.getByText(/prototype académique/i)).toBeInTheDocument();
    expect(
      screen.getByText(/conservé localement dans ce navigateur/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Fermer" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});
