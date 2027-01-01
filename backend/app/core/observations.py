"""Conservative validation of explicitly reported status phrases.

The model may confuse consciousness and breathing fields. For a small
allowlist of unambiguous French assertions, validate the label and recover
the actual words from the current message, not a medical inference.
"""
from __future__ import annotations

import re
import unicodedata

from app.models.enums import EmergencyCategory, LanguageCode, ObservationField, ObservationStatus
from app.models.schemas import MAX_OBSERVATIONS, NLPClassification, Observation

CONSCIOUSNESS = ObservationField.CONSCIOUSNESS_STATUS
BREATHING = ObservationField.BREATHING_STATUS
VITAL_FIELDS = {CONSCIOUSNESS, BREATHING}

# Full clauses only. Never infer a breathing status from consciousness or vice versa.
_SUBJECT = r"(?:(?:la personne|le patient|la patiente|l'homme|la femme|il|elle)\s+)?"
_CONSCIOUSNESS = re.compile(
    _SUBJECT + r"(?P<value>(?:est\s+)?(?:conscient[e]?|inconscient[e]?|"
    r"pas conscient[e]?)|n'est pas conscient[e]?|"
    r"(?:me\s+)?repond(?:\s+(?:normalement|a la voix|quand je lui parle))?|"
    r"ne\s+(?:me\s+)?repond\s+(?:pas|plus))"
)
_BREATHING = re.compile(
    _SUBJECT + r"(?P<value>respire(?:\s+(?:normalement|anormalement|avec difficulte))?|"
    r"ne respire (?:pas|plus)(?: normalement)?|"
    r"respiration (?:normale|anormale|absente))"
)
_UNCERTAIN = re.compile(
    r"\b(?:si|peut-etre|semble|semblait|je pense|je crois|je ne sais pas|"
    r"j'ignore|pas sur|pas sure|avant|auparavant|initialement|puis|ensuite|"
    r"mais|pourrait|aurait|serait|respirerait)\b"
)


def _fold(text: str) -> str:
    # Accent removal preserves character positions for normal French input.
    return "".join(
        c for c in unicodedata.normalize("NFD", text.lower().replace("’", "'"))
        if not unicodedata.combining(c)
    )


def _match_status(value: str):
    normalized = _fold(value.strip().strip(".,;!"))
    for field, pattern in ((CONSCIOUSNESS, _CONSCIOUSNESS), (BREATHING, _BREATHING)):
        match = pattern.fullmatch(normalized)
        if match:
            return field, match
    return None


def _explicit_french_statuses(message: str) -> dict[ObservationField, str]:
    """Recognise complete factual clauses, not questions or uncertainty."""
    if "?" in message or _UNCERTAIN.search(_fold(message)):
        return {}
    found: dict[ObservationField, str] = {}
    ambiguous: set[ObservationField] = set()
    for part in re.split(r"[,;.!\n]|\s+et\s+", message, flags=re.IGNORECASE):
        clause = re.sub(r"^\s*(?:oui|non)\s+", "", part, flags=re.IGNORECASE).strip()
        matched = _match_status(clause)
        if not matched:
            continue
        field, match = matched
        start, end = match.span("value")
        literal = clause[start:end]
        # Preserve the actual content, dropping only the optional copula.
        if literal.lower().startswith("est "):
            literal = literal[4:]
        previous = found.get(field)
        if previous and _fold(previous) != _fold(literal):
            # "consciente, répond à la voix" gives two compatible observations.
            # Keep the first literal; do not choose between conflicting statuses.
            def negative(text: str) -> bool:
                return bool(re.search(r"\b(?:inconscient[e]?|pas|plus|anormalement|anormale|absente|difficulte)\b", _fold(text)))
            if negative(previous) != negative(literal):
                ambiguous.add(field)
        else:
            found[field] = literal
    return {field: value for field, value in found.items() if field not in ambiguous}


def validate_reported_statuses(
    classification: NLPClassification, message: str
) -> NLPClassification:
    if classification.language is not LanguageCode.FR:
        return classification

    # Discard the unambiguously wrong field, even if no correction can be made.
    observations = []
    for observation in classification.observations:
        if observation.status is ObservationStatus.KNOWN and observation.field in VITAL_FIELDS:
            mapped = _match_status(observation.value)
            if mapped and mapped[0] is not observation.field:
                continue
        observations.append(observation)

    # The category and confidence still come only from the validated model.
    if (classification.category is not EmergencyCategory.UNKNOWN
            and not classification.uncertainty
            and not classification.clarification_required):
        for field, value in _explicit_french_statuses(message).items():
            existing = next((o for o in observations if o.field is field
                             and o.status is ObservationStatus.KNOWN), None)
            if existing and _fold(existing.value) == _fold(value):
                continue
            observations = [o for o in observations if o.field is not field]
            if len(observations) < MAX_OBSERVATIONS:
                observations.append(Observation(field=field, value=value, status=ObservationStatus.KNOWN))

    return classification.model_copy(update={"observations": observations})
