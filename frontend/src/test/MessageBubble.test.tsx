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

    expect(
      screen.getByText("Mon frère saigne du bras."),
    ).toBeInTheDocument();
  });

  it("affiche le document approuvé, les badges et le disclaimer", () => {
    const onOpenSource = vi.fn();
    render(<MessageBubble message={assistantMessage()} onOpenSource={onOpenSource} />);

    expect(
      screen.getByText("Document de démonstration approuvé"),
    ).toBeInTheDocument();
    expect(screen.getByText("DEMO-007")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Voir la source DEMO-007" }));
    expect(onOpenSource).toHaveBeenCalledWith(expect.objectContaining({score: 0.87, document: expect.objectContaining({status: "APPROVED_DEMO"})}));
    expect(
      screen.getAllByText("Saignement externe").length,
    ).toBeGreaterThanOrEqual(2);
    expect(
      screen.getByText(/Aucune instruction médicale réelle/),
    ).toBeInTheDocument();
    expect(screen.getByText("Détails d'analyse")).toBeInTheDocument();
  });

  it("signale une consigne hostile ignorée", () => {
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
    expect(screen.getByText("Motif de repli")).toBeInTheDocument();
    expect(
      screen.getAllByText(/Consigne hostile ignorée/).length,
    ).toBeGreaterThanOrEqual(2);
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
