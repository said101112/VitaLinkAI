import { fireEvent, render, screen } from "@testing-library/react";
import { Sidebar } from "../components/Sidebar";
import type { ConversationRecord } from "../types";

const conversation: ConversationRecord = {
  id: "conversation-1",
  title: "Douleur thoracique",
  session: null,
  messages: [],
  language: "FR",
  createdAt: "2026-01-01T10:00:00Z",
  updatedAt: "2026-01-01T10:05:00Z",
};

function renderSidebar(overrides?: Partial<React.ComponentProps<typeof Sidebar>>) {
  const props: React.ComponentProps<typeof Sidebar> = {
    open: true,
    onClose: vi.fn(),
    onNewConversation: vi.fn(),
    conversations: [conversation],
    activeConversationId: "conversation-1",
    onSelectConversation: vi.fn(),
    preferredLanguage: "FR",
    onLanguageChange: vi.fn(),
    busy: false,
    ...overrides,
  };
  render(<Sidebar {...props} />);
  return props;
}

describe("Sidebar", () => {
  it("sélectionne une conversation de l'historique", () => {
    const props = renderSidebar();
    const item = screen.getByRole("button", { name: /douleur thoracique/i });

    expect(item).toHaveAttribute("aria-current", "true");
    fireEvent.click(item);
    expect(props.onSelectConversation).toHaveBeenCalledWith("conversation-1");
  });

  it("démarre une nouvelle conversation et change la langue", () => {
    const props = renderSidebar();

    fireEvent.click(
      screen.getByRole("button", { name: /nouvelle conversation/i }),
    );
    expect(props.onNewConversation).toHaveBeenCalledTimes(1);

    fireEvent.click(screen.getByRole("button", { name: "AR" }));
    expect(props.onLanguageChange).toHaveBeenCalledWith("AR");

    fireEvent.click(
      screen.getByRole("button", { name: "Fermer la navigation" }),
    );
    expect(props.onClose).toHaveBeenCalledTimes(1);
  });

  it("affiche un état vide sans conversation", () => {
    renderSidebar({ conversations: [], activeConversationId: "new" });
    expect(
      screen.getByText(/conversations apparaîtront ici/i),
    ).toBeInTheDocument();
  });
});
