import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { VoiceInput } from "../components/VoiceInput";
import * as api from "../services/api";

vi.mock("../services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../services/api")>();
  return { ...actual, transcribeAudio: vi.fn() };
});
import type { TranscriptionResponse } from "../types";

// Fictitious demo utterances only (no real patient data).
const FR_TEXT = "Une personne saigne beaucoup au bras après une chute.";
const AR_TEXT = "شخص ينزف بشدة من ذراعه بعد السقوط.";
const DARIJA_TEXT = "واحد الراجل كيسيل ليه الدم بزاف من يدو.";

function transcription(
  overrides: Partial<TranscriptionResponse> = {},
): TranscriptionResponse {
  return {
    text: FR_TEXT,
    detected_language: "fr",
    language_probability: 0.98,
    suggested_language: "FR",
    audio_duration_seconds: 3.2,
    avg_logprob: -0.2,
    low_confidence: false,
    requires_confirmation: true,
    model: "base",
    model_load_ms: 0,
    transcription_ms: 640,
    real_time_factor: 0.2,
    segments: [],
    ...overrides,
  };
}

class FakeMediaRecorder {
  static isTypeSupported = () => true;
  static instances: FakeMediaRecorder[] = [];
  state: "inactive" | "recording" = "inactive";
  mimeType = "audio/webm";
  ondataavailable: ((event: { data: Blob }) => void) | null = null;
  onstop: (() => void) | null = null;

  constructor() {
    FakeMediaRecorder.instances.push(this);
  }

  start() {
    this.state = "recording";
  }

  stop() {
    if (this.state === "inactive") return;
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["fake-audio"], { type: "audio/webm" }) });
    this.onstop?.();
  }
}

function installMedia(getUserMedia: () => Promise<unknown>) {
  const track = { stop: vi.fn() };
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: {
      getUserMedia: vi.fn(async () => {
        await getUserMedia();
        return { getTracks: () => [track] };
      }),
    },
  });
  vi.stubGlobal("MediaRecorder", FakeMediaRecorder);
  return track;
}

function renderVoice(props: Partial<Parameters<typeof VoiceInput>[0]> = {}) {
  const onConfirm = vi.fn();
  const onFallbackToText = vi.fn();
  render(
    <VoiceInput
      language="FR"
      available
      disabled={false}
      onConfirm={onConfirm}
      onFallbackToText={onFallbackToText}
      {...props}
    />,
  );
  return { onConfirm, onFallbackToText };
}

async function recordOnce() {
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: /parler/i }));
  });
  await act(async () => {
    fireEvent.click(screen.getByRole("button", { name: /arrêter/i }));
  });
}

describe("VoiceInput", () => {
  beforeEach(() => {
    FakeMediaRecorder.instances = [];
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("bascule vers le texte quand la permission micro est refusée", async () => {
    installMedia(() =>
      Promise.reject(Object.assign(new Error("denied"), { name: "NotAllowedError" })),
    );
    const transcribe = vi.mocked(api.transcribeAudio);
    const { onFallbackToText, onConfirm } = renderVoice();

    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /parler/i }));
    });

    expect(screen.getByRole("alert")).toHaveTextContent(/accès au microphone refusé/i);
    fireEvent.click(screen.getByRole("button", { name: /écrire mon message/i }));
    expect(onFallbackToText).toHaveBeenCalled();
    expect(transcribe).not.toHaveBeenCalled();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("indique un navigateur sans enregistrement audio", () => {
    Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: undefined });
    vi.stubGlobal("MediaRecorder", undefined);
    renderVoice();
    expect(screen.getByRole("alert")).toHaveTextContent(/ne permet pas l'enregistrement/i);
    expect(screen.getByRole("button", { name: /parler/i })).toBeDisabled();
  });

  it("désactive le micro lorsque le moteur local est indisponible", () => {
    installMedia(() => Promise.resolve());
    renderVoice({ available: false });
    expect(screen.getByRole("button", { name: /parler/i })).toBeDisabled();
    expect(screen.getByText(/voix indisponible/i)).toBeInTheDocument();
  });

  it("propose la transcription sans l'envoyer, puis envoie la version corrigée", async () => {
    const track = installMedia(() => Promise.resolve());
    const transcribe = vi.mocked(api.transcribeAudio)
      .mockResolvedValue(transcription());
    const { onConfirm } = renderVoice();

    await recordOnce();

    const field = await screen.findByLabelText(/texte reconnu/i);
    expect(field).toHaveValue(FR_TEXT);
    expect(transcribe).toHaveBeenCalledWith(expect.any(Blob), "FR");
    expect(track.stop).toHaveBeenCalled(); // micro libéré
    expect(onConfirm).not.toHaveBeenCalled(); // jamais d'envoi automatique

    fireEvent.change(field, {
      target: { value: "Une personne saigne beaucoup à la jambe après une chute." },
    });
    expect(screen.getByText(/corrigé manuellement/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /confirmer et envoyer/i }));

    expect(onConfirm).toHaveBeenCalledWith(
      "Une personne saigne beaucoup à la jambe après une chute.",
    );
    expect(screen.queryByLabelText(/texte reconnu/i)).not.toBeInTheDocument();
  });

  it.each([
    ["AR", AR_TEXT, "العربية"],
    ["DARIJA", DARIJA_TEXT, "Darija"],
    ["EN", "A person is bleeding from their arm.", "English"],
  ] as const)(
    "gère un exemple fictif en %s",
    async (language, text, label) => {
      installMedia(() => Promise.resolve());
      const transcribe = vi.mocked(api.transcribeAudio)
        .mockResolvedValue(
          transcription({ text, detected_language: language === "EN" ? "en" : "ar", suggested_language: language }),
        );
      const { onConfirm } = renderVoice({ language });

      await recordOnce();

      expect(await screen.findByLabelText(/texte reconnu/i)).toHaveValue(text);
      expect(screen.getByText(label)).toBeInTheDocument();
      expect(transcribe).toHaveBeenCalledWith(expect.any(Blob), language);
      fireEvent.click(screen.getByRole("button", { name: /confirmer et envoyer/i }));
      expect(onConfirm).toHaveBeenCalledWith(text);
    },
  );

  it("signale une transcription incertaine et permet d'annuler", async () => {
    installMedia(() => Promise.resolve());
    vi.mocked(api.transcribeAudio).mockResolvedValue(
      transcription({ low_confidence: true, avg_logprob: -1.4 }),
    );
    const { onConfirm } = renderVoice();

    await recordOnce();

    expect(await screen.findByRole("alert")).toHaveTextContent(/incertaine/i);
    fireEvent.click(screen.getByRole("button", { name: /annuler/i }));
    expect(onConfirm).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: /parler/i })).toBeInTheDocument();
  });

  it("empêche l'envoi d'une transcription vide", async () => {
    installMedia(() => Promise.resolve());
    vi.mocked(api.transcribeAudio).mockResolvedValue(
      transcription({ text: "", low_confidence: true }),
    );
    renderVoice();

    await recordOnce();

    expect(await screen.findByRole("alert")).toHaveTextContent(/aucune parole/i);
    expect(screen.getByRole("button", { name: /confirmer et envoyer/i })).toBeDisabled();
  });

  it("affiche un repli texte si le serveur vocal est indisponible", async () => {
    installMedia(() => Promise.resolve());
    vi.mocked(api.transcribeAudio).mockRejectedValue(
      new api.ApiError("down", 503, "VOICE_UNAVAILABLE"),
    );
    const { onFallbackToText } = renderVoice();

    await recordOnce();

    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent(/moteur vocal local est indisponible/i),
    );
    fireEvent.click(screen.getByRole("button", { name: /écrire mon message/i }));
    expect(onFallbackToText).toHaveBeenCalled();
  });
});
