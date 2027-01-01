import { act, renderHook, waitFor } from "@testing-library/react";
import {
  createSession,
  friendlyErrorMessage,
  isSessionExpired,
  sendMessage as sendMessageRequest,
} from "../services/api";
import { useChat, WELCOME_TEXT } from "../hooks/useChat";
import type { MessageResponse, SessionInfo } from "../types";

vi.mock("../services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../services/api")>();
  return {
    ...actual,
    createSession: vi.fn(),
    sendMessage: vi.fn(),
    isSessionExpired: vi.fn(() => false),
    friendlyErrorMessage: vi.fn(() => "Erreur conviviale de test."),
  };
});

const mockedCreateSession = vi.mocked(createSession);
const mockedSendMessage = vi.mocked(sendMessageRequest);
const mockedIsSessionExpired = vi.mocked(isSessionExpired);
const mockedFriendlyError = vi.mocked(friendlyErrorMessage);

function session(id: string): SessionInfo {
  return {
    session_id: id,
    language: "FR",
    current_state: "S0_WELCOME",
    created_at: "2026-01-01T10:00:00Z",
    expires_at: "2026-01-01T11:00:00Z",
  };
}

function response(overrides?: Partial<MessageResponse>): MessageResponse {
  return {
    session_id: "session-1",
    state: "S4_RESPONSE",
    language: "FR",
    classification: {
      category: "BURN",
      language: "FR",
      confidence: 0.9,
      observations: [],
      uncertainty: false,
      clarification_required: false,
    },
    classification_source: "LLM",
    confidence: 0.9,
    uncertainty: false,
    clarification_required: false,
    source_type: "RETRIEVED_DEMO",
    assistant_message: "Réponse de démonstration.",
    document: null,
    retrieval_score: null,
    fallback_reason: null,
    heuristic_hint: null,
    prompt_injection_suspected: false,
    disclaimer: "Contenu synthétique.",
    states_visited: ["S0_WELCOME", "S5_END"],
    timestamp: "2026-01-01T10:01:00Z",
    session_expires_at: "2026-01-01T11:00:00Z",
    ...overrides,
  };
}

beforeEach(() => {
  mockedCreateSession.mockReset();
  mockedSendMessage.mockReset();
  mockedIsSessionExpired.mockReset();
  mockedIsSessionExpired.mockReturnValue(false);
  mockedFriendlyError.mockReset();
  mockedFriendlyError.mockReturnValue("Erreur conviviale de test.");
});

describe("useChat", () => {
  it("crée une session au montage et affiche le message d'accueil", async () => {
    mockedCreateSession.mockResolvedValue(session("session-1"));

    const { result } = renderHook(() => useChat());

    expect(result.current.messages).toHaveLength(1);
    expect(result.current.messages[0].text).toBe(WELCOME_TEXT);
    expect(result.current.isInitializing).toBe(true);

    await waitFor(() => {
      expect(result.current.isInitializing).toBe(false);
    });
    expect(result.current.session?.session_id).toBe("session-1");
    expect(mockedCreateSession).toHaveBeenCalledWith("FR");
  });

  it("envoie un message, ajoute la réponse et réinitialise le chargement", async () => {
    mockedCreateSession.mockResolvedValue(session("session-1"));
    mockedSendMessage.mockResolvedValue(response());

    const { result } = renderHook(() => useChat());
    await waitFor(() => {
      expect(result.current.session).not.toBeNull();
    });

    await act(async () => {
      await result.current.sendMessage("  Ma main est brûlée.  ");
    });

    expect(mockedSendMessage).toHaveBeenCalledWith(
      "session-1",
      "Ma main est brûlée.",
      "FR",
    );
    const messages = result.current.messages;
    expect(messages).toHaveLength(3);
    expect(messages[1]).toMatchObject({
      role: "user",
      text: "Ma main est brûlée.",
    });
    expect(messages[2].response?.assistant_message).toBe(
      "Réponse de démonstration.",
    );
    expect(result.current.isLoading).toBe(false);
  });

  it("refuse les messages vides sans appeler l'API", async () => {
    mockedCreateSession.mockResolvedValue(session("session-1"));

    const { result } = renderHook(() => useChat());
    await waitFor(() => {
      expect(result.current.session).not.toBeNull();
    });

    await act(async () => {
      await result.current.sendMessage("   ");
    });

    expect(mockedSendMessage).not.toHaveBeenCalled();
    expect(result.current.messages).toHaveLength(1);
  });

  it("renouvelle la session expirée et rejoue le message", async () => {
    mockedCreateSession
      .mockResolvedValueOnce(session("session-1"))
      .mockResolvedValueOnce(session("session-2"));
    const expired = new Error("expired");
    mockedSendMessage
      .mockRejectedValueOnce(expired)
      .mockResolvedValueOnce(response({ session_id: "session-2" }));
    mockedIsSessionExpired.mockImplementation((error) => error === expired);

    const { result } = renderHook(() => useChat());
    await waitFor(() => {
      expect(result.current.session?.session_id).toBe("session-1");
    });

    await act(async () => {
      await result.current.sendMessage("Situation à renvoyer.");
    });

    expect(mockedIsSessionExpired).toHaveBeenCalledWith(expired);
    expect(mockedCreateSession).toHaveBeenCalledTimes(2);
    expect(mockedSendMessage).toHaveBeenNthCalledWith(
      2,
      "session-2",
      "Situation à renvoyer.",
      "FR",
    );
    expect(result.current.session?.session_id).toBe("session-2");
    expect(
      result.current.messages.some((message) =>
        message.text.includes("session précédente a expiré"),
      ),
    ).toBe(true);
    expect(result.current.error).toBeNull();
  });

  it("affiche une erreur conviviale si l'envoi échoue", async () => {
    mockedCreateSession.mockResolvedValue(session("session-1"));
    mockedSendMessage.mockRejectedValue(new Error("boom"));

    const { result } = renderHook(() => useChat());
    await waitFor(() => {
      expect(result.current.session).not.toBeNull();
    });

    await act(async () => {
      await result.current.sendMessage("Message en échec.");
    });

    expect(mockedFriendlyError).toHaveBeenCalled();
    expect(result.current.error).toBe("Erreur conviviale de test.");
    expect(result.current.isLoading).toBe(false);
  });

  it("réinitialise la conversation avec une nouvelle session", async () => {
    mockedCreateSession
      .mockResolvedValueOnce(session("session-1"))
      .mockResolvedValueOnce(session("session-2"));

    const { result } = renderHook(() => useChat());
    await waitFor(() => {
      expect(result.current.session?.session_id).toBe("session-1");
    });

    await act(async () => {
      await result.current.clearConversation();
    });

    expect(result.current.session?.session_id).toBe("session-2");
    expect(result.current.messages).toHaveLength(1);
    expect(result.current.messages[0].text).toBe(WELCOME_TEXT);
  });
});
