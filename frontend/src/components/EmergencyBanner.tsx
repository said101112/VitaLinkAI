const DEFAULT_CONTACT_PLACEHOLDER =
  "Maroc : 150 (ambulance / protection civile), 15 depuis un fixe";

export function EmergencyBanner() {
  const contactPlaceholder =
    import.meta.env.VITE_EMERGENCY_CONTACT_PLACEHOLDER?.trim() ||
    DEFAULT_CONTACT_PLACEHOLDER;

  return (
    <section
      className="emergency-banner"
      role="region"
      aria-label="Informations d'urgence"
    >
      <div className="emergency-banner__mark" aria-hidden="true">
        SOS
      </div>
      <div className="emergency-banner__content">
        <h2>En cas d'urgence vitale</h2>
        <p className="emergency-banner__contact">{contactPlaceholder}</p>
        <p>
          Ce prototype académique <strong>ne contacte pas automatiquement</strong>{" "}
          les services d'urgence. En cas réel, appelez immédiatement les secours et mettez le téléphone en haut-parleur. Les fiches sont réservées à la démonstration; suivez les instructions du régulateur.
        </p>
      </div>
    </section>
  );
}
