import { useCallback, useEffect, useRef, useState } from "react";

export type RecorderStatus =
  | "idle"
  | "requesting"
  | "recording"
  | "unsupported"
  | "denied"
  | "no-device"
  | "error";

export interface RecordedAudio {
  blob: Blob;
  durationMs: number;
}

export interface UseVoiceRecorderOptions {
  maxSeconds?: number;
  onRecorded: (audio: RecordedAudio) => void;
}

export interface UseVoiceRecorderResult {
  status: RecorderStatus;
  elapsedSeconds: number;
  start: () => Promise<void>;
  stop: () => void;
  cancel: () => void;
  reset: () => void;
}

const PREFERRED_MIME_TYPES = [
  "audio/webm;codecs=opus",
  "audio/ogg;codecs=opus",
  "audio/webm",
  "audio/mp4",
];

export function isRecordingSupported(): boolean {
  return (
    typeof navigator !== "undefined" &&
    !!navigator.mediaDevices?.getUserMedia &&
    typeof MediaRecorder !== "undefined"
  );
}

function pickMimeType(): string | undefined {
  if (typeof MediaRecorder === "undefined" || !MediaRecorder.isTypeSupported) {
    return undefined;
  }
  return PREFERRED_MIME_TYPES.find((type) => MediaRecorder.isTypeSupported(type));
}

function classifyError(error: unknown): RecorderStatus {
  const name = (error as { name?: string } | null)?.name;
  if (name === "NotAllowedError" || name === "SecurityError" || name === "PermissionDeniedError") {
    return "denied";
  }
  if (name === "NotFoundError" || name === "DevicesNotFoundError" || name === "OverconstrainedError") {
    return "no-device";
  }
  return "error";
}

/**
 * Records a short audio clip with MediaRecorder.
 *
 * Audio stays in memory: the blob is handed to `onRecorded` and never stored.
 * The microphone track is released as soon as recording stops.
 */
export function useVoiceRecorder({
  maxSeconds = 60,
  onRecorded,
}: UseVoiceRecorderOptions): UseVoiceRecorderResult {
  const [status, setStatus] = useState<RecorderStatus>(() =>
    isRecordingSupported() ? "idle" : "unsupported",
  );
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const startedAtRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const discardRef = useRef(false);
  const onRecordedRef = useRef(onRecorded);
  onRecordedRef.current = onRecorded;

  const releaseStream = useCallback(() => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  // Reflect a permission already denied in the browser settings, when the
  // Permissions API exposes it (not available everywhere).
  useEffect(() => {
    let active = true;
    const permissions = (navigator as Navigator & {
      permissions?: Permissions;
    }).permissions;
    if (!isRecordingSupported() || !permissions?.query) {
      return;
    }
    permissions
      .query({ name: "microphone" as PermissionName })
      .then((result) => {
        if (active && result.state === "denied") {
          setStatus("denied");
        }
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  useEffect(
    () => () => {
      discardRef.current = true;
      if (recorderRef.current && recorderRef.current.state !== "inactive") {
        recorderRef.current.stop();
      }
      releaseStream();
    },
    [releaseStream],
  );

  const stop = useCallback(() => {
    const recorder = recorderRef.current;
    if (recorder && recorder.state !== "inactive") {
      recorder.stop();
    }
  }, []);

  const cancel = useCallback(() => {
    discardRef.current = true;
    stop();
    releaseStream();
    setStatus((current) => (current === "recording" || current === "requesting" ? "idle" : current));
    setElapsedSeconds(0);
  }, [releaseStream, stop]);

  const reset = useCallback(() => {
    setStatus(isRecordingSupported() ? "idle" : "unsupported");
    setElapsedSeconds(0);
  }, []);

  const start = useCallback(async () => {
    if (!isRecordingSupported()) {
      setStatus("unsupported");
      return;
    }
    if (recorderRef.current && recorderRef.current.state === "recording") {
      return;
    }
    setStatus("requesting");
    discardRef.current = false;
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true },
      });
    } catch (error) {
      setStatus(classifyError(error));
      return;
    }
    if (discardRef.current) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    streamRef.current = stream;
    const mimeType = pickMimeType();
    let recorder: MediaRecorder;
    try {
      recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    } catch {
      releaseStream();
      setStatus("unsupported");
      return;
    }
    chunksRef.current = [];
    recorder.ondataavailable = (event: BlobEvent) => {
      if (event.data && event.data.size > 0) {
        chunksRef.current.push(event.data);
      }
    };
    recorder.onstop = () => {
      const durationMs = Date.now() - startedAtRef.current;
      releaseStream();
      recorderRef.current = null;
      const chunks = chunksRef.current;
      chunksRef.current = [];
      if (discardRef.current) {
        return;
      }
      setStatus("idle");
      const blob = new Blob(chunks, { type: recorder.mimeType || mimeType || "audio/webm" });
      onRecordedRef.current({ blob, durationMs });
    };
    recorderRef.current = recorder;
    startedAtRef.current = Date.now();
    setElapsedSeconds(0);
    recorder.start();
    setStatus("recording");
    timerRef.current = setInterval(() => {
      const elapsed = Math.floor((Date.now() - startedAtRef.current) / 1000);
      setElapsedSeconds(elapsed);
      if (elapsed >= maxSeconds) {
        stop();
      }
    }, 250);
  }, [maxSeconds, releaseStream, stop]);

  return { status, elapsedSeconds, start, stop, cancel, reset };
}
