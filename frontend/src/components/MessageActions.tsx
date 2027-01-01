import { useEffect, useRef, useState } from "react";
import { CheckIcon, CopyIcon, FileTextIcon, RefreshIcon } from "./Icons";

interface MessageActionsProps {
  text: string;
  onRetry?: () => void;
  onOpenSource?: () => void;
  showRetry?: boolean;
  showSources?: boolean;
}

async function copyToClipboard(text: string): Promise<void> {
  if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.select();
  const copied = document.execCommand?.("copy") ?? false;
  document.body.removeChild(textarea);
  if (!copied) {
    throw new Error("copy_failed");
  }
}

export function MessageActions({
  text,
  onRetry,
  onOpenSource,
  showRetry = false,
  showSources = false,
}: MessageActionsProps) {
  const [copied, setCopied] = useState(false);
  const resetTimerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (resetTimerRef.current !== null) {
        window.clearTimeout(resetTimerRef.current);
      }
    };
  }, []);

  const handleCopy = async () => {
    try {
      await copyToClipboard(text);
      setCopied(true);
      if (resetTimerRef.current !== null) {
        window.clearTimeout(resetTimerRef.current);
      }
      resetTimerRef.current = window.setTimeout(() => {
        setCopied(false);
        resetTimerRef.current = null;
      }, 1800);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="message__actions" aria-label="Actions sur le message">
      <button
        type="button"
        className={`action-button ${copied ? "action-button--active" : ""}`}
        onClick={() => void handleCopy()}
        title="Copier le texte du message"
      >
        {copied ? <CheckIcon width={14} height={14} /> : <CopyIcon width={14} height={14} />}
        <span>{copied ? "Copié" : "Copier"}</span>
      </button>

      {showRetry && onRetry && (
        <button
          type="button"
          className="action-button"
          onClick={onRetry}
          title="Relancer la dernière réponse"
        >
          <RefreshIcon width={14} height={14} />
          <span>Réessayer</span>
        </button>
      )}

      {showSources && onOpenSource && (
        <button
          type="button"
          className="action-button"
          onClick={onOpenSource}
          title="Voir la source citée"
        >
          <FileTextIcon width={14} height={14} />
          <span>Sources</span>
        </button>
      )}
    </div>
  );
}
