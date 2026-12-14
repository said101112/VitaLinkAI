import { useCallback, useEffect, useRef, useState } from "react";
import {
  createSession,
  friendlyErrorMessage,
  isSessionExpired,
  sendMessage as sendMessageRequest,
} from "../services/api";
import type {
  ChatMessage,
  LanguageCode,
  MessageResponse,
  SessionInfo,
} from "../types";

export const MAX_MESSAGE_LENGTH = 2000;

export const WELCOME_TEXT =
  "Bienvenue dans ce prototype académique d'assistance pré-hospitalière. " +
  "Décrivez uniquement les faits observés, en français, en arabe ou en darija. " +
  "L'assistant analyse la situation localement et ne peut afficher que des " +
  "documents de démonstration approuvés. Il ne pose aucun diagnostic, ne " +
  "prescrit aucun traitement, ne donne aucune instruction médicale et ne " +
  "contacte pas les secours.";

function makeId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function welcomeMessage(): ChatMessage {
  return {
    id: makeId(),
    role: "assistant",
    kind: "welcome",
    text: WELCOME_TEXT,
    timestamp: new Date().toISOString(),
  };
}

function noticeMessage(text: string): ChatMessage {
  return {
    id: makeId(),
    role: "system",
    kind: "notice",
    text,
    timestamp: new Date().toISOString(),
  };
}

function buildAssistantMessage(response: MessageResponse): ChatMessage {
  return {
    id: makeId(),
    role: "assistant",
    kind: "assistant",
    text: response.assistant_message,
    timestamp: response.timestamp || new Date().toISOString(),
    response,
  };
}

export interface UseChatResult {
  session: SessionInfo | null;
  messages: ChatMessage[];
  isLoading: boolean;
  isInitializing: boolean;
  error: string | null;
  preferredLanguage: LanguageCode;
  setPreferredLanguage: (language: LanguageCode) => void;
  sendMessage: (text: string) => Promise<void>;
  clearConversation: () => Promise<void>;
  dismissError: () => void;
}

export function useChat(): UseChatResult {
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>(() => [welcomeMessage()]);
  const [isLoading, setIsLoading] = useState(false);
  const [isInitializing, setIsInitializing] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [preferredLanguage, setPreferredLanguageState] =
    useState<LanguageCode>("FR");

  const sessionRef = useRef<SessionInfo | null>(null);
  const mountedRef = useRef(true);
  const inFlightRef = useRef(false);
  const initializedRef = useRef(false);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const openSession = useCallback(
    async (language: LanguageCode): Promise<SessionInfo> => {
      const created = await createSession(language);
      if (mountedRef.current) {
        sessionRef.current = created;
        setSession(created);
      }
      return created;
    },
    [],
  );

  useEffect(() => {
    if (initializedRef.current) {
      return;
    }
    initializedRef.current = true;
    let active = true;
    setIsInitializing(true);
    openSession(preferredLanguage)
      .catch((caught: unknown) => {
        if (active && mountedRef.current) {
          setError(friendlyErrorMessage(caught));
        }
      })
      .finally(() => {
        if (active && mountedRef.current) {
          setIsInitializing(false);
        }
      });
    return () => {
      active = false;
    };
    // Initialization is intentionally performed once with the initial language.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const setPreferredLanguage = useCallback((language: LanguageCode) => {
    setPreferredLanguageState(language);
  }, []);

  const dismissError = useCallback(() => setError(null), []);

  const sendMessage = useCallback(
    async (rawText: string): Promise<void> => {
      const text = rawText.trim();
      if (!text || inFlightRef.current) {
        return;
      }
      if (text.length > MAX_MESSAGE_LENGTH) {
        setError(
          `Votre message dépasse la limite de ${MAX_MESSAGE_LENGTH} caractères.`,
        );
        return;
      }

      inFlightRef.current = true;
      setIsLoading(true);
      setError(null);
      setMessages((previous) => [
        ...previous,
        {
          id: makeId(),
          role: "user",
          kind: "user",
          text,
          timestamp: new Date().toISOString(),
        },
      ]);

      try {
        let activeSession = sessionRef.current;
        if (!activeSession) {
          activeSession = await openSession(preferredLanguage);
        }

        let response: MessageResponse;
        try {
          response = await sendMessageRequest(
            activeSession.session_id,
            text,
            preferredLanguage,
          );
        } catch (caught) {
          if (!isSessionExpired(caught)) {
            throw caught;
          }
          const renewed = await openSession(preferredLanguage);
          if (mountedRef.current) {
            setMessages((previous) => [
              ...previous,
              noticeMessage(
                "La session précédente a expiré ou n'existe plus. Une nouvelle conversation a été ouverte automatiquement.",
              ),
            ]);
          }
          response = await sendMessageRequest(
            renewed.session_id,
            text,
            preferredLanguage,
          );
        }

        if (mountedRef.current) {
          setMessages((previous) => [
            ...previous,
            buildAssistantMessage(response),
          ]);
        }
      } catch (caught) {
        if (mountedRef.current) {
          setError(friendlyErrorMessage(caught));
        }
      } finally {
        inFlightRef.current = false;
        if (mountedRef.current) {
          setIsLoading(false);
        }
      }
    },
    [openSession, preferredLanguage],
  );

  const clearConversation = useCallback(async (): Promise<void> => {
    if (inFlightRef.current) {
      return;
    }
    setIsInitializing(true);
    setError(null);
    try {
      await openSession(preferredLanguage);
      if (mountedRef.current) {
        setMessages([welcomeMessage()]);
      }
    } catch (caught) {
      if (mountedRef.current) {
        setError(friendlyErrorMessage(caught));
      }
    } finally {
      if (mountedRef.current) {
        setIsInitializing(false);
      }
    }
  }, [openSession, preferredLanguage]);

  return {
    session,
    messages,
    isLoading,
    isInitializing,
    error,
    preferredLanguage,
    setPreferredLanguage,
    sendMessage,
    clearConversation,
    dismissError,
  };
}
