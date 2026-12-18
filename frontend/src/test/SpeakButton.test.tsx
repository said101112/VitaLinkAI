import { act, fireEvent, render, screen } from "@testing-library/react";
import { SpeakButton } from "../components/SpeakButton";
import * as api from "../services/api";

vi.mock("../services/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../services/api")>();
  return { ...actual, synthesizeSpeech: vi.fn() };
});

const FIXED_TEXT =
  "Je ne suis pas certain de comprendre la situation d'urgence.";

describe("SpeakButton", () => {
  beforeEach(() => {
    // jsdom does not implement object URLs.
    URL.createObjectURL = vi.fn(() => "blob:fake");
    URL.revokeObjectURL = vi.fn();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("synthétise la réponse fixe et la lit localement", async () => {
    const play = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal(
      "Audio",
      vi.fn(() => ({ play, pause: vi.fn(), onended: null, onerror: null })),
    );
    const synth = vi.mocked(api.synthesizeSpeech).mockResolvedValue({
      audio: new Blob(["RIFF"], { type: "audio/wav" }),
      latencyMs: 312,
      roundTripMs: 340,
      voice: "espeak-ng:fr",
    });

    render(<SpeakButton text={FIXED_TEXT} language="FR" />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /écouter/i }));
    });

    expect(synth).toHaveBeenCalledWith(FIXED_TEXT, "FR");
    expect(play).toHaveBeenCalled();
    expect(screen.getByText(/synthèse locale 312 ms/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /arrêter la lecture/i })).toBeInTheDocument();
  });

  it("affiche une erreur non bloquante si la synthèse est indisponible", async () => {
    vi.mocked(api.synthesizeSpeech).mockRejectedValue(
      new api.ApiError("down", 503, "VOICE_UNAVAILABLE"),
    );

    render(<SpeakButton text={FIXED_TEXT} language="FR" />);
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: /écouter/i }));
    });

    expect(screen.getByRole("alert")).toHaveTextContent(/moteur vocal local est indisponible/i);
  });
});
