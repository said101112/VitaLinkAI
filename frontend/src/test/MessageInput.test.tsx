import { fireEvent, render, screen } from "@testing-library/react";
import { MessageInput } from "../components/MessageInput";

function renderInput(onSend = vi.fn(), disabled = false) {
  render(
    <MessageInput onSend={onSend} disabled={disabled} isSending={false} />,
  );
  return {
    onSend,
    field: screen.getByLabelText(/votre description/i),
    button: screen.getByRole("button", { name: /envoyer/i }),
  };
}

describe("MessageInput", () => {
  it("refuse un message vide avec un message d'erreur local", () => {
    const { onSend, button } = renderInput();
    fireEvent.submit(button.closest("form") as HTMLFormElement);

    expect(onSend).not.toHaveBeenCalled();
    expect(
      screen.getByRole("alert"),
    ).toHaveTextContent(/décrivez la situation/i);
  });

  it("envoie le texte saisi et vide le champ", () => {
    const { onSend, field, button } = renderInput();
    fireEvent.change(field, {
      target: { value: "Mon père saigne abondamment au bras." },
    });
    fireEvent.click(button);

    expect(onSend).toHaveBeenCalledWith(
      "Mon père saigne abondamment au bras.",
    );
    expect(field).toHaveValue("");
  });

  it("envoie avec Entrée et conserve le retour à la ligne avec Maj+Entrée", () => {
    const { onSend, field } = renderInput();
    fireEvent.change(field, { target: { value: "Situation observée" } });

    fireEvent.keyDown(field, { key: "Enter", shiftKey: true });
    expect(onSend).not.toHaveBeenCalled();

    fireEvent.keyDown(field, { key: "Enter" });
    expect(onSend).toHaveBeenCalledWith("Situation observée");
  });

  it("empêche l'envoi lorsque le composant est désactivé", () => {
    const onSend = vi.fn();
    render(
      <MessageInput onSend={onSend} disabled isSending={false} />,
    );

    fireEvent.change(screen.getByLabelText(/votre description/i), {
      target: { value: "Message pendant le chargement" },
    });
    fireEvent.click(screen.getByRole("button", { name: /envoyer/i }));

    expect(onSend).not.toHaveBeenCalled();
  });

  it("propose d'arrêter la génération en cours", () => {
    const onStop = vi.fn();
    render(
      <MessageInput
        onSend={vi.fn()}
        disabled={false}
        isSending
        onStop={onStop}
      />,
    );

    expect(
      screen.queryByRole("button", { name: /envoyer/i }),
    ).not.toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Arrêter la génération" }),
    );

    expect(onStop).toHaveBeenCalledTimes(1);
  });
});
