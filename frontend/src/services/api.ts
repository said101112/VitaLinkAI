import axios from "axios";
import type {
  HealthResponse,
  LanguageCode,
  MessageResponse,
  SessionInfo,
  SessionSummary,
} from "../types";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "/api").replace(
  /\/$/,
  "",
);

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 60000,
  headers: { "Content-Type": "application/json", Accept: "application/json" },
});

export class ApiError extends Error {
  readonly status?: number;
  readonly code?: string;

  constructor(message: string, status?: number, code?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

function normalizeError(error: unknown): ApiError {
  if (error instanceof ApiError) {
    return error;
  }
  if (axios.isAxiosError(error)) {
    const status = error.response?.status;
    const payload = error.response?.data as
      | { error?: { code?: string; message?: string } }
      | undefined;
    return new ApiError(
      payload?.error?.message || error.message || "http_error",
      status,
      payload?.error?.code,
    );
  }
  return new ApiError("unknown_error");
}

export function isSessionExpired(error: unknown): boolean {
  if (!(error instanceof ApiError)) {
    return false;
  }
  return (
    error.status === 404 ||
    error.status === 410 ||
    error.code === "SESSION_EXPIRED" ||
    error.code === "SESSION_NOT_FOUND"
  );
}

export function isBackendUnavailable(error: unknown): boolean {
  if (!(error instanceof ApiError)) {
    return true;
  }
  return (
    error.status === undefined ||
    error.status === 502 ||
    error.status === 503 ||
    error.status === 504
  );
}

export function friendlyErrorMessage(error: unknown): string {
  const normalized = normalizeError(error);
  if (normalized.status === undefined) {
    return "Impossible de joindre le service pour le moment. Vérifiez votre connexion puis réessayez. En cas d'urgence réelle, contactez directement les secours locaux.";
  }
  if (normalized.status === 404 || normalized.status === 410) {
    return "La session a expiré. Une nouvelle conversation va être ouverte automatiquement.";
  }
  if (normalized.status === 422) {
    return "Le message n'a pas pu être validé. Vérifiez sa longueur (max. 2000 caractères) et réessayez.";
  }
  if (normalized.status === 429) {
    return "La limite de messages de cette conversation est atteinte. Démarrez une nouvelle conversation.";
  }
  if ([502, 503, 504].includes(normalized.status)) {
    return "Le service est momentanément indisponible. Réessayez dans un instant. En cas d'urgence réelle, contactez les secours locaux.";
  }
  return "Une erreur interne est survenue. Aucune instruction médicale n'a été générée. Réessayez ou contactez directement les secours locaux si la situation est grave.";
}

export async function getHealth(): Promise<HealthResponse> {
  try {
    const response = await apiClient.get<HealthResponse>("/health", {
      timeout: 6000,
    });
    return response.data;
  } catch (error) {
    throw normalizeError(error);
  }
}

export async function createSession(
  preferredLanguage?: LanguageCode,
): Promise<SessionInfo> {
  try {
    const payload =
      preferredLanguage && preferredLanguage !== "UNKNOWN"
        ? { preferred_language: preferredLanguage }
        : {};
    const response = await apiClient.post<SessionInfo>("/sessions", payload);
    return response.data;
  } catch (error) {
    throw normalizeError(error);
  }
}

export async function sendMessage(
  sessionId: string,
  content: string,
  preferredLanguage?: LanguageCode,
  signal?: AbortSignal,
): Promise<MessageResponse> {
  try {
    const payload: { content: string; preferred_language?: LanguageCode } = {
      content,
    };
    if (preferredLanguage) {
      payload.preferred_language = preferredLanguage;
    }
    const response = await apiClient.post<MessageResponse>(
      `/sessions/${sessionId}/messages`,
      payload,
      { signal },
    );
    return response.data;
  } catch (error) {
    if (axios.isCancel(error)) {
      throw error;
    }
    throw normalizeError(error);
  }
}

export async function getSessionSummary(
  sessionId: string,
): Promise<SessionSummary> {
  try {
    const response = await apiClient.get<SessionSummary>(
      `/sessions/${sessionId}/summary`,
    );
    return response.data;
  } catch (error) {
    throw normalizeError(error);
  }
}
