import axios from "axios";
import type {
  HealthResponse,
  LanguageCode,
  MessageResponse,
  SessionInfo,
  SessionSummary,
  SynthesisResult,
  TranscriptionResponse,
  VoiceStatus,
} from "../types";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "/api").replace(
  /\/$/,
  "",
);

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 150000,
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
    if (status === 401 && import.meta.env.VITE_SECURE_AUTH === "true") {
      window.location.replace("/login");
    }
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
    return "Impossible de joindre le serveur local. Vérifiez que la pile Docker est démarrée, puis réessayez. En cas d'urgence réelle, contactez directement les secours locaux.";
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
    return "Le service local est momentanément indisponible. Le bandeau d'urgence reste accessible. Réessayez dans un instant.";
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
    if (axios.isCancel(error)) throw error;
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

// ---------------------------------------------------------------- voice (S2-03)

export function friendlyVoiceErrorMessage(error: unknown): string {
  const normalized = normalizeError(error);
  if (normalized.status === undefined) {
    return "Le serveur local est injoignable : la voix est indisponible. Utilisez le champ texte.";
  }
  if (normalized.status === 413) {
    return "L'enregistrement est trop long. Limitez-vous à une description courte ou utilisez le champ texte.";
  }
  if (normalized.status === 422) {
    return "L'enregistrement n'a pas pu être lu. Réessayez ou utilisez le champ texte.";
  }
  if (normalized.status === 403) {
    return "Seules les réponses fixes de démonstration peuvent être lues à voix haute.";
  }
  if (normalized.status === 503) {
    return "Le moteur vocal local est indisponible. Le champ texte reste utilisable.";
  }
  return "Le traitement vocal a échoué. Le champ texte reste utilisable.";
}

export async function getVoiceStatus(): Promise<VoiceStatus> {
  try {
    const response = await apiClient.get<VoiceStatus>("/voice/status", {
      timeout: 6000,
    });
    return response.data;
  } catch (error) {
    throw normalizeError(error);
  }
}

export async function transcribeAudio(
  audio: Blob,
  language?: LanguageCode,
): Promise<TranscriptionResponse> {
  const form = new FormData();
  const extension = audio.type.includes("ogg")
    ? "ogg"
    : audio.type.includes("mp4")
      ? "m4a"
      : audio.type.includes("wav")
        ? "wav"
        : "webm";
  form.append("audio", audio, `recording.${extension}`);
  if (language && language !== "UNKNOWN") {
    form.append("language", language);
  }
  try {
    const response = await apiClient.post<TranscriptionResponse>(
      "/voice/transcribe",
      form,
      // First call may include the one-time Whisper model load.
      { headers: { "Content-Type": "multipart/form-data" }, timeout: 180000 },
    );
    return response.data;
  } catch (error) {
    throw normalizeError(error);
  }
}

export async function synthesizeSpeech(
  text: string,
  language?: LanguageCode,
): Promise<SynthesisResult> {
  const started = performance.now();
  try {
    const response = await apiClient.post<Blob>(
      "/voice/synthesize",
      language && language !== "UNKNOWN" ? { text, language } : { text },
      { responseType: "blob", headers: { Accept: "audio/wav" } },
    );
    const latencyHeader = response.headers["x-tts-latency-ms"];
    return {
      audio: response.data,
      latencyMs: latencyHeader ? Number(latencyHeader) : null,
      roundTripMs: Math.round(performance.now() - started),
      voice: (response.headers["x-tts-voice"] as string | undefined) ?? null,
    };
  } catch (error) {
    throw normalizeError(error);
  }
}
