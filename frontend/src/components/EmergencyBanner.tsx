import { SirenIcon } from "./Icons";

const DEFAULT_CONTACT_PLACEHOLDER =
  "Maroc : 150 (ambulance / protection civile), 15 depuis un fixe";

interface EmergencyBannerProps {
  onOpenLimits?: () => void;
}

export function EmergencyBanner({ onOpenLimits }: EmergencyBannerProps) {
  const contactPlaceholder =
    import.meta.env.VITE_EMERGENCY_CONTACT_NUMBER?.trim() ||
    import.meta.env.VITE_EMERGENCY_CONTACT_PLACEHOLDER?.trim() ||
    DEFAULT_CONTACT_PLACEHOLDER;

  return (
    <section
      className="emergency-banner"
      role="region"
      aria-label="Informations d'urgence"
    >
      <div className="emergency-banner__inner">
        <span className="emergency-banner__icon" aria-hidden="true">
          <SirenIcon width={14} height={14} />
        </span>
        <h2>Urgence vitale</h2>
        <p className="emergency-banner__contact">{contactPlaceholder}</p>
        <p className="emergency-banner__note">
          Ce prototype ne contacte pas automatiquement les secours. En cas réel, appelez immédiatement les secours locaux.
        </p>
        <button
          type="button"
          className="emergency-banner__link"
          onClick={onOpenLimits}
        >
          Mentions &amp; limites
        </button>
      </div>
    </section>
  );
}
