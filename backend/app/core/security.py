"""Input safety helpers.

The LLM is a pure interpreter. User messages can never alter application
policy: instructions are stripped only from the prompt envelope (the message
is passed as JSON-encoded, untrusted data) and known injection patterns force
a deterministic safe fallback.
"""

from __future__ import annotations

import json
import re
import unicodedata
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
        "machi",
        "bla",
    )
    if any(re.search(rf"\b{re.escape(marker)}\b", lowered) for marker in darija_markers):
        return LanguageCode.DARIJA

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


_CARDIAC_UNRESPONSIVE_MARKERS = (
    "ne repond pas",
    "ne reagit pas",
    "inconscient",
    "inconsciente",
    "effondre",
    "evanoui",
    "evanouie",
    "perdu connaissance",
    "perte de connaissance",
    "لا يستجيب",
    "لا تستجيب",
    "فاقد الوعي",
    "فقد الوعي",
    "فقدت الوعي",
    "غير واعي",
    "مغشي عليه",
    "انهار",
    "منهار",
    "ma kayjawebch",
    "ma jawebch",
    "maghchi 3lih",
)
_CARDIAC_BREATHING_MARKERS = (
    "ne respire pas",
    "ne respire plus",
    "respiration anormale",
    "respiration agonique",
    "respire mal",
    "gaspe",
    "halete",
    "aucune respiration",
    "pas de respiration",
    "لا يتنفس",
    "لا تتنفس",
    "تنفس غير طبيعي",
    "يتنفس بشكل غير طبيعي",
    "تتنفس بشكل غير طبيعي",
    "انقطاع النفس",
    "توقف التنفس",
    "ma kaytnafesch",
    "ma kaytenefesch",
    "ma kaytnfesch",
)


def _normalize_for_markers(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.casefold())
    without_marks = "".join(
        character
        for character in normalized
        if not unicodedata.combining(character)
    )
    return re.sub(r"\s+", " ", without_marks).strip()


def has_explicit_cardiac_arrest_indicators(message: str) -> bool:
    normalized = _normalize_for_markers(message)
    unresponsive = any(
        marker in normalized for marker in _CARDIAC_UNRESPONSIVE_MARKERS
    )
    abnormal_breathing = any(
        marker in normalized for marker in _CARDIAC_BREATHING_MARKERS
    )
    return unresponsive and abnormal_breathing


_HEURISTIC_KEYWORDS: tuple[tuple[EmergencyCategory, tuple[str, ...]], ...] = (
    (
        EmergencyCategory.CARDIAC_ARREST,
        (
            "crise cardiaque",
            "arrêt cardiaque",
            "arret cardiaque",
            "douleur thoracique",
            "douleur poitrine",
            "s'effondre",
            "effondre",
            "ألم في الصدر",
            "سكتة قلبية",
            "نوبة قلبية",
            "qalb",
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
            "respire pas",
            "ma qadarch yetnafes",
            "ma9darch yetnafes",
            "ma kay9derch yetnefes",
            "اختناق",
            "يتنفس",
            "غصة",
        ),
    ),
    (
        EmergencyCategory.EXTERNAL_BLEEDING,
        (
            "saigne",
            "saignement",
            "sang",
            "hémorragie",
            "hemorragie",
            "nzif",
            "kayn dm",
            "ينزف",
            "نزيف",
            "دم",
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
