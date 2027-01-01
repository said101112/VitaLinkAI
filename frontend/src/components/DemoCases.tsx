import type { LanguageCode } from "../types";

const SAMPLES: Record<"FR" | "AR" | "DARIJA" | "EN", [string, string][]> = {
  EN: [
    ["Bleeding", "A person is bleeding heavily from their arm after a fall."],
    ["Choking", "An adult is choking on food and cannot speak."],
    ["Stroke signs", "Someone suddenly has trouble speaking and weakness in one arm."],
    ["Burn", "A person burned their hand with boiling water."],
  ],
  FR: [
    ["Saignement", "Une personne saigne beaucoup au niveau du bras après une chute."],
    ["Étouffement", "Un adulte s'étouffe en mangeant et ne peut plus parler."],
    ["AVC", "Une personne a soudain du mal à parler et son bras droit est faible."],
    ["Brûlure", "Une adulte s'est brûlé la main avec de l'eau bouillante."],
  ],
  AR: [
    ["نزيف", "شخص ينزف بغزارة من ذراعه بعد السقوط."],
    ["اختناق", "شخص اختنق أثناء الأكل ولا يستطيع الكلام."],
    ["اضطراب الكلام", "شخص يعاني فجأة من ضعف في ذراعه وصعوبة في الكلام."],
    ["حرق", "امرأة أصيبت بحرق في اليد بماء ساخن."],
  ],
  DARIJA: [
    ["Nzif", "Wa7ed kayn nzif bzzaf mn yeddou."],
    ["Tcherreq", "Wa7ed tcherreq b lmakla w ma kay9derch yehder."],
    ["Tchenjoujat", "Wa7ed kaytchennj w jismou kayt7errek bla ma y9der y7bess."],
    ["7riq", "Wa7ed t7re9 f yeddou b lma skhoun."],
  ],
};

export function DemoCases({ language, busy, onSend }: {
  language: LanguageCode; busy: boolean; onSend: (text: string) => void;
}) {
  return (
    <section className="info-card demo-cases">
      <h2>Cas de démonstration</h2>
      <p className="info-card__note">Messages fictifs · sélectionnez une langue puis un cas. Créez une nouvelle conversation avant de changer de scénario.</p>
      <div className="demo-cases__grid">
        {SAMPLES[language === "UNKNOWN" ? "FR" : language].map(([label, text]) => (
          <button type="button" key={label} className="button button--ghost" disabled={busy}
            onClick={() => onSend(text)}>{label}</button>
        ))}
      </div>
    </section>
  );
}
