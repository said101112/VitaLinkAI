import type { LanguageCode } from "../types";
import { LANGUAGE_LABELS } from "../utils/labels";

const LANGUAGE_OPTIONS: Array<{ value: LanguageCode; label: string }> = [
  { value: "FR", label: "FR" },
  { value: "AR", label: "AR" },
  { value: "DARIJA", label: "Darija" },
  { value: "EN", label: "EN" },
  { value: "UNKNOWN", label: "Auto" },
];

interface LanguageSelectorProps {
  value: LanguageCode;
  onChange: (language: LanguageCode) => void;
  disabled?: boolean;
}

export function LanguageSelector({
  value,
  onChange,
  disabled = false,
}: LanguageSelectorProps) {
  return (
    <div
      className="language-selector"
      role="group"
      aria-label="Langue préférée pour l'analyse"
      title="Indice de langue. La langue réelle du message est détectée automatiquement."
    >
      <span className="language-selector__label">Langue</span>
      <div className="language-selector__options">
        {LANGUAGE_OPTIONS.map((option) => {
          const pressed = value === option.value;
          return (
            <button
              key={option.value}
              type="button"
              className={`language-selector__option ${
                pressed ? "language-selector__option--active" : ""
              }`}
              aria-pressed={pressed}
              title={LANGUAGE_LABELS[option.value]}
              onClick={() => onChange(option.value)}
              disabled={disabled}
            >
              {option.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
