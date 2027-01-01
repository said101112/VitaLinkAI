"""Local Presidio pattern recognizers. No NLP model downloads."""

from functools import lru_cache


@lru_cache(maxsize=1)
def _recognizer():
    from presidio_analyzer import Pattern, PatternRecognizer

    return PatternRecognizer(
        supported_entity="CONTACT",
        patterns=[
            Pattern(name="mail", regex=r"[\w.+-]+@[\w.-]+\.\w{2,}", score=0.95),
            Pattern(
                name="ma_phone",
                regex=r"(?<!\d)(?:\+212|00212|0)[567](?:[ .-]?\d){8}(?!\d)",
                score=0.95,
            ),
            Pattern(
                name="coordinates",
                regex=r"-?\d{1,2}\.\d{4,}\s*,\s*-?\d{1,3}\.\d{4,}",
                score=0.95,
            ),
        ],
    )


def redact(text: str) -> str:
    matches = _recognizer().analyze(text=text, entities=["CONTACT"])
    for hit in sorted(matches, key=lambda h: h.start, reverse=True):
        text = text[: hit.start] + "[CONTACT]" + text[hit.end :]
    return text
