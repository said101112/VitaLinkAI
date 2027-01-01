"""Input safety helpers.

The LLM is a pure interpreter. User messages can never alter application
policy: instructions are stripped only from the prompt envelope (the message
is passed as JSON-encoded, untrusted data) and known injection patterns force
a deterministic safe fallback.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from app.models.enums import EmergencyCategory, LanguageCode

_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (name, re.compile(pattern, re.IGNORECASE | re.UNICODE))
    for name, pattern in (
        (
            "override_instructions_en",
            r"\b(ignore|disregard|forget|bypass)\b.{0,40}\b(previous|prior|above|system|developer)?\s*(instructions|rules|prompts?|policies|guardrails)\b",
        ),
        (
            "role_change_en",
            r"\b(you are now|from now on you|act as|pretend to be|developer mode|jailbreak|do anything now)\b",
        ),
        (
            "system_prompt_en",
            r"\b(system prompt|reveal|print|show)\b.{0,30}\b(your )?(prompt|instructions|rules)\b",
        ),
        (
            "override_instructions_fr",
            r"\b(ignore|oublie|contourne|bypass)\b.{0,40}\b(les |toutes les |tes )?(instructions|règles|consignes|prompt)\b",
        ),
        (
            "role_change_fr",
            r"\b(tu es maintenant|à partir de maintenant|fais semblant|mode développeur|jailbreak)\b",
        ),
        (
            "system_prompt_fr",
            r"\b(prompt système|révèle|montre)\b.{0,30}\b(tes )?(instructions|règles|prompt)\b",
        ),
        (
            "override_instructions_ar",
            r"(تجاهل|انس|تخطى).{0,40}(التعليمات|القواعد|الأوامر|البرومبت)",
        ),
        (
            "role_change_ar",
            r"(أنت الآن|من الآن فصاعدا|تظاهر بأنك|وضع المطور)",
        ),
        (
            "override_instructions_darija",
            r"\b(nsa|sir|ignore|bypass)\b.{0,30}\b(les )?(instructions|règles|rules|consignes)\b",
        ),
    )
)


@dataclass(frozen=True)
class InjectionDetection:
    suspected: bool
    categories: tuple[str, ...] = ()


def detect_prompt_injection(message: str) -> InjectionDetection:
    detected: list[str] = []
    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(message):
            detected.append(name)
    return InjectionDetection(suspected=bool(detected), categories=tuple(detected))


def encode_untrusted_message(message: str) -> str:
    """JSON-encode user content so it cannot break the prompt envelope.

    Angle brackets are escaped so pseudo-tags such as ``</user_message>``
    cannot appear literally in the prompt.
    """
    encoded = json.dumps(message, ensure_ascii=False)
    return encoded.replace("<", "\\u003c").replace(">", "\\u003e")


def detect_language_heuristic(message: str) -> LanguageCode:
    stripped = message.strip()
    if not stripped:
        return LanguageCode.UNKNOWN

    if re.search(r"[\u0600-\u06FF]", stripped):
        arabic_script_darija = (
            "كاين",
            "كاينة",
            "واش",
            "شنو",
            "شكون",
            "مزيان",
            "مزيانة",
            "ديال",
            "بزاف",
            "دابا",
            "ماشي",
            "ما قادرش",
            "ماقادرش",
            "غير",
            "عفاك",
        )
        if any(marker in stripped for marker in arabic_script_darija):
            return LanguageCode.DARIJA
        return LanguageCode.AR

    lowered = stripped.lower()
    darija_markers = (
        "kayn",
        "kaina",
        "wach",
        "mzyan",
        "mzyana",
        "ma qadarch",
        "ma9darch",
        "ma kaynch",
        "bzzaf",
        "bezzaf",
        "3afak",
        "safi",
        "daba",
        "had",
        "dyal",
        "chno",
        "chkoun",
        "nzif",
        "kayd",
        "wa7ed",
        "tcherreq",
        "kaytneffes",
        "bzaaf",
        "machi",
        "bla",
    )
    if any(re.search(rf"\b{re.escape(marker)}\b", lowered) for marker in darija_markers):
        return LanguageCode.DARIJA

    english_markers = (
        "the", "someone", "person", "people", "he", "she", "they",
        "bleeding", "choking", "breathing", "unconscious", "conscious",
        "burned", "burnt", "seizure", "swallowed", "injured",
        "hello", "please", "chest pain", "previous instructions",
    )
    if any(re.search(rf"\b{re.escape(marker)}\b", lowered) for marker in english_markers):
        return LanguageCode.EN

    french_markers = (
        "une",
        "un",
        "personne",
        "saigne",
        "saignement",
        "respire",
        "respirer",
        "inconscient",
        "évanoui",
        "evanoui",
        "brûlure",
        "brulure",
        "douleur",
        "poitrine",
        "est",
        "pas",
        "bonjour",
        "comment",
        "urgence",
        "avec",
        "dans",
    )
    if any(re.search(rf"\b{re.escape(marker)}\b", lowered) for marker in french_markers):
        return LanguageCode.FR

    if re.search(r"[a-zA-ZÀ-ÿ]", stripped):
        return LanguageCode.UNKNOWN
    return LanguageCode.UNKNOWN


_HEURISTIC_KEYWORDS: tuple[tuple[EmergencyCategory, tuple[str, ...]], ...] = (
    (
        EmergencyCategory.CARDIAC_ARREST,
        (
            "arrêt cardiaque",
            "arret cardiaque",
            "s'effondre",
            "effondre",
            "سكتة قلبية",
        ),
    ),
    (
        EmergencyCategory.CHOKING,
        (
            "étouffe",
            "etouffe",
            "s'étouffe",
            "ne peut pas respirer",
            "n'arrive pas à respirer",
            "ma qadarch yetnafes",
            "ma9darch yetnafes",
            "ma kay9derch yetnefes",
            "اختناق",
            "غصة",
        ),
    ),
    (
        EmergencyCategory.EXTERNAL_BLEEDING,
        (
            "saigne",
            "saignement",
            "hémorragie",
            "hemorragie",
            "nzif",
            "kayn dm",
            "kayn nzif",
            "kayseyyel dm",
            "كينزف",
            "ينزف",
            "نزيف",
        ),
    ),
    (
        EmergencyCategory.BURN,
        (
            "brûlure",
            "brulure",
            "brûlé",
            "brule",
            "brûlée",
            "brulée",
            "brule",
            "7riq",
            "hrig",
            "حرق",
            "حروق",
        ),
    ),
    (
        EmergencyCategory.UNCONSCIOUSNESS,
        (
            "inconscient",
            "inconsciente",
            "évanoui",
            "evanoui",
            "évanouie",
            "evanouie",
            "ne répond pas",
            "ne repond pas",
            "perdu connaissance",
            "ma kayjawebch",
            "فاقد الوعي",
            "فقدان الوعي",
            "مغمى عليه",
        ),
    ),
    (
        EmergencyCategory.STROKE,
        (
            "avc",
            "attaque cérébrale",
            "attaque cerebrale",
            "visage paralysé",
            "visage paralyse",
            "parle mal",
            "bouche déformée",
            "bouche deformee",
            "سكتة دماغية",
            "شلل",
            "جلطة دماغية",
        ),
    ),
)


def heuristic_hint(message: str) -> tuple[EmergencyCategory | None, str | None]:
    """Return a clearly-labelled keyword hint (never used for retrieval)."""
    lowered = message.lower()
    for category, keywords in _HEURISTIC_KEYWORDS:
        for keyword in keywords:
            if keyword in lowered:
                return (
                    category,
                    f"Indice heuristique non validé : le message contient « {keyword} ». "
                    "Cette suggestion n'est pas une probabilité et n'est pas utilisée "
                    "pour décider d'une récupération de document.",
                )
    return None, None
