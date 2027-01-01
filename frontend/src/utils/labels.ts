import type {
  EmergencyCategory,
  FallbackReason,
  LanguageCode,
  ResponseSource,
  SessionState,
} from "../types";

export const LANGUAGE_LABELS: Record<LanguageCode, string> = {
  FR: "Français",
  AR: "العربية",
  DARIJA: "Darija",
  UNKNOWN: "Automatique",
};

export const CATEGORY_LABELS: Record<EmergencyCategory, string> = {
  CARDIAC_ARREST: "Arrêt cardiaque (catégorie)",
  CHOKING: "Étouffement",
  EXTERNAL_BLEEDING: "Saignement externe",
  BURN: "Brûlure",
  UNCONSCIOUSNESS: "Perte de conscience",
  STROKE: "AVC (catégorie)",
  UNKNOWN: "Situation indéterminée",
};

export const SOURCE_LABELS: Record<ResponseSource, string> = {
  RETRIEVED_DEMO: "Document de démonstration approuvé",
  RETRIEVED_REFERENCE: "Recommandations officielles",
  CLARIFICATION: "Clarification demandée",
  FALLBACK: "Repli de sécurité",
};

export const FALLBACK_REASON_LABELS: Record<FallbackReason, string> = {
  OLLAMA_UNAVAILABLE: "Analyse locale indisponible",
  MODEL_OUTPUT_INVALID: "Sortie du modèle invalide",
  LOW_CONFIDENCE: "Confiance insuffisante",
  AMBIGUOUS_INPUT: "Message ambigu",
  UNKNOWN_CATEGORY: "Catégorie indéterminée",
  UNSUPPORTED_LANGUAGE: "Langue non déterminée",
  NO_APPROVED_DOCUMENT: "Aucun document approuvé correspondant",
  QDRANT_UNAVAILABLE: "Corpus documentaire indisponible",
  PROMPT_INJECTION_SUSPECTED: "Consigne hostile ignorée",
  INTERNAL_ERROR: "Erreur interne",
};

export const STATE_LABELS: Record<SessionState, string> = {
  S0_WELCOME: "Accueil",
  S1_INTERPRETATION: "Interprétation",
  S2_VALIDATION: "Validation",
  S3_SELECTION: "Sélection documentaire",
  S4_RESPONSE: "Réponse",
  S5_END: "Fin du tour",
};

export const SERVICE_STATUS_LABELS: Record<string, string> = {
  available: "disponible",
  unavailable: "indisponible",
  model_missing: "modèle absent",
};

export function confidenceLabel(
  source: string,
  confidence: number,
): string {
  if (source !== "LLM") {
    return "Confiance non applicable (repli)";
  }
  return `Clarté de classification : ${Math.round(confidence * 100)} %`;
}
