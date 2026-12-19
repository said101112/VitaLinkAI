import { useEffect, useState } from "react";
import { getVoiceStatus } from "../services/api";
import type { VoiceStatus } from "../types";

export interface UseVoiceStatusResult {
  status: VoiceStatus | null;
  sttAvailable: boolean;
  ttsAvailable: boolean;
}

/** Fetches the voice engines' availability once. Failures mean text-only. */
export function useVoiceStatus(): UseVoiceStatusResult {
  const [status, setStatus] = useState<VoiceStatus | null>(null);

  useEffect(() => {
    let active = true;
    getVoiceStatus()
      .then((result) => {
        if (active) {
          setStatus(result);
        }
      })
      .catch(() => {
        if (active) {
          setStatus(null);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return {
    status,
    sttAvailable: !!status?.stt.available,
    ttsAvailable: !!status?.tts.available,
  };
}
