import { fireEvent, render, screen } from "@testing-library/react";
import { MessageBubble } from "../components/MessageBubble";
import type { ChatMessage, MessageResponse } from "../types";

const response: MessageResponse = {
  session_id: "session-demo",
  state: "S4_RESPONSE",
  language: "FR",
  classification: {
    category: "EXTERNAL_BLEEDING",
    language: "FR",
    confidence: 0.92,
    observations: [
      { field: "symptom", value: "saignement abondant", status: "KNOWN" },
      { field: "location", value: "bras", status: "KNOWN" },
    ],
    uncertainty: false,
    clarification_required: false,
  },
  classification_source: "LLM",
  confidence: 0.92,
  uncertainty: false,
  clarification_required: false,
  source_type: "RETRIEVED_DEMO",
  assistant_message:
    "Un document de démonstration approuvé correspond à cette situation.",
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
  retrieval_score: 0.87,
  fallback_reason: null,
  heuristic_hint: null,
  prompt_injection_suspected: false,
  disclaimer:
    "Contenu de démonstration synthétique. Aucune instruction médicale réelle.",
  states_visited: [
    "S0_WELCOME",
    "S1_INTERPRETATION",
    "S2_VALIDATION",
    "S3_SELECTION",
    "S4_RESPONSE",
    "S5_END",
  ],
  timestamp: "2026-01-01T10:00:00Z",
  session_expires_at: "2026-01-01T11:00:00Z",
};

function assistantMessage(overrides?: Partial<MessageResponse>): ChatMessage {
  return {
    id: "assistant-1",
    role: "assistant",
    kind: "assistant",
    text: (overrides?.assistant_message ?? response.assistant_message) as string,
    timestamp: "2026-01-01T10:00:00Z",
    response: { ...response, ...overrides },
  };
}

describe("MessageBubble", () => {
  it("affiche un message utilisateur", () => {
    render(
      <MessageBubble
        message={{
          id: "user-1",
          role: "user",
          kind: "user",
          text: "Mon frère saigne du bras.",
          timestamp: "2026-01-01T09:59:00Z",
        }}
      />,
    );

    expect(screen.getByText("Mon frère saigne du bras.")).toBeInTheDocument();
  });

  it("affiche une citation compacte et ouvre la source au clic", () => {
    const onOpenSource = vi.fn();
    render(
      <MessageBubble
        message={assistantMessage()}
        onOpenSource={onOpenSource}
      />,
    );

    expect(
      screen.getByText(
        "Un document de démonstration approuvé correspond à cette situation.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("DEMO-007")).toBeInTheDocument();
    expect(screen.getByText("Document de démonstration")).toBeInTheDocument();

    expect(screen.queryByText("APPROVED_DEMO")).not.toBeInTheDocument();
    expect(screen.queryByText(/Similarité indicative/)).not.toBeInTheDocument();
    expect(
      screen.queryByText(/Aucune instruction médicale réelle/),
    ).not.toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Voir la source DEMO-007" }),
    );
    expect(onOpenSource).toHaveBeenCalledTimes(1);
    expect(onOpenSource).toHaveBeenCalledWith({
      document: response.document,
      score: 0.87,
    });
  });

  it("propose Copier et Réessayer sur la dernière réponse", () => {
    const onRetry = vi.fn();
    render(
      <MessageBubble
        message={assistantMessage()}
        isLatestAssistant
        onRetry={onRetry}
      />,
    );

    expect(screen.getByRole("button", { name: /copier/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /réessayer/i }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it("masque les actions pendant le streaming", () => {
    render(
      <MessageBubble
        message={{
          ...assistantMessage(),
          text: "Réponse en cours",
          isStreaming: true,
        }}
        isLatestAssistant
        onRetry={vi.fn()}
      />,
    );

    expect(screen.queryByRole("button", { name: /copier/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /réessayer/i })).toBeNull();
  });

  it("signale une consigne hostile ignorée sans exposer les détails techniques", () => {
    render(
      <MessageBubble
        message={assistantMessage({
          prompt_injection_suspected: true,
          source_type: "FALLBACK",
          document: null,
          fallback_reason: "PROMPT_INJECTION_SUSPECTED",
          assistant_message:
            "Je ne peux pas suivre cette demande. Décrivez uniquement les faits observés.",
        })}
      />,
    );

    expect(screen.getByText("Repli de sécurité")).toBeInTheDocument();
    expect(screen.getByText("Consigne hostile ignorée")).toBeInTheDocument();
    expect(screen.queryByText("Motif de repli")).not.toBeInTheDocument();
    expect(
      screen.queryByText("PROMPT_INJECTION_SUSPECTED"),
    ).not.toBeInTheDocument();
  });

  it("distingue un extrait de recommandations officielles", () => {
    render(
      <MessageBubble
        message={assistantMessage({
          source_type: "RETRIEVED_REFERENCE",
          assistant_message:
            "Extrait de recommandations officielles de premiers secours :",
          document: {
            ...response.document!,
            document_id: "REF-001",
            status: "APPROVED_REFERENCE",
            source: "IFRC 2020 (FR) — Brûlures, p. 228",
            content: "Refroidir la brûlure à l'eau courante.",
          },
        })}
      />,
    );

    expect(screen.getByText("Recommandations officielles")).toBeInTheDocument();
    expect(screen.getByText("REF-001")).toBeInTheDocument();
    expect(screen.getByText("Extrait de recommandations")).toBeInTheDocument();
    expect(
      screen.queryByText("Document de démonstration"),
    ).not.toBeInTheDocument();
  });

  it("affiche une notification système", () => {
    render(
      <MessageBubble
        message={{
          id: "notice-1",
          role: "system",
          kind: "notice",
          text: "La session a expiré.",
          timestamp: "2026-01-01T10:00:00Z",
        }}
      />,
    );

    expect(screen.getByRole("status")).toHaveTextContent(
      "La session a expiré.",
    );
  });
});
