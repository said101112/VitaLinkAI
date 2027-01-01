import { useCallback, useEffect, useRef, useState } from "react";
import { MAX_MESSAGE_LENGTH } from "../hooks/useChat";
import { useVoiceRecorder, type RecordedAudio } from "../hooks/useVoiceRecorder";
import { friendlyVoiceErrorMessage, transcribeAudio } from "../services/api";
import type { LanguageCode, TranscriptionResponse } from "../types";
import { MicrophoneIcon } from "./Icons";
import { LANGUAGE_LABELS } from "../utils/labels";

interface VoiceInputProps {
  language: LanguageCode;
  /** Engine reported available by GET /voice/status. */
  available: boolean;
  disabled: boolean;
  maxSeconds?: number;
  onConfirm: (text: string) => void;
  /** Move focus to the text field (text fallback). */
  onFallbackToText: () => void;
}

interface Proposal {
  original: string;
  edited: string;
  result: TranscriptionResponse;
  roundTripMs: number;
}

const RECORDER_MESSAGES: Record<string, string> = {
  denied:
    "Accès au microphone refusé. Vous pouvez continuer normalement en écrivant votre message ci-dessous. Pour réactiver la voix, autorisez le micro dans les réglages du navigateur.",
  "no-device":
    "Aucun microphone détecté. Utilisez le champ texte ci-dessous.",
  unsupported:
    "Ce navigateur ne permet pas l'enregistrement audio. Utilisez le champ texte ci-dessous.",
  error:
    "Le microphone n'a pas pu être démarré. Utilisez le champ texte ci-dessous.",
};

function formatSeconds(total: number): string {
  const minutes = Math.floor(total / 60);
  const seconds = total % 60;
  return `${minutes}:${seconds.toString().padStart(2, "0")}`;
}

/**
 * Voice channel: record → local transcription → **user confirmation or
 * correction** → the confirmed text enters the normal message flow.
 * Nothing is sent without an explicit click on "Envoyer".
 */
export function VoiceInput({
  language,
  available,
  disabled,
  maxSeconds = 60,
  onConfirm,
  onFallbackToText,
}: VoiceInputProps) {
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const editRef = useRef<HTMLTextAreaElement>(null);
  const languageRef = useRef(language);
  languageRef.current = language;

  const handleRecorded = useCallback(async ({ blob }: RecordedAudio) => {
    if (blob.size === 0) {
      setVoiceError("Aucun son n'a été capté. Réessayez ou utilisez le champ texte.");
      return;
    }
    setIsTranscribing(true);
    setVoiceError(null);
    const started = performance.now();
    try {
      const result = await transcribeAudio(blob, languageRef.current);
      setProposal({
        original: result.text,
        edited: result.text,
        result,
        roundTripMs: Math.round(performance.now() - started),
      });
    } catch (caught) {
      setVoiceError(friendlyVoiceErrorMessage(caught));
    } finally {
      setIsTranscribing(false);
    }
  }, []);

  const recorder = useVoiceRecorder({ maxSeconds, onRecorded: handleRecorded });

  useEffect(() => {
    if (proposal) {
      editRef.current?.focus();
    }
  }, [proposal]);

  const recorderMessage = RECORDER_MESSAGES[recorder.status];
  const isRecording = recorder.status === "recording";
  const micBlocked =
    recorder.status === "denied" ||
    recorder.status === "unsupported" ||
    recorder.status === "no-device";

  const confirm = () => {
    const text = proposal?.edited.trim() ?? "";
    if (!text || disabled) {
      return;
    }
    onConfirm(text);
    setProposal(null);
  };

  const discard = () => {
    setProposal(null);
    setVoiceError(null);
  };

  const restart = () => {
    setProposal(null);
    setVoiceError(null);
    void recorder.start();
  };

  const useTextInstead = () => {
    setVoiceError(null);
    onFallbackToText();
  };

  if (proposal) {
    const { result } = proposal;
    const corrected = proposal.edited.trim() !== proposal.original.trim();
    return (
      <section className="voice-confirm" aria-label="Vérification de la transcription">
        <div className="voice-confirm__header">
          <h3>Vérifiez la transcription avant l'envoi</h3>
          <span className="badge">
            {LANGUAGE_LABELS[result.suggested_language] ?? result.suggested_language}
          </span>
        </div>
        {(result.low_confidence || !result.text) && (
          <p className="voice-confirm__warning" role="alert">
            {result.text
              ? "La transcription automatique est incertaine. Relisez-la et corrigez-la si nécessaire."
              : "Aucune parole n'a été reconnue. Réenregistrez ou écrivez votre message."}
          </p>
        )}
        <label className="message-input__label" htmlFor="voice-transcript">
          Texte reconnu (modifiable)
        </label>
        <textarea
          id="voice-transcript"
          ref={editRef}
          className="message-input__field"
          dir="auto"
          rows={3}
          maxLength={MAX_MESSAGE_LENGTH}
          value={proposal.edited}
          onChange={(event) =>
            setProposal((current) =>
              current ? { ...current, edited: event.target.value } : current,
            )
          }
        />
        <p className="voice-confirm__metrics">
          Transcription locale ({result.model}) :{" "}
          {Math.round(result.transcription_ms)} ms pour{" "}
          {result.audio_duration_seconds.toFixed(1)} s d'audio
          {result.model_load_ms > 0 &&
            ` · chargement du modèle ${Math.round(result.model_load_ms)} ms`}
          {" · "}aller-retour {proposal.roundTripMs} ms
          {corrected && " · corrigé manuellement"}
        </p>
        <div className="voice-confirm__actions">
          <button
            type="button"
            className="button button--primary"
            onClick={confirm}
            disabled={disabled || !proposal.edited.trim()}
          >
            Confirmer et envoyer
          </button>
          <button type="button" className="button button--ghost" onClick={restart}>
            Réenregistrer
          </button>
          <button type="button" className="button button--ghost" onClick={discard}>
            Annuler
          </button>
        </div>
      </section>
    );
  }

  return (
    <div className="voice-input">
      <div className="voice-input__row">
        {isRecording ? (
          <>
            <button
              type="button"
              className="button button--primary voice-input__button voice-input__button--recording"
              onClick={recorder.stop}
            >
              <span className="voice-input__dot" aria-hidden="true" />
              Arrêter ({formatSeconds(recorder.elapsedSeconds)} /{" "}
              {formatSeconds(maxSeconds)})
            </button>
            <button type="button" className="button button--ghost" onClick={recorder.cancel}>
              Annuler
            </button>
          </>
        ) : (
          <button
            type="button"
            className="button button--ghost voice-input__button"
            onClick={() => {
              setVoiceError(null);
              void recorder.start();
            }}
            disabled={
              !available ||
              disabled ||
              isTranscribing ||
              recorder.status === "requesting" ||
              recorder.status === "unsupported"
            }
            title={
              available
                ? "Décrire la situation à voix haute (transcription locale)"
                : "Reconnaissance vocale locale indisponible"
            }
          >
            <MicrophoneIcon width={15} height={15} />
            {recorder.status === "requesting"
              ? "Autorisation du micro…"
              : isTranscribing
                ? "Transcription locale…"
                : micBlocked && recorder.status === "denied"
                  ? "Réessayer le micro"
                  : "Parler"}
          </button>
        )}
        <span className="voice-input__hint">
          {available
            ? "Le texte reconnu vous sera proposé pour vérification avant l'envoi."
            : "Voix indisponible : le champ texte reste utilisable."}
        </span>
      </div>
      {isRecording && (
        <p className="voice-input__status" role="status">
          Enregistrement en cours. Décrivez uniquement les faits observés.
        </p>
      )}
      {(recorderMessage || voiceError) && (
        <div className="voice-input__fallback" role="alert">
          <p>{voiceError ?? recorderMessage}</p>
          <button type="button" className="button button--ghost" onClick={useTextInstead}>
            Écrire mon message
          </button>
        </div>
      )}
    </div>
  );
}
