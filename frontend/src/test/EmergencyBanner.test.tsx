import { render, screen } from "@testing-library/react";
import { EmergencyBanner } from "../components/EmergencyBanner";

describe("EmergencyBanner", () => {
  it("affiche les coordonnées d’urgence et le statut de démonstration", () => {
    render(<EmergencyBanner />);

    expect(
      screen.getByRole("heading", { name: /urgence vitale/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/150.*protection civile/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/ne contacte pas automatiquement/i),
    ).toBeInTheDocument();
  });

  it("ne présente pas de numéro international non vérifié", () => {
    render(<EmergencyBanner />);
    expect(screen.queryByText(/\b(17|18|112|911)\b/)).not.toBeInTheDocument();
  });
});
