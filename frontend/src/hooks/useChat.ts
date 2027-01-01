import { useCallback, useEffect, useRef, useState } from "react";
import {
  createSession,
  friendlyErrorMessage,
  getSessionSummary,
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
  "Décrivez la situation observée, en français, en arabe, en darija ou en anglais. " +
  "Les réponses s'appuient uniquement sur des documents de démonstration " +
  "approuvés. En cas d'urgence vitale, contactez immédiatement les secours locaux.";

// New version avoids mixing older branch reference documents and our validated demo corpus.
const CONVERSATIONS_STORAGE_KEY = "vitalink.conversations.v2";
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
  const language = ["FR", "AR", "DARIJA", "EN", "UNKNOWN"].includes(String(value.language))
    ? (value.language as LanguageCode) : "FR";
  if (!value.messages.every(message => isRecord(message) && typeof message.id === "string" &&
    typeof message.text === "string" && typeof message.timestamp === "string" &&
    ["user", "assistant", "system"].includes(String(message.role)) &&
    ["user", "assistant", "notice", "welcome"].includes(String(message.kind)))) return null;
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
  if (import.meta.env.PROD || typeof window === "undefined") {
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
  if (import.meta.env.PROD || typeof window === "undefined") {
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
  readOnly: boolean;
  clearHistory: () => Promise<void>;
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
  const [readOnly, setReadOnly] = useState(false);
  const [retryText, setRetryText] = useState<string | null>(null);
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
  const sessionChangingRef = useRef(false);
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
    if (readOnly || isLoading || isInitializing || !hasUserMessage(messages) || messages.some((message) => message.isStreaming)) {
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
  }, [messages, session, preferredLanguage, readOnly, isLoading, isInitializing]);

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
    const streamingId = streamingMessageIdRef.current;
    if (!streamingId) return;
    if (streamTimerRef.current !== null) window.clearTimeout(streamTimerRef.current);
    streamTimerRef.current = null;
    streamingMessageIdRef.current = null;
    setIsStreaming(false);
    setMessages(previous => previous.map(message => message.id === streamingId
      ? { ...message, text: message.response?.assistant_message ?? message.text, isStreaming: false }
      : message));
  }, []);

  const performSend = useCallback(
    async (text: string, appendUser: boolean): Promise<void> => {
      if (readOnly || sessionChangingRef.current || inFlightRef.current || streamingMessageIdRef.current !== null) {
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
      setRetryText(null);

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
            const nextId = makeId();
            conversationIdRef.current = nextId;
            setActiveConversationId(nextId);
            setMessages([
              welcomeMessage(),
              noticeMessage("La session précédente a expiré. Une nouvelle conversation a été ouverte ; les anciennes observations ne sont pas reprises."),
              { id: makeId(), role: "user", kind: "user", text, timestamp: new Date().toISOString() },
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
        // Show conditions and safety qualifiers together, with no typing animation.
        if (response.step_number) {
          setMessages(previous => [...previous, assistant]);
          return;
        }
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
          setRetryText(text);
          // A failed HTTP response may have committed the turn server-side.
          // Prevent additional turns in that unknown state until a new session.
          setReadOnly(true);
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
    [openSession, preferredLanguage, streamAssistantReply, readOnly],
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

  const clearConversation = useCallback(async (): Promise<void> => {
    if (sessionChangingRef.current || inFlightRef.current || streamingMessageIdRef.current !== null) return;
    sessionChangingRef.current = true;
    setReadOnly(false);
    setRetryText(null);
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
      sessionChangingRef.current = false;
      if (mountedRef.current) setIsInitializing(false);
    }
  }, [openSession, preferredLanguage]);

  // Retry starts a separate session and never repeats a possibly committed turn.
  // Queue it until the new session is initialized and the read-only flag has reset.
  const pendingRetryRef = useRef<string | null>(null);
  const retryLast = useCallback(async () => {
    if (!retryText || sessionChangingRef.current || inFlightRef.current) return;
    pendingRetryRef.current = retryText;
    await clearConversation();
  }, [retryText, clearConversation]);

  useEffect(() => {
    if (!pendingRetryRef.current || isInitializing || readOnly) return;
    const text = pendingRetryRef.current;
    pendingRetryRef.current = null;
    if (!session) return;
    setMessages(previous => [...previous, noticeMessage("Nouvelle session pour la relance. Les observations précédentes ne sont pas reprises.")]);
    void performSend(text, true);
  }, [isInitializing, readOnly, session, performSend]);

  const clearHistory = useCallback(async () => {
    if (sessionChangingRef.current || inFlightRef.current || streamingMessageIdRef.current !== null) return;
    setConversations([]);
    try {
      window.localStorage.removeItem(CONVERSATIONS_STORAGE_KEY);
      window.localStorage.removeItem("vitalink.conversations.v1");
    } catch { /* optional browser storage */ }
    await clearConversation();
  }, [clearConversation]);

  const selectConversation = useCallback(async (id: string) => {
    if (id === conversationIdRef.current || sessionChangingRef.current || inFlightRef.current || streamingMessageIdRef.current !== null) return;
    const target = conversations.find(record => record.id === id);
    if (!target) return;
    sessionChangingRef.current = true;
    setError(null);
    setRetryText(null);
    setReadOnly(true);
    setIsInitializing(true);
    setLastLatencyMs(null);
    conversationIdRef.current = target.id;
    setActiveConversationId(target.id);
    const restored = target.messages.length > 0 ? target.messages : [welcomeMessage()];
    messagesRef.current = restored;
    setMessages(restored);
    setPreferredLanguageState(target.language);
    sessionRef.current = null;
    setSession(null);
    try {
      if (!target.session) return;
      const summary = await getSessionSummary(target.session.session_id);
      const expectedTurns = restored.filter(message => message.kind === "user").length;
      // Only resume when the stored conversation and the live backend agree.
      if (summary.session_id !== target.session.session_id || summary.message_count !== expectedTurns) return;
      if (mountedRef.current) {
        sessionRef.current = summary;
        setSession(summary);
        setReadOnly(false);
      }
    } catch {
      // An expired or unavailable archive remains visible as read-only.
    } finally {
      sessionChangingRef.current = false;
      if (mountedRef.current) setIsInitializing(false);
    }
  }, [conversations]);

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
    canRetry: Boolean(retryText && error && !isLoading && !isStreaming && !isInitializing),
    readOnly,
    clearHistory,
    setPreferredLanguage,
    sendMessage,
    retryLast,
    stopGeneration,
    clearConversation,
    selectConversation,
    dismissError,
  };
}
