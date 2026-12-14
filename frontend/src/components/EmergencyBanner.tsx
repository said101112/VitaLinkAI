const DEFAULT_CONTACT_PLACEHOLDER =
  "Numéro d'urgence local : À CONFIGURER — non vérifié par l'équipe projet";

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
          les services d'urgence et ne remplace pas une évaluation médicale. Les
          coordonnées affichées sont des espaces réservés : elles doivent être
          vérifiées et configurées par l'équipe projet avant toute diffusion.
        </p>
      </div>
    </section>
  );
}
