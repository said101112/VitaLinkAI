import { useState } from "react";
import type { LanguageCode } from "../types";
import { DropletIcon, FlameIcon, HeartPulseIcon, MedicalCrossIcon, WindIcon } from "./Icons";

// Fictional messages from scripts/final_demo_cases.json, the four-language evaluation.
const SAMPLES: Record<"FR" | "AR" | "DARIJA" | "EN", {label: string; text: string}[]> = {
  "FR": [
    {
      "label": "Saignement externe",
      "text": "Une personne saigne beaucoup au niveau du bras après une chute."
    },
    {
      "label": "Étouffement",
      "text": "Un adulte s'étouffe en mangeant et ne peut plus parler."
    },
    {
      "label": "Perte de conscience",
      "text": "Une personne est inconsciente mais respire normalement."
    },
    {
      "label": "Brûlure",
      "text": "Une adulte s'est brûlé la main avec de l'eau bouillante."
    },
    {
      "label": "Arrêt cardiaque",
      "text": "Un adulte ne répond pas et ne respire plus normalement."
    },
    {
      "label": "Signes d’AVC",
      "text": "Une personne a soudain du mal à parler et son bras droit est faible."
    },
    {
      "label": "Convulsions",
      "text": "Une personne a des convulsions et ne répond pas."
    },
    {
      "label": "Traumatisme osseux",
      "text": "Après une chute, son avant-bras paraît déformé et lui fait très mal."
    },
    {
      "label": "Intoxication",
      "text": "Un adulte a avalé du produit de nettoyage par erreur."
    },
    {
      "label": "Douleur thoracique",
      "text": "Un adulte a une douleur persistante dans la poitrine mais il est conscient."
    }
  ],
  "EN": [
    {
      "label": "Bleeding",
      "text": "A person fell and is bleeding heavily from their arm."
    },
    {
      "label": "Choking",
      "text": "A person is choking on food and cannot speak."
    },
    {
      "label": "Unconsciousness",
      "text": "A person is unconscious but breathing normally."
    },
    {
      "label": "Burn",
      "text": "An adult has burned their hand with boiling water."
    },
    {
      "label": "Cardiac arrest",
      "text": "An adult is unresponsive and is not breathing normally."
    },
    {
      "label": "Stroke signs",
      "text": "Someone suddenly has trouble speaking and weakness in one arm."
    },
    {
      "label": "Seizure",
      "text": "A person has involuntary convulsions and is not responding."
    },
    {
      "label": "Suspected fracture",
      "text": "After a fall, someone's arm looks deformed and is very painful."
    },
    {
      "label": "Poisoning",
      "text": "An adult swallowed a cleaning product by mistake."
    },
    {
      "label": "Chest pain",
      "text": "An adult has persistent chest pain but is conscious."
    }
  ],
  "AR": [
    {
      "label": "نزيف خارجي",
      "text": "شخص ينزف بغزارة من ذراعه بعد السقوط."
    },
    {
      "label": "اختناق",
      "text": "شخص اختنق أثناء الأكل ولا يستطيع الكلام."
    },
    {
      "label": "فقدان الوعي",
      "text": "شخص فاقد للوعي لكنه يتنفس بشكل طبيعي."
    },
    {
      "label": "حرق",
      "text": "امرأة أصيبت بحرق في اليد بماء ساخن."
    },
    {
      "label": "توقف القلب",
      "text": "رجل لا يستجيب ولا يتنفس بشكل طبيعي."
    },
    {
      "label": "علامات السكتة",
      "text": "شخص يعاني فجأة من ضعف في ذراعه وصعوبة في الكلام."
    },
    {
      "label": "تشنجات",
      "text": "شخص يصاب بتشنجات وحركات لا إرادية."
    },
    {
      "label": "إصابة عظمية",
      "text": "سقط شخص وأصبح ذراعه مشوهاً ومؤلماً."
    },
    {
      "label": "تسمم",
      "text": "شخص بالغ ابتلع مادة تنظيف بالخطأ."
    },
    {
      "label": "ألم الصدر",
      "text": "شخص بالغ لديه ألم مستمر في الصدر وهو واعٍ."
    }
  ],
  "DARIJA": [
    {
      "label": "Nzif",
      "text": "Wa7ed kayn nzif bzzaf mn yeddou."
    },
    {
      "label": "Tcherreq",
      "text": "Wa7ed tcherreq b lmakla w ma kay9derch yehder."
    },
    {
      "label": "Ma kayjawebch",
      "text": "Wa7ed ma kayjawebch walakin kaytneffes 3adi."
    },
    {
      "label": "7riq",
      "text": "Wa7ed t7re9 f yeddou b lma skhoun."
    },
    {
      "label": "Ma kaytneffesch",
      "text": "Wa7ed ma kayjawebch w ma kaytneffesch."
    },
    {
      "label": "3alamat AVC",
      "text": "Wa7ed fje2a wlat lhedra dyalou s3iba w yeddou d3fat."
    },
    {
      "label": "Tchenjoujat",
      "text": "Wa7ed kaytchennj w jismou kayt7errek bla ma y9der y7bess."
    },
    {
      "label": "Kser",
      "text": "Wa7ed ta7, yeddou wlat m3ewja w katwje3ou bzzaf."
    },
    {
      "label": "Tsemom",
      "text": "Wa7ed chreb produit dyal tn9iya b lghalat."
    },
    {
      "label": "Wja3 sder",
      "text": "Wa7ed 3andou wje3 f sder bzzaf walakin kayjaweb."
    }
  ]
};
const ICONS = [DropletIcon, WindIcon, HeartPulseIcon, FlameIcon];
export function WelcomeState({ disabled, onSelect, language = "FR" }: {
  disabled: boolean; onSelect: (text: string) => void; language?: LanguageCode;
}) {
  const [expanded, setExpanded] = useState(false);
  const suggestions = SAMPLES[language === "UNKNOWN" ? "FR" : language];
  return (
    <div className="welcome">
      <span className="welcome__mark" aria-hidden="true"><MedicalCrossIcon width={24} height={24} /></span>
      <p className="welcome__eyebrow">Assistant pré-hospitalier</p>
      <h2 className="welcome__title">Comment puis-je vous aider&nbsp;?</h2>
      <p className="welcome__text">
        Décrivez les faits observés en français, arabe, darija ou anglais.
        Les réponses s’appuient sur des fiches pédagogiques sourcées.
      </p>
      <div className="welcome__suggestions" aria-label="Situations fictives de démonstration">
        {suggestions.slice(0, expanded ? suggestions.length : 4).map((suggestion, i) => {
          const Icon = ICONS[i] ?? MedicalCrossIcon;
          return <button key={suggestion.label} type="button" className="suggestion" disabled={disabled}
            onClick={() => onSelect(suggestion.text)}>
            <span className="suggestion__icon" aria-hidden="true"><Icon width={16} height={16} /></span>
            <span className="suggestion__body" dir="auto">
              <span className="suggestion__label">{suggestion.label}</span>
              <span className="suggestion__text">{suggestion.text}</span>
            </span>
          </button>;
        })}
      </div>
      <button type="button" className="button button--ghost welcome__more" aria-expanded={expanded}
        onClick={() => setExpanded(v => !v)}>{expanded ? "Afficher moins" : "Voir les 10 scénarios"}</button>
      <p className="welcome__footnote">Exemples fictifs · prototype non validé médicalement.</p>
    </div>
  );
}
