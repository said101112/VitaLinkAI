import { useState } from "react";
import { MAX_MESSAGE_LENGTH } from "../hooks/useChat";

interface MessageInputProps {
  onSend: (text: string) => void;
  disabled: boolean;
  isSending: boolean;
}

export function MessageInput({
  onSend,
  disabled,
  isSending,
}: MessageInputProps) {
  const [value, setValue] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);

  const submit = () => {
    const trimmed = value.trim();
    if (!trimmed) {
      setLocalError("Décrivez la situation avant d'envoyer un message.");
      return;
    }
    if (disabled) {
      return;
    }
    setLocalError(null);
    onSend(trimmed);
    setValue("");
  };

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (
      event.key === "Enter" &&
      !event.shiftKey &&
      !event.nativeEvent.isComposing
    ) {
      event.preventDefault();
      submit();
    }
  };

  const remaining = MAX_MESSAGE_LENGTH - value.length;

  return (
    <form
      className="message-input"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <label className="message-input__label" htmlFor="message-field">
        Votre description
      </label>
      <textarea
        id="message-field"
        className="message-input__field"
        value={value}
        onChange={(event) => {
          setValue(event.target.value);
          if (localError) {
            setLocalError(null);
          }
        }}
        onKeyDown={handleKeyDown}
        placeholder="Décrivez les faits observés (français, arabe, darija ou anglais)…"
        rows={2}
        maxLength={MAX_MESSAGE_LENGTH}
        disabled={disabled}
        aria-describedby="message-help"
      />
      <div className="message-input__footer">
        <p id="message-help" className="message-input__help">
          Entrée pour envoyer · Maj+Entrée pour aller à la ligne ·{" "}
          {remaining} caractères restants
        </p>
        <button
          type="submit"
          className="button button--primary message-input__send"
          disabled={disabled || isSending || !value.trim()}
        >
          {isSending ? "Analyse…" : "Envoyer"}
        </button>
      </div>
      {localError && (
        <p className="message-input__error" role="alert">
          {localError}
        </p>
      )}
    </form>
  );
}
