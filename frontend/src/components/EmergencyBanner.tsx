import { SirenIcon } from "./Icons";

const CALL = {
  FR: "Ce prototype ne contacte pas automatiquement les secours. Appelez maintenant en haut-parleur et suivez le régulateur.",
  AR: "هذا النموذج لا يتصل بالطوارئ تلقائياً. اتصل الآن وشغّل مكبر الصوت واتبع إرشادات الطوارئ.",
  DARIJA: "هاد النموذج ما كيتاصلش بالإسعاف بوحدو. عيط دابا وشعل مكبر الصوت وتبع تعليمات المسعف.",
  EN: "This demo does not contact emergency services. Call now on speaker and follow the dispatcher.",
};

interface EmergencyBannerProps {
  language?: string;
  onOpenLimits?: () => void;
}

export function EmergencyBanner({ onOpenLimits, language }: EmergencyBannerProps) {
  const locale = language === "AR" || language === "DARIJA" || language === "EN" ? language : "FR";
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
        <p className="emergency-banner__contact">Maroc · <a href="tel:141">141 SAMU</a> · <a href="tel:15">15 Protection civile (fixe)</a> · <a href="tel:150">150 Ambulance</a> · <a href="tel:112">112 Police (mobile)</a></p>
        <p className="emergency-banner__note" dir="auto">
          {CALL[locale]}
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
