"""Build approved reference excerpts from the official first-aid PDFs.

The source PDFs live in ``docs/references``. The IFRC 2020 Arabic PDF stores
two printed pages per PDF page: the right half is the even printed page and
the left half is the odd printed page. Extraction yields deterministic
``REF-###`` chunks with page-level source attribution.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from app.config import DEFAULT_PDF_REFERENCES_DIR
from app.models.enums import DocumentStatus, EmergencyCategory, LanguageCode
from app.models.schemas import CorpusDocument, MAX_DOCUMENT_CONTENT_LENGTH

try:  # PDF extraction is only needed when (re)building the reference corpus.
    import fitz
except ImportError:  # pragma: no cover - exercised only without PyMuPDF
    fitz = None

logger = logging.getLogger(__name__)

MAX_CHUNK_CHARS = 1100
MIN_CHUNK_CHARS = 80
PAGE_TOP_MARGIN = 45.0
PAGE_BOTTOM_MARGIN = 52.0

_ARABIC_LIGATURE_RE = re.compile(r"ا([أإآا])ل")
_STANDALONE_LAM_ALEF_RE = re.compile(r"(?<![\u0600-\u06FF])((?:و|ف)?)ال(?=\s)")
_ARABIC_DIGITS_RE = re.compile(r"[٠-٩۰-۹]+")
_MIXED_DIACRITIC_ALEF_RE = re.compile(r"([\u064B-\u0652])\s+(?=ا)")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?؟])\s+")
_WHITESPACE_RE = re.compile(r"\s+")
_INVISIBLE_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")


@dataclass(frozen=True)
class SectionSpec:
    scenario: EmergencyCategory
    title: str
    pages: tuple[int, ...]
    split_before: str | None = None


@dataclass(frozen=True)
class TextChunk:
    content: str
    start: int
    end: int


@dataclass(frozen=True)
class SectionChunk:
    content: str
    start_page: int
    end_page: int


@dataclass(frozen=True)
class PdfSourceSpec:
    relative_path: str
    citation: str
    language: LanguageCode
    layout: str
    sections: tuple[SectionSpec, ...]
    page_margins: tuple[float, float] = (PAGE_TOP_MARGIN, PAGE_BOTTOM_MARGIN)


def _pages(start: int, end: int) -> tuple[int, ...]:
    return tuple(range(start, end + 1))


SOURCE_SPECS: tuple[PdfSourceSpec, ...] = (
    PdfSourceSpec(
        relative_path="ifrc/ifrc-first-aid-guidelines-2020-fr.pdf",
        citation="IFRC 2020 — Recommandations internationales de premiers secours (FR)",
        language=LanguageCode.FR,
        layout="single",
        sections=(
            SectionSpec(EmergencyCategory.UNCONSCIOUSNESS, "Inconscience", _pages(136, 142)),
            SectionSpec(
                EmergencyCategory.CARDIAC_ARREST,
                "Inconscient avec respiration anormale / RCP",
                _pages(143, 174),
            ),
            SectionSpec(EmergencyCategory.CHOKING, "Étouffement", _pages(181, 186)),
            SectionSpec(
                EmergencyCategory.EXTERNAL_BLEEDING,
                "Hémorragies et traumatismes",
                _pages(200, 215),
            ),
            SectionSpec(EmergencyCategory.BURN, "Brûlures", _pages(228, 238)),
            SectionSpec(
                EmergencyCategory.STROKE,
                "Accident vasculaire cérébral",
                _pages(292, 300),
                split_before="Étapes premiers secours",
            ),
        ),
    ),
    PdfSourceSpec(
        relative_path="ifrc/ifrc-first-aid-guidelines-2020-ar.pdf",
        citation="IFRC 2020 — التوصيات الدولية للإسعافات الأولية (AR)",
        language=LanguageCode.AR,
        layout="spread_rtl",
        sections=(
            SectionSpec(EmergencyCategory.UNCONSCIOUSNESS, "عدم الاستجابة", _pages(128, 133)),
            SectionSpec(
                EmergencyCategory.CARDIAC_ARREST,
                "عدم الاستجابة والتنفس غير الطبيعي / الإنعاش القلبي الرئوي",
                _pages(134, 163),
            ),
            SectionSpec(EmergencyCategory.CHOKING, "الاختناق", _pages(170, 174)),
            SectionSpec(
                EmergencyCategory.EXTERNAL_BLEEDING,
                "النزف الحاد والإصابات",
                _pages(187, 201),
            ),
            SectionSpec(EmergencyCategory.BURN, "الحروق", _pages(213, 222)),
            SectionSpec(EmergencyCategory.STROKE, "السكتة الدماغية", _pages(271, 278)),
        ),
    ),
    PdfSourceSpec(
        relative_path="morocco/dgpc-gestes-qui-sauvent-2026.pdf",
        citation="DGPC Maroc 2026 — Les gestes qui sauvent",
        language=LanguageCode.FR,
        layout="single",
        page_margins=(0.0, 0.0),
        sections=(
            SectionSpec(EmergencyCategory.EXTERNAL_BLEEDING, "Hémorragie", (3,)),
            SectionSpec(
                EmergencyCategory.CARDIAC_ARREST,
                "Victime inconsciente — réanimation cardio-pulmonaire",
                (4,),
            ),
            SectionSpec(EmergencyCategory.UNCONSCIOUSNESS, "Positions d'attente", (5,)),
            SectionSpec(EmergencyCategory.CARDIAC_ARREST, "Arrêt cardiaque", (6,)),
        ),
    ),
)


def clean_extracted_text(text: str) -> str:
    """Repair recurring extraction artefacts without rewriting the source."""
    cleaned = text.replace("\x07", " ").replace("\x0c", "\n")
    cleaned = _INVISIBLE_RE.sub("", cleaned)
    cleaned = cleaned.replace("\u0640", "")
    cleaned = _ARABIC_LIGATURE_RE.sub(lambda m: "ال" + m.group(1), cleaned)
    cleaned = _STANDALONE_LAM_ALEF_RE.sub(lambda m: m.group(1) + "لا", cleaned)
    # The PDF text layer stores Arabic-Indic numerals in visual (reversed) order.
    cleaned = _ARABIC_DIGITS_RE.sub(lambda m: m.group(0)[::-1], cleaned)
    cleaned = _MIXED_DIACRITIC_ALEF_RE.sub(r"\1", cleaned)
    cleaned = cleaned.replace("\r", "")
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r" *\n *", "\n", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _blocks_to_text(page: "fitz.Page", clip: "fitz.Rect", *, rtl: bool) -> str:
    blocks = page.get_text("blocks", clip=clip)
    items: list[tuple[float, float, str]] = []
    for block in blocks:
        text = clean_extracted_text(block[4])
        if text:
            items.append((float(block[1]), float(block[0]), text))
    items.sort(key=lambda item: (round(item[0] / 3), -item[1] if rtl else item[1]))
    return "\n\n".join(text for _, _, text in items)


def extract_logical_page(
    document: "fitz.Document", spec: PdfSourceSpec, printed_page: int
) -> str:
    top, bottom = spec.page_margins
    if spec.layout == "single":
        index = printed_page - 1
        if index < 0 or index >= document.page_count:
            raise ValueError(f"Page {printed_page} out of range for {spec.relative_path}")
        page = document[index]
        clip = fitz.Rect(0, top, page.rect.width, page.rect.height - bottom)
        return clean_extracted_text(page.get_text("text", clip=clip))

    if spec.layout == "spread_rtl":
        index = printed_page // 2
        if index < 0 or index >= document.page_count:
            raise ValueError(f"Page {printed_page} out of range for {spec.relative_path}")
        page = document[index]
        height = page.rect.height
        width = page.rect.width
        if width < height * 1.2:
            clip = fitz.Rect(0, top, width, height - bottom)
        elif printed_page % 2 == 0:
            clip = fitz.Rect(width / 2, top, width, height - bottom)
        else:
            clip = fitz.Rect(0, top, width / 2, height - bottom)
        return _blocks_to_text(page, clip, rtl=True)

    raise ValueError(f"Unknown PDF layout: {spec.layout}")


def _trim_span(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


def _sentence_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    start = 0
    for match in _SENTENCE_SPLIT_RE.finditer(text):
        sentence_start, sentence_end = _trim_span(text, start, match.start())
        if sentence_end > sentence_start:
            spans.append((sentence_start, sentence_end))
        start = match.end()
    sentence_start, sentence_end = _trim_span(text, start, len(text))
    if sentence_end > sentence_start:
        spans.append((sentence_start, sentence_end))
    return spans


def _word_spans(text: str, start: int, end: int) -> list[tuple[int, int]]:
    return [
        (start + match.start(), start + match.end())
        for match in re.finditer(r"\S+", text[start:end])
    ]


def _chunk_spans(
    text: str,
    spans: list[tuple[int, int]],
    *,
    max_chars: int,
    min_chars: int,
) -> list[TextChunk]:
    expanded: list[tuple[int, int]] = []
    for start, end in spans:
        if end - start <= max_chars:
            expanded.append((start, end))
            continue
        word_spans = _word_spans(text, start, end)
        current_start: int | None = None
        current_end: int | None = None
        for word_start, word_end in word_spans:
            if word_end - word_start > max_chars:
                if current_start is not None and current_end is not None:
                    expanded.append((current_start, current_end))
                    current_start = current_end = None
                for offset in range(word_start, word_end, max_chars):
                    expanded.append((offset, min(offset + max_chars, word_end)))
                continue
            if current_start is None:
                current_start, current_end = word_start, word_end
            elif word_end - current_start <= max_chars:
                current_end = word_end
            else:
                assert current_end is not None
                expanded.append((current_start, current_end))
                current_start, current_end = word_start, word_end
        if current_start is not None and current_end is not None:
            expanded.append((current_start, current_end))

    chunks: list[TextChunk] = []
    current_start: int | None = None
    current_end: int | None = None
    for start, end in expanded:
        if current_start is None:
            current_start, current_end = start, end
        elif end - current_start <= max_chars:
            current_end = end
        else:
            assert current_end is not None
            chunks.append(
                TextChunk(text[current_start:current_end].strip(), current_start, current_end)
            )
            current_start, current_end = start, end
    if current_start is not None and current_end is not None:
        chunks.append(
            TextChunk(text[current_start:current_end].strip(), current_start, current_end)
        )

    if len(chunks) >= 2 and len(chunks[-1].content) < min_chars:
        previous = chunks[-2]
        last = chunks[-1]
        if len(previous.content) + len(last.content) + 1 <= max_chars:
            chunks[-2] = TextChunk(
                f"{previous.content} {last.content}",
                previous.start,
                last.end,
            )
            chunks.pop()

    return [chunk for chunk in chunks if len(chunk.content) >= min_chars]


def chunk_text(
    text: str,
    *,
    max_chars: int = MAX_CHUNK_CHARS,
    min_chars: int = MIN_CHUNK_CHARS,
) -> list[str]:
    if max_chars > MAX_DOCUMENT_CONTENT_LENGTH:
        raise ValueError("max_chars cannot exceed MAX_DOCUMENT_CONTENT_LENGTH")
    if max_chars <= 0 or min_chars < 0:
        raise ValueError("invalid chunk sizes")

    normalized = _WHITESPACE_RE.sub(" ", text).strip()
    chunks = _chunk_spans(
        normalized,
        _sentence_spans(normalized),
        max_chars=max_chars,
        min_chars=min_chars,
    )
    return [chunk.content for chunk in chunks]


def _page_at(offset: int, page_spans: list[tuple[int, int, int]]) -> int:
    for start, end, page in page_spans:
        if start <= offset < end:
            return page
    return page_spans[-1][2]


def chunk_section_text(
    text: str,
    page_spans: list[tuple[int, int, int]],
    *,
    max_chars: int = MAX_CHUNK_CHARS,
    min_chars: int = MIN_CHUNK_CHARS,
) -> list[SectionChunk]:
    if not text.strip() or not page_spans:
        return []
    chunks = _chunk_spans(
        text,
        _sentence_spans(text),
        max_chars=max_chars,
        min_chars=min_chars,
    )
    return [
        SectionChunk(
            content=chunk.content,
            start_page=_page_at(chunk.start, page_spans),
            end_page=_page_at(max(chunk.start, chunk.end - 1), page_spans),
        )
        for chunk in chunks
    ]


def _split_section_segments(
    text: str,
    page_spans: list[tuple[int, int, int]],
    split_before: str | None,
) -> list[tuple[str, list[tuple[int, int, int]]]]:
    if not split_before:
        return [(text, page_spans)]
    index = text.find(split_before)
    if index <= 0:
        return [(text, page_spans)]
    segments: list[tuple[str, list[tuple[int, int, int]]]] = []
    for start, end in ((0, index), (index, len(text))):
        clipped = [
            (max(span_start, start) - start, min(span_end, end) - start, page)
            for span_start, span_end, page in page_spans
            if min(span_end, end) > max(span_start, start)
        ]
        if clipped:
            segments.append((text[start:end], clipped))
    return segments


def _combine_section_pages(
    document: "fitz.Document", spec: PdfSourceSpec, section: SectionSpec
) -> tuple[str, list[tuple[int, int, int]]]:
    combined = ""
    page_spans: list[tuple[int, int, int]] = []
    for page_number in section.pages:
        try:
            text = extract_logical_page(document, spec, page_number)
        except Exception as exc:
            logger.warning(
                "could not extract %s p.%s: %s",
                spec.relative_path,
                page_number,
                exc,
            )
            continue
        text = _WHITESPACE_RE.sub(" ", text).strip()
        if not text:
            continue
        if combined:
            combined += " "
        start = len(combined)
        combined += text
        page_spans.append((start, len(combined), page_number))
    return combined, page_spans


def build_reference_documents(
    pdf_root: Path | None = None,
    *,
    version: str = "1.0",
) -> list[CorpusDocument]:
    if fitz is None:  # pragma: no cover
        raise RuntimeError(
            "PyMuPDF is required to build the reference corpus. Install it with "
            "'pip install pymupdf'."
        )
    root = Path(pdf_root or DEFAULT_PDF_REFERENCES_DIR).expanduser().resolve()
    documents: list[CorpusDocument] = []
    next_number = 1

    for spec in SOURCE_SPECS:
        pdf_path = root / spec.relative_path
        if not pdf_path.exists():
            logger.warning("reference PDF missing, skipping: %s", pdf_path)
            continue
        with fitz.open(pdf_path) as pdf:
            for section in spec.sections:
                combined, page_spans = _combine_section_pages(pdf, spec, section)
                segments = _split_section_segments(
                    combined, page_spans, section.split_before
                )
                for segment_text, segment_spans in segments:
                    for chunk in chunk_section_text(segment_text, segment_spans):
                        content = chunk.content.strip()
                        if not content:
                            continue
                        if chunk.start_page == chunk.end_page:
                            page_label = f"p. {chunk.start_page}"
                        else:
                            page_label = f"p. {chunk.start_page}–{chunk.end_page}"
                        source = f"{spec.citation} — {section.title}, {page_label}"
                        if len(source) > 200:
                            source = source[:197].rstrip() + "..."
                        documents.append(
                            CorpusDocument(
                                document_id=f"REF-{next_number:03d}",
                                scenario=section.scenario,
                                language=spec.language,
                                version=version,
                                status=DocumentStatus.APPROVED_REFERENCE,
                                source=source,
                                content=content,
                            )
                        )
                        next_number += 1
    return documents
