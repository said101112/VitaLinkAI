import { useEffect, useRef, useState, type ReactNode } from "react";
import { MAX_MESSAGE_LENGTH } from "../hooks/useChat";
import { SendIcon, StopIcon } from "./Icons";

interface MessageInputProps {
  onSend: (text: string) => void;
  disabled: boolean;
  isSending: boolean;
  onStop?: () => void;
  voiceControl?: ReactNode;
}

export function MessageInput({
  onSend,
  disabled,
  isSending,
  onStop,
  voiceControl,
}: MessageInputProps) {
  const [value, setValue] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);
  const fieldRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const field = fieldRef.current;
    if (!field) {
      return;
    }
    field.style.height = "auto";
    if (field.scrollHeight > 0) {
      field.style.height = `${Math.min(field.scrollHeight, 168)}px`;
    }
  }, [value]);

  const submit = () => {
    const trimmed = value.trim();
    if (!trimmed) {
      setLocalError("Décrivez la situation avant d'envoyer un message.");
      return;
    }
    if (disabled || isSending) {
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
  const showRemaining = remaining <= 200;

  return (
    <form
      className="composer"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <label className="sr-only" htmlFor="message-field">
        Votre description
      </label>

      <div className="composer__box">
        <textarea
          ref={fieldRef}
          id="message-field"
          className="composer__field"
          value={value}
          onChange={(event) => {
            setValue(event.target.value);
            if (localError) {
              setLocalError(null);
            }
          }}
          onKeyDown={handleKeyDown}
          placeholder="Décrivez les faits observés…"
          rows={1}
          maxLength={MAX_MESSAGE_LENGTH}
          disabled={disabled}
          aria-describedby="message-help"
        />

        {voiceControl}
        <div className="composer__bar">
          <p id="message-help" className="composer__hint">
            {showRemaining
              ? `${remaining} caractères restants`
              : "Entrée pour envoyer · Maj+Entrée pour une nouvelle ligne"}
          </p>

          {isSending && onStop ? (
            <button
              type="button"
              className="composer__stop"
              onClick={onStop}
              aria-label="Afficher toute la réponse"
            >
              <StopIcon width={14} height={14} />
              <span>Afficher tout</span>
            </button>
          ) : (
            <button
              type="submit"
              className="composer__send"
              disabled={disabled || isSending || !value.trim()}
              aria-label="Envoyer"
              title="Envoyer"
            >
              <SendIcon width={17} height={17} />
            </button>
          )}
        </div>
      </div>

      {localError && (
        <p className="composer__error" role="alert">
          {localError}
        </p>
      )}

      <p className="composer__caption">
        Contenu de démonstration — ne remplace pas les secours.
      </p>
    </form>
  );
}
