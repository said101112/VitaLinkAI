import { fireEvent, render, screen } from "@testing-library/react";
import { EmergencyBanner } from "../components/EmergencyBanner";

describe("EmergencyBanner", () => {
  it("affiche un espace réservé pour le numéro d'urgence sans inventer de numéro", () => {
    render(<EmergencyBanner />);

    expect(
      screen.getByRole("heading", { name: /urgence vitale/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/À CONFIGURER — non vérifié par l'équipe projet/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/ne contacte pas automatiquement/i),
    ).toBeInTheDocument();
  });

  it("ne contient aucun numéro d'urgence codé en dur", () => {
    render(<EmergencyBanner />);
    expect(screen.queryByText(/\b(15|17|18|112|911)\b/)).not.toBeInTheDocument();
  });

  it("ouvre les mentions et limites", () => {
    const onOpenLimits = vi.fn();
    render(<EmergencyBanner onOpenLimits={onOpenLimits} />);

    fireEvent.click(
      screen.getByRole("button", { name: /mentions & limites/i }),
    );
    expect(onOpenLimits).toHaveBeenCalledTimes(1);
  });
});
