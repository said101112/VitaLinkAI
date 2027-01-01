import { useCallback, useEffect, useRef, useState } from "react";
import {
  createSession,
  friendlyErrorMessage,
  isSessionExpired,
  sendMessage as sendMessageRequest,
} from "../services/api";
import type {
  ChatMessage,
  ConversationRecord,
  LanguageCode,
  MessageResponse,
  SessionInfo,
} from "../types";

export const MAX_MESSAGE_LENGTH = 2000;

export const WELCOME_TEXT =
  "Décrivez la situation observée, en français, en arabe ou en darija. " +
  "Les réponses s'appuient uniquement sur des documents de démonstration " +
  "approuvés. En cas d'urgence vitale, contactez immédiatement les secours locaux.";

const CONVERSATIONS_STORAGE_KEY = "vitalink.conversations.v1";
const MAX_STORED_CONVERSATIONS = 30;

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

function hasUserMessage(messages: ChatMessage[]): boolean {
  return messages.some((message) => message.kind === "user");
}

function deriveConversationTitle(messages: ChatMessage[]): string {
  const firstUserMessage = messages.find((message) => message.kind === "user");
  if (!firstUserMessage) {
    return "Nouvelle conversation";
  }
  const normalized = firstUserMessage.text.replace(/\s+/g, " ").trim();
  if (normalized.length <= 48) {
    return normalized;
  }
  return `${normalized.slice(0, 48).trimEnd()}…`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function parseConversation(value: unknown): ConversationRecord | null {
  if (!isRecord(value)) {
    return null;
  }
  if (
    typeof value.id !== "string" ||
    typeof value.title !== "string" ||
    typeof value.createdAt !== "string" ||
    typeof value.updatedAt !== "string" ||
    !Array.isArray(value.messages)
  ) {
    return null;
  }
  const language =
    typeof value.language === "string"
      ? (value.language as LanguageCode)
      : "FR";
  const session =
    isRecord(value.session) && typeof value.session.session_id === "string"
      ? (value.session as unknown as SessionInfo)
      : null;
  return {
    id: value.id,
    title: value.title,
    createdAt: value.createdAt,
    updatedAt: value.updatedAt,
    messages: value.messages as ChatMessage[],
    language,
    session,
  };
}

function loadConversations(): ConversationRecord[] {
  if (typeof window === "undefined") {
    return [];
  }
  try {
    const raw = window.localStorage.getItem(CONVERSATIONS_STORAGE_KEY);
    if (!raw) {
      return [];
    }
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return parsed
      .map(parseConversation)
      .filter((item): item is ConversationRecord => item !== null)
      .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
      .slice(0, MAX_STORED_CONVERSATIONS);
  } catch {
    return [];
  }
}

function saveConversations(records: ConversationRecord[]): void {
  if (typeof window === "undefined") {
    return;
  }
  try {
    window.localStorage.setItem(
      CONVERSATIONS_STORAGE_KEY,
      JSON.stringify(records),
    );
  } catch {
    // Storage can be unavailable or full: chat keeps working in memory.
  }
}

export interface UseChatResult {
  session: SessionInfo | null;
  messages: ChatMessage[];
  isLoading: boolean;
  isStreaming: boolean;
  isGenerating: boolean;
  isInitializing: boolean;
  error: string | null;
  preferredLanguage: LanguageCode;
  conversations: ConversationRecord[];
  activeConversationId: string;
  lastLatencyMs: number | null;
  canRetry: boolean;
  setPreferredLanguage: (language: LanguageCode) => void;
  sendMessage: (text: string) => Promise<void>;
  retryLast: () => Promise<void>;
  stopGeneration: () => void;
  clearConversation: () => Promise<void>;
  selectConversation: (id: string) => Promise<void>;
  dismissError: () => void;
}

export function useChat(): UseChatResult {
  const [session, setSession] = useState<SessionInfo | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>(() => [
    welcomeMessage(),
  ]);
  const [isLoading, setIsLoading] = useState(false);
  const [isStreaming, setIsStreaming] = useState(false);
  const [isInitializing, setIsInitializing] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [preferredLanguage, setPreferredLanguageState] =
    useState<LanguageCode>("FR");
  const [conversations, setConversations] =
    useState<ConversationRecord[]>(loadConversations);
  const [lastLatencyMs, setLastLatencyMs] = useState<number | null>(null);

  const initialConversationIdRef = useRef<string>(makeId());
  const conversationIdRef = useRef<string>(initialConversationIdRef.current);
  const [activeConversationId, setActiveConversationId] = useState<string>(
    initialConversationIdRef.current,
  );

  const sessionRef = useRef<SessionInfo | null>(null);
  const messagesRef = useRef<ChatMessage[]>(messages);
  const mountedRef = useRef(true);
  const inFlightRef = useRef(false);
  const initializedRef = useRef(false);
  const abortControllerRef = useRef<AbortController | null>(null);
  const streamTimerRef = useRef<number | null>(null);
  const streamingMessageIdRef = useRef<string | null>(null);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      abortControllerRef.current?.abort();
      abortControllerRef.current = null;
      if (streamTimerRef.current !== null) {
        window.clearTimeout(streamTimerRef.current);
        streamTimerRef.current = null;
      }
      streamingMessageIdRef.current = null;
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
    setIsInitializing(true);
    openSession(preferredLanguage)
      .catch((caught: unknown) => {
        if (mountedRef.current) {
          setError(friendlyErrorMessage(caught));
        }
      })
      .finally(() => {
        if (mountedRef.current) {
          setIsInitializing(false);
        }
      });
    // Initialization is intentionally performed once with the initial language.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    messagesRef.current = messages;
    if (!hasUserMessage(messages) || messages.some((message) => message.isStreaming)) {
      return;
    }
    const id = conversationIdRef.current;
    const now = new Date().toISOString();
    const sessionSnapshot = session;
    setConversations((previous) => {
      const existing = previous.find((conversation) => conversation.id === id);
      const record: ConversationRecord = {
        id,
        session: sessionSnapshot ?? existing?.session ?? null,
        title: existing?.title ?? deriveConversationTitle(messages),
        messages,
        language: preferredLanguage,
        createdAt: existing?.createdAt ?? now,
        updatedAt: now,
      };
      const next = [record, ...previous.filter((conversation) => conversation.id !== id)]
        .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
        .slice(0, MAX_STORED_CONVERSATIONS);
      saveConversations(next);
      return next;
    });
  }, [messages, session, preferredLanguage]);

  const setPreferredLanguage = useCallback((language: LanguageCode) => {
    setPreferredLanguageState(language);
  }, []);

  const dismissError = useCallback(() => setError(null), []);

  const streamAssistantReply = useCallback(
    (messageId: string, fullText: string) => {
      if (streamTimerRef.current !== null) {
        window.clearTimeout(streamTimerRef.current);
        streamTimerRef.current = null;
      }
      streamingMessageIdRef.current = messageId;
      setIsStreaming(true);

      if (fullText.length === 0) {
        setMessages((previous) =>
          previous.map((message) =>
            message.id === messageId
              ? { ...message, text: fullText, isStreaming: false }
              : message,
          ),
        );
        streamingMessageIdRef.current = null;
        setIsStreaming(false);
        return;
      }

      const chunkSize = Math.max(2, Math.ceil(fullText.length / 70));
      let index = 0;

      const tick = () => {
        if (!mountedRef.current) {
          streamTimerRef.current = null;
          streamingMessageIdRef.current = null;
          return;
        }
        index = Math.min(fullText.length, index + chunkSize);
        const partial = fullText.slice(0, index);
        const done = index >= fullText.length;
        setMessages((previous) =>
          previous.map((message) =>
            message.id === messageId
              ? { ...message, text: partial, isStreaming: !done }
              : message,
          ),
        );
        if (done) {
          streamTimerRef.current = null;
          streamingMessageIdRef.current = null;
          setIsStreaming(false);
        } else {
          streamTimerRef.current = window.setTimeout(tick, 18);
        }
      };

      streamTimerRef.current = window.setTimeout(tick, 18);
    },
    [],
  );

  const stopGeneration = useCallback(() => {
    const hadRequest = abortControllerRef.current !== null;
    if (hadRequest) {
      abortControllerRef.current?.abort();
      abortControllerRef.current = null;
      inFlightRef.current = false;
      if (mountedRef.current) {
        setIsLoading(false);
      }
    }

    const streamingId = streamingMessageIdRef.current;
    if (streamTimerRef.current !== null) {
      window.clearTimeout(streamTimerRef.current);
      streamTimerRef.current = null;
    }
    if (streamingId) {
      streamingMessageIdRef.current = null;
      if (mountedRef.current) {
        setIsStreaming(false);
        setMessages((previous) =>
          previous.map((message) =>
            message.id === streamingId
              ? { ...message, isStreaming: false, interrupted: true }
              : message,
          ),
        );
      }
    }

    if (hadRequest && mountedRef.current) {
      setMessages((previous) => [
        ...previous,
        noticeMessage("Réponse interrompue."),
      ]);
    }
  }, []);

  const performSend = useCallback(
    async (text: string, appendUser: boolean): Promise<void> => {
      if (inFlightRef.current || streamingMessageIdRef.current !== null) {
        return;
      }
      if (text.length > MAX_MESSAGE_LENGTH) {
        setError(
          `Votre message dépasse la limite de ${MAX_MESSAGE_LENGTH} caractères.`,
        );
        return;
      }

      const controller = new AbortController();
      abortControllerRef.current = controller;
      inFlightRef.current = true;
      setIsLoading(true);
      setError(null);

      if (appendUser) {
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
      }

      const startedAt = performance.now();

      try {
        let activeSession = sessionRef.current;
        if (!activeSession) {
          activeSession = await openSession(preferredLanguage);
        }
        if (controller.signal.aborted) {
          return;
        }

        let response: MessageResponse;
        try {
          response = await sendMessageRequest(
            activeSession.session_id,
            text,
            preferredLanguage,
            controller.signal,
          );
        } catch (caught) {
          if (controller.signal.aborted) {
            return;
          }
          if (!isSessionExpired(caught)) {
            throw caught;
          }
          const renewed = await openSession(preferredLanguage);
          if (controller.signal.aborted) {
            return;
          }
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
            controller.signal,
          );
        }

        if (!mountedRef.current || controller.signal.aborted) {
          return;
        }

        setLastLatencyMs(Math.max(0, Math.round(performance.now() - startedAt)));
        const assistant = buildAssistantMessage(response);
        setMessages((previous) => [
          ...previous,
          { ...assistant, text: "", isStreaming: true },
        ]);
        streamAssistantReply(assistant.id, response.assistant_message);
      } catch (caught) {
        if (controller.signal.aborted) {
          return;
        }
        if (mountedRef.current) {
          setError(friendlyErrorMessage(caught));
        }
      } finally {
        if (abortControllerRef.current === controller) {
          abortControllerRef.current = null;
          inFlightRef.current = false;
          if (mountedRef.current) {
            setIsLoading(false);
          }
        }
      }
    },
    [openSession, preferredLanguage, streamAssistantReply],
  );

  const sendMessage = useCallback(
    async (rawText: string): Promise<void> => {
      const text = rawText.trim();
      if (!text) {
        return;
      }
      await performSend(text, true);
    },
    [performSend],
  );

  const retryLast = useCallback(async (): Promise<void> => {
    if (inFlightRef.current || streamingMessageIdRef.current !== null) {
      return;
    }
    const current = messagesRef.current;
    let lastUserIndex = -1;
    for (let index = current.length - 1; index >= 0; index -= 1) {
      if (current[index].kind === "user") {
        lastUserIndex = index;
        break;
      }
    }
    if (lastUserIndex < 0) {
      return;
    }
    const lastUserMessage = current[lastUserIndex];
    setError(null);
    setMessages(current.slice(0, lastUserIndex + 1));
    await performSend(lastUserMessage.text, false);
  }, [performSend]);

  const clearConversation = useCallback(async (): Promise<void> => {
    if (inFlightRef.current || streamingMessageIdRef.current !== null) {
      return;
    }
    const nextId = makeId();
    conversationIdRef.current = nextId;
    setActiveConversationId(nextId);
    sessionRef.current = null;
    setSession(null);
    setMessages([welcomeMessage()]);
    setLastLatencyMs(null);
    setError(null);
    setIsInitializing(true);
    try {
      await openSession(preferredLanguage);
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

  const selectConversation = useCallback(
    async (id: string): Promise<void> => {
      if (inFlightRef.current || streamingMessageIdRef.current !== null) {
        return;
      }
      const target = conversations.find((conversation) => conversation.id === id);
      if (!target) {
        return;
      }
      setError(null);
      setLastLatencyMs(null);
      conversationIdRef.current = target.id;
      setActiveConversationId(target.id);
      const restoredMessages =
        target.messages.length > 0 ? target.messages : [welcomeMessage()];
      messagesRef.current = restoredMessages;
      setMessages(restoredMessages);
      setPreferredLanguageState(target.language);

      if (target.session) {
        sessionRef.current = target.session;
        setSession(target.session);
        return;
      }

      sessionRef.current = null;
      setSession(null);
      setIsInitializing(true);
      try {
        await openSession(target.language);
      } catch (caught) {
        if (mountedRef.current) {
          setError(friendlyErrorMessage(caught));
        }
      } finally {
        if (mountedRef.current) {
          setIsInitializing(false);
        }
      }
    },
    [conversations, openSession],
  );

  const isGenerating = isLoading || isStreaming;

  return {
    session,
    messages,
    isLoading,
    isStreaming,
    isGenerating,
    isInitializing,
    error,
    preferredLanguage,
    conversations,
    activeConversationId,
    lastLatencyMs,
    canRetry:
      !isLoading &&
      !isStreaming &&
      !isInitializing &&
      messages.some((message) => message.kind === "user"),
    setPreferredLanguage,
    sendMessage,
    retryLast,
    stopGeneration,
    clearConversation,
    selectConversation,
    dismissError,
  };
}
