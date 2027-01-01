import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Handover } from "../components/Handover";
import { apiClient, ApiError } from "../services/api";

const data = {
  session_id: "demo",
  last_category: "UNKNOWN",
  observations: [
    { field: "Lieu indiqué", status: "KNOWN", value: "Hall fictif" },
    { field: "Heure", status: "UNKNOWN", value: "valeur ignorée" },
  ],
};
const gps = vi.fn();
const writeText = vi.fn();
const locate = () => fireEvent.click(screen.getByText(/Autoriser et utiliser/));
const address = () => screen.getByLabelText(/Adresse ou repère/);
const position = { coords: { latitude: 0.12345, longitude: -0.54321 } };

beforeEach(() => {
  vi.spyOn(apiClient, "get").mockResolvedValue({ data });
  vi.stubGlobal("navigator", { geolocation: { getCurrentPosition: gps }, clipboard: { writeText } });
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

describe("Bilan de démonstration", () => {
  it("demande le GPS à l’ouverture et préserve le repère saisi entre-temps", async () => {
    const update = vi.fn();
    render(<Handover sessionId="demo" busy={false} onLocation={update} />);
    expect(gps).toHaveBeenCalledTimes(1);
    fireEvent.change(address(), {target: {value: "Entrée B"}});
    act(() => gps.mock.calls[0][0](position));
    expect(update).toHaveBeenLastCalledWith("Entrée B");
    await screen.findByText(/Hall fictif/);
  });

  it("attend le consentement et ne copie que sur demande", async () => {
    render(<Handover sessionId="demo" busy={false} />);
    expect(screen.getByText(/Chargement du bilan/)).toBeInTheDocument();
    expect(await screen.findByText("Lieu indiqué : Hall fictif")).toBeInTheDocument();
    expect(apiClient.get).toHaveBeenCalledWith("/sessions/demo/summary");
    expect(screen.getByText("Heure")).toBeInTheDocument();
    expect(screen.getByText("Conscience")).toBeInTheDocument();
    expect(screen.getByText("Respiration")).toBeInTheDocument();
    expect(gps).not.toHaveBeenCalled();
    locate();
    act(() => gps.mock.calls[0][0](position));
    expect(address()).toHaveValue("0.12345, -0.54321");
    expect(writeText).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("Copier le bilan"));
    await screen.findByText("Bilan copié.");
    const text = writeText.mock.calls[0][0];
    expect(text).toContain("0.12345, -0.54321");
    expect(text).toContain("Lieu indiqué : Hall fictif");
    expect(text).toContain("Champs inconnus\nHeure");
    expect(text).not.toMatch(/valeur ignorée|UNKNOWN/);
  });

  it("conserve la saisie après refus et propose la copie manuelle", async () => {
    writeText.mockRejectedValueOnce(new Error());
    render(<Handover sessionId="demo" busy={false} />);
    locate();
    act(() => gps.mock.calls[0][1]({ code: 1 }));
    expect(screen.getByText(/Accès refusé/)).toBeInTheDocument();
    fireEvent.change(address(), { target: { value: "Parc fictif" } });
    fireEvent.click(await screen.findByText("Copier le bilan"));
    const fallback = await screen.findByLabelText("Bilan à copier");
    expect((fallback as HTMLTextAreaElement).value).toContain("Parc fictif");
  });

  it("ignore une position tardive et recharge le bilan après un message", async () => {
    const view = render(<Handover sessionId="demo" busy={false} />);
    await screen.findByText("Heure");
    locate();
    fireEvent.change(address(), { target: { value: "Quai fictif" } });
    act(() => gps.mock.calls[0][0](position));
    expect(address()).toHaveValue("Quai fictif");
    view.rerender(<Handover sessionId="demo" busy />);
    expect(screen.queryByText("Copier le bilan")).toBeNull();
    vi.mocked(apiClient.get).mockResolvedValueOnce({ data: { ...data, observations: [] } });
    view.rerender(<Handover sessionId="demo" busy={false} />);
    await screen.findByText("Aucune observation rapportée.");
    expect(address()).toHaveValue("Quai fictif");
    expect(screen.queryByText("Heure")).toBeNull();
  });

  it("permet de réessayer après une panne, même sans GPS", async () => {
    vi.stubGlobal("navigator", {});
    vi.mocked(apiClient.get).mockRejectedValueOnce(new ApiError("offline", 503));
    render(<Handover sessionId="demo" busy={false} />);
    locate();
    expect(screen.getByText(/Géolocalisation indisponible/)).toBeInTheDocument();
    fireEvent.click(await screen.findByText("Réessayer"));
    await screen.findByText("Heure");
  });

  it("bloque la copie pour une session expirée", async () => {
    vi.mocked(apiClient.get).mockRejectedValueOnce(new ApiError("expired", 410));
    render(<Handover sessionId="demo" busy={false} />);
    await screen.findByText(/Session expirée/);
    expect(screen.queryByText("Copier le bilan")).toBeNull();
  });
});
