import { useEffect, useRef, useState } from "react";
import { friendlyVoiceErrorMessage, synthesizeSpeech } from "../services/api";
import { VolumeIcon, StopIcon } from "./Icons";
import type { LanguageCode } from "../types";

interface SpeakButtonProps {
  text: string;
  language: LanguageCode;
}

type SpeakState = "idle" | "loading" | "playing" | "error";

/**
 * Reads a fixed assistant answer aloud with the local TTS engine.
 * The server refuses any text that is not a fixed message or an approved
 * demonstration document, so this button cannot voice generated content.
 */
export function SpeakButton({ text, language }: SpeakButtonProps) {
  const [state, setState] = useState<SpeakState>("idle");
  const [info, setInfo] = useState<string | null>(null);
  const generationRef = useRef(0);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const urlRef = useRef<string | null>(null);

  const cleanup = () => {
    audioRef.current?.pause();
    audioRef.current = null;
    if (urlRef.current) {
      URL.revokeObjectURL(urlRef.current);
      urlRef.current = null;
    }
  };

  useEffect(() => () => { generationRef.current++; cleanup(); }, []);

  const play = async () => {
    if (state === "playing" || state === "loading") {
      generationRef.current++;
      cleanup();
      setState("idle");
      return;
    }
    const generation = ++generationRef.current;
    setState("loading");
    setInfo(null);
    try {
      const result = await synthesizeSpeech(text, language);
      if (generation !== generationRef.current) return;
      cleanup();
      const url = URL.createObjectURL(result.audio);
      urlRef.current = url;
      const audio = new Audio(url);
      audioRef.current = audio;
      audio.onended = () => {
        cleanup();
        setState("idle");
      };
      audio.onerror = () => {
        cleanup();
        setState("error");
        setInfo("Lecture audio impossible dans ce navigateur.");
      };
      setInfo(
        `Synthèse locale ${
          result.latencyMs !== null ? `${Math.round(result.latencyMs)} ms` : ""
        } · aller-retour ${result.roundTripMs} ms`,
      );
      setState("playing");
      await audio.play();
    } catch (caught) {
      if (generation !== generationRef.current) return;
      cleanup();
      setState("error");
      setInfo(friendlyVoiceErrorMessage(caught));
    }
  };

  const label =
    state === "loading"
      ? "Synthèse…"
      : state === "playing"
        ? "Arrêter la lecture"
        : "Écouter";

  return (
    <div className="speak">
      <button
        type="button"
        className="button button--ghost speak__button"
        onClick={() => void play()}
        aria-pressed={state === "playing"}
        title="Lire cette réponse fixe avec la synthèse vocale locale"
      >
        {state === "playing" ? <StopIcon width={14} height={14} /> : <VolumeIcon width={14} height={14} />}
        {label}
      </button>
      {info && (
        <span
          className={`speak__info ${state === "error" ? "speak__info--error" : ""}`}
          role={state === "error" ? "alert" : undefined}
        >
          {info}
        </span>
      )}
    </div>
  );
}
