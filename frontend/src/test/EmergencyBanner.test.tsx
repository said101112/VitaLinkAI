import { render, screen } from "@testing-library/react";
import { EmergencyBanner } from "../components/EmergencyBanner";

describe("EmergencyBanner", () => {
  it("affiche les coordonnées d’urgence et le statut de démonstration", () => {
    render(<EmergencyBanner />);

    expect(
      screen.getByRole("heading", { name: /urgence vitale/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/15 protection civile/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/ne contacte pas automatiquement/i),
    ).toBeInTheDocument();
  });

  it("ne présente pas de numéro international non vérifié", () => {
    render(<EmergencyBanner />);
    for (const number of ["141", "15", "150", "112"]) {
      expect(screen.getByRole("link", {name: new RegExp("^" + number + " ")})).toHaveAttribute("href", "tel:" + number);
    }
    expect(screen.getByText(/haut-parleur/)).toBeInTheDocument();
    expect(screen.queryByText(/\b(17|18|911)\b/)).not.toBeInTheDocument();
  });
});
