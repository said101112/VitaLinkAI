"""Non-binding multilingual vocabulary evidence for the local classifier.

Rules recognise reported wording, not medical diagnoses. They never select
a document or replace an LLM result with a category. Conflicting evidence is
left to clarification rather than forcing a scenario.
"""
from __future__ import annotations

import re
import unicodedata

from app.models.enums import EmergencyCategory as Category


def _normalize(text: str) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))
    return text.translate(str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "’": "'"}))


def _has(text: str, pattern: str) -> bool:
    return re.search(pattern, text) is not None


def scenario_evidence(message: str) -> tuple[Category, ...]:
    """Return distinct lexical candidates; ambiguous combinations stay ambiguous."""
    t = _normalize(message)
    matches: list[Category] = []
    no_response = _has(t, r"\b(?:inconscient[e]?|ne repond (?:pas|plus)|sans reaction|perdu connaissance|"
                       r"ma kayjawebch|ma kayjawbch|mghma 3lih|فاقد الوعي|فاقد للوعي|فقد الوعي|(?:و)?لا يستجيب|مغمي عليه|مغمى عليه|ما كيجاوبش)\b")
    no_breathing = _has(t, r"\b(?:ne respire (?:pas|plus)|sans respiration|"
                        r"ma kaytneffesch|ma kaytnaffasch|ma kaytnefesch|(?:و)?لا يتنفس|ما كيتنفسش)\b")
    breathing = _has(t, r"\b(?:respire normalement|respire encore|respiration normale|"
                     r"kaytneffes 3adi|kaytnaffes 3adi|kaytneffes mzyan|يتنفس بشكل طبيعي|يتنفس طبيعيا|كيتنفس مزيان)\b")
    explicit_unconscious = _has(t, r"\b(?:inconscient[e]?|evanoui[e]?|perdu connaissance|"
                                r"mghma 3lih|فاقد الوعي|فاقد للوعي|فقد الوعي|مغمي عليه|مغمى عليه)\b")
    if no_response and no_breathing:
        matches.append(Category.CARDIAC_ARREST)
    if _has(t, r"\b(?:etouff\w*|fausse route|tch[ei]rr?e[q9]\w*|tcherreg\w*|"
              r"اختن[قك]\w*|اختناق|غصة|شرق)\b"):
        matches.append(Category.CHOKING)
    if _has(t, r"\b(?:saign\w*|hemorragi\w*|nzif|nazif|kayn (?:dm|dem)|"
              r"kayseyyel (?:dm|dem)|(?:ي|ت|كي|كت)نزف\w*|نزيف)\b"):
        matches.append(Category.EXTERNAL_BLEEDING)
    if _has(t, r"\b(?:brul\w+|t7r[ae][9qg]\w*|t7ri[9q]\w*|7r[ia][9qg]\w*|"
              r"hrig|(?:ب|ال|بال)?(?:حرق|حروق)\w*|احترق\w*|تحرق\w*)\b"):
        matches.append(Category.BURN)

    sudden = _has(t, r"\b(?:soudain\w*|brusquement|d'un coup|fje[2a]+|faj2a|fajaa|"
                  r"فجاة|فجائي\w*|بغتة)\b")
    speech = _has(t, r"\b(?:parl\w*|parole|langage|lhedra|lhadra|"
                  r"الكلام|كلام|النطق|نطق|الهضرة)\b")
    weakness = _has(t, r"\b(?:faibl\w*|paralys\w*|d3f\w*|da3f\w*|"
                    r"ضعف\w*|ضعيف\w*|شلل|مشلول\w*)\b")
    if _has(t, r"\b(?:avc|attaque cerebrale|سكتة دماغية|جلطة دماغية)\b") or (sudden and speech and weakness):
        matches.append(Category.STROKE)
    if _has(t, r"\b(?:convulsion\w*|crise convulsive|epilep\w*|"
              r"(?:kay|kat|ki|t)?t?ch[eena]+n+j\w*|tchenjoujat|"
              r"تشنج\w*|بتشنج\w*|يتشنج\w*|كيتشنج\w*)\b"):
        matches.append(Category.SEIZURE)

    trauma = _has(t, r"\b(?:chute|tombe\w*|trauma\w*|ta7|ti7|ta7a|ti7a|"
                  r"سقط\w*|سقوط|طاح\w*)\b")
    deformity = _has(t, r"\b(?:deform\w*|m3[eaou]+w[jg]\w*|m3wej\w*|"
                     r"معوج\w*|مشوه\w*|تشوه\w*)\b")
    if _has(t, r"\b(?:fractur\w*|(?:os|bras|jambe|poignet) casse[e]?|"
              r"tkser\w*|mksor\w*|كسر\w*|مكسور\w*)\b") or (trauma and deformity):
        matches.append(Category.FRACTURE)

    ingestion = _has(t, r"\b(?:aval\w*|ing[eé]r\w*|bu|boire|chreb\w*|chrab\w*|"
                     r"ابتلع\w*|شرب\w*|بلع\w*)\b")
    toxic = _has(t, r"\b(?:nettoyage|menager\w*|javel|toxique\w*|poison|tn[9q]iy[a]+|"
                  r"تنظيف|منظف\w*|سام\w*|سم\w*)\b")
    if _has(t, r"\b(?:empoisonn\w*|intoxication|tasmom|tasamom|تسمم\w*)\b") or (ingestion and toxic):
        matches.append(Category.POISONING)

    chest = _has(t, r"\b(?:poitrine|thorax|thoracique|sder|sadr|ssder|صدر\w*|الصدر)\b")
    pain = _has(t, r"\b(?:douleur\w*|mal|wje3\w*|wja3\w*|wjae\w*|"
                r"وجع\w*|الم\w*|بالصدر)\b")
    if chest and pain:
        matches.append(Category.CHEST_PAIN)

    # Non-response can accompany other explicit scenarios. Distinguish it from
    # an arrest only on reported breathing evidence, not merely absence of speech.
    if not matches and (explicit_unconscious or (no_response and breathing)) and not no_breathing:
        matches.append(Category.UNCONSCIOUSNESS)

    return tuple(dict.fromkeys(matches))


def unique_scenario_hint(message: str) -> Category | None:
    # Avoid turning mentions, denials, or explicitly uncertain reports into
    # a strong candidate (normal negated vital signs are handled above).
    text = _normalize(message)
    if _has(text, r"\b(?:pas de|aucun[e]?|je ne sais pas|peut-etre|"
                  r"machi|ma kaynch|لا يوجد|ليس|ربما|لا اعرف|ما كاينش)\b"):
        return None
    matches = scenario_evidence(message)
    return matches[0] if len(matches) == 1 else None
