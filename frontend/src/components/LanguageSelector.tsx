import type { LanguageCode } from "../types";
import { LANGUAGE_LABELS } from "../utils/labels";

const LANGUAGE_OPTIONS: LanguageCode[] = ["FR", "AR", "DARIJA", "EN", "UNKNOWN"];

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
    <label className="language-selector">
      <span className="language-selector__label">Langue</span>
      <select
        value={value}
        onChange={(event) => onChange(event.target.value as LanguageCode)}
        disabled={disabled}
        aria-label="Langue préférée pour l'analyse (la détection reste automatique)"
        title="Indice de langue. La langue réelle du message est détectée automatiquement."
      >
        {LANGUAGE_OPTIONS.map((language) => (
          <option key={language} value={language}>
            {LANGUAGE_LABELS[language]}
          </option>
        ))}
      </select>
    </label>
  );
}
