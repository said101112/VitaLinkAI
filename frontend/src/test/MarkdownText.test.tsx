import { render, screen } from "@testing-library/react";
import { MarkdownText } from "../components/MarkdownText";

describe("MarkdownText", () => {
  it("rend titres, listes et styles en ligne sans interpréter le HTML brut", () => {
    const { container } = render(
      <MarkdownText
        text={
          "## Consignes\n\n**Important** avec `code` et *attention*.\n\n- Premier\n- Deuxième\n\n<script>alert(1)</script>"
        }
      />,
    );

    expect(
      screen.getByRole("heading", { level: 3, name: "Consignes" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Important").tagName).toBe("STRONG");
    expect(screen.getByText("code").tagName).toBe("CODE");
    expect(screen.getByText("attention").tagName).toBe("EM");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    expect(
      screen.getByText("<script>alert(1)</script>"),
    ).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
  });

  it("ajoute l'élément de fin pendant le streaming", () => {
    render(
      <MarkdownText
        text="Bonjour"
        trailing={<span data-testid="stream-cursor" />}
      />,
    );

    expect(screen.getByTestId("stream-cursor")).toBeInTheDocument();
  });
});
