export type LanguageCode = "FR" | "AR" | "DARIJA" | "EN" | "UNKNOWN";

export type EmergencyCategory =
  | "CARDIAC_ARREST"
  | "CHOKING"
  | "EXTERNAL_BLEEDING"
  | "BURN"
  | "UNCONSCIOUSNESS"
  | "STROKE"
  | "SEIZURE"
  | "FRACTURE"
  | "POISONING"
  | "CHEST_PAIN"
  | "UNKNOWN";

export type ObservationStatus = "KNOWN" | "UNKNOWN";

export type SessionState =
  | "S0_WELCOME"
  | "S1_INTERPRETATION"
  | "S2_VALIDATION"
  | "S3_SELECTION"
  | "S4_RESPONSE"
  | "S5_END";

export type ClassificationSource =
  | "CONTROL"
  | "LLM"
  | "HEURISTIC_FALLBACK"
  | "SECURITY_OVERRIDE";

export type ResponseSource = "RETRIEVED_DEMO" | "CLARIFICATION" | "FALLBACK";

export type FallbackReason =
  | "OLLAMA_UNAVAILABLE"
  | "MODEL_OUTPUT_INVALID"
  | "LOW_CONFIDENCE"
  | "AMBIGUOUS_INPUT"
  | "UNKNOWN_CATEGORY"
  | "UNSUPPORTED_LANGUAGE"
  | "NO_APPROVED_DOCUMENT"
  | "QDRANT_UNAVAILABLE"
  | "PROMPT_INJECTION_SUSPECTED"
  | "INTERNAL_ERROR";

export interface Observation {
  field: string;
  value: string;
  status: ObservationStatus;
}

export interface NLPClassification {
  category: EmergencyCategory;
  language: LanguageCode;
  confidence: number;
  observations: Observation[];
  uncertainty: boolean;
  clarification_required: boolean;
}

export interface SessionInfo {
  session_id: string;
  language: LanguageCode;
  current_state: SessionState;
  created_at: string;
  expires_at: string;
}

export interface SessionSummary extends SessionInfo {
  message_count: number;
  last_category: EmergencyCategory | null;
  last_language: LanguageCode | null;
  observations: Observation[];
}

export interface DemoDocument {
  document_id: string;
  scenario: EmergencyCategory;
  language: LanguageCode;
  version: string;
  status: "APPROVED_DEMO" | "DRAFT" | "REJECTED";
  source: string;
  content: string;
  approved_at: string | null;
}

export interface MessageResponse {
  requires_answer?: boolean;
  step_number?: number | null;
  step_count?: number | null;
  session_id: string;
  state: SessionState;
  language: LanguageCode;
  classification: NLPClassification;
  classification_source: ClassificationSource;
  confidence: number;
  uncertainty: boolean;
  clarification_required: boolean;
  source_type: ResponseSource;
  assistant_message: string;
  document: DemoDocument | null;
  retrieval_score: number | null;
  fallback_reason: FallbackReason | null;
  heuristic_hint: string | null;
  prompt_injection_suspected: boolean;
  disclaimer: string;
  states_visited: SessionState[];
  timestamp: string;
  session_expires_at: string;
}

export interface HealthResponse {
  status: "healthy" | "degraded";
  version: string;
  environment: string;
  services: Record<string, string>;
  ollama_model: string;
  collection: string;
  timestamp: string;
}

export type ChatRole = "user" | "assistant" | "system";

export interface ChatMessage {
  id: string;
  role: ChatRole;
  text: string;
  timestamp: string;
  kind: "welcome" | "user" | "assistant" | "notice";
  response?: MessageResponse;
  isStreaming?: boolean;
  interrupted?: boolean;
}

export interface TranscriptSegment {
  start: number;
  end: number;
  text: string;
  avg_logprob: number;
  no_speech_prob: number;
}

export interface TranscriptionResponse {
  text: string;
  detected_language: string | null;
  language_probability: number | null;
  suggested_language: LanguageCode;
  audio_duration_seconds: number;
  avg_logprob: number | null;
  low_confidence: boolean;
  requires_confirmation: boolean;
  model: string;
  model_load_ms: number;
  transcription_ms: number;
  real_time_factor: number | null;
  segments: TranscriptSegment[];
}

export interface VoiceEngineStatus {
  enabled: boolean;
  available: boolean;
  provider: string;
  model?: string | null;
  loaded?: boolean | null;
  languages: string[];
}

export interface VoiceStatus {
  stt: VoiceEngineStatus;
  tts: VoiceEngineStatus;
  max_audio_seconds: number;
  max_upload_bytes: number;
}

export interface SynthesisResult {
  audio: Blob;
  latencyMs: number | null;
  roundTripMs: number;
  voice: string | null;
}

/** Browser-only history; live clinical observations remain server-session scoped. */
export interface ConversationRecord {
  id: string;
  session: SessionInfo | null;
  title: string;
  messages: ChatMessage[];
  language: LanguageCode;
  createdAt: string;
  updatedAt: string;
}

export interface SourceSelection {
  document: DemoDocument;
  score: number | null;
}
