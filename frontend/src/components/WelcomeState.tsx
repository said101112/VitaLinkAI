import type { ReactNode } from "react";
import {
  DropletIcon,
  FlameIcon,
  HeartPulseIcon,
  MedicalCrossIcon,
  WindIcon,
} from "./Icons";

interface Suggestion {
  label: string;
  text: string;
  icon: ReactNode;
}

const SUGGESTIONS: Suggestion[] = [
  {
    label: "Saignement externe",
    text: "Une personne saigne abondamment au niveau du bras.",
    icon: <DropletIcon width={16} height={16} />,
  },
  {
    label: "Étouffement",
    text: "Quelqu'un s'étouffe et ne peut plus parler.",
    icon: <WindIcon width={16} height={16} />,
  },
  {
    label: "Perte de conscience",
    text: "Une personne est inconsciente et ne répond pas.",
    icon: <HeartPulseIcon width={16} height={16} />,
  },
  {
    label: "Brûlure",
    text: "Une personne s'est brûlée gravement au bras.",
    icon: <FlameIcon width={16} height={16} />,
  },
];

interface WelcomeStateProps {
  disabled: boolean;
  onSelect: (text: string) => void;
}

export function WelcomeState({ disabled, onSelect }: WelcomeStateProps) {
  return (
    <div className="welcome">
      <span className="welcome__mark" aria-hidden="true">
        <MedicalCrossIcon width={24} height={24} />
      </span>
      <p className="welcome__eyebrow">Assistant pré-hospitalier</p>
      <h2 className="welcome__title">Comment puis-je vous aider&nbsp;?</h2>
      <p className="welcome__text">
        Décrivez les faits observés, en français, en arabe ou en darija. Les
        réponses s'appuient uniquement sur des documents de démonstration
        approuvés.
      </p>

      <div className="welcome__suggestions" aria-label="Situations fréquentes">
        {SUGGESTIONS.map((suggestion) => (
          <button
            key={suggestion.label}
            type="button"
            className="suggestion"
            onClick={() => onSelect(suggestion.text)}
            disabled={disabled}
          >
            <span className="suggestion__icon" aria-hidden="true">
              {suggestion.icon}
            </span>
            <span className="suggestion__body">
              <span className="suggestion__label">{suggestion.label}</span>
              <span className="suggestion__text">{suggestion.text}</span>
            </span>
          </button>
        ))}
      </div>

      <p className="welcome__footnote">
        Outil de démonstration — ne remplace pas les secours.
      </p>
    </div>
  );
}
