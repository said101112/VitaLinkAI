"""Qdrant collection management and strictly filtered retrieval."""

from __future__ import annotations

import logging
import re
import unicodedata
import uuid
from typing import Any

from qdrant_client import QdrantClient, models

from app.config import Settings
from app.models.enums import DocumentStatus, EmergencyCategory, LanguageCode
from app.models.schemas import CorpusDocument, RetrievalResult

logger = logging.getLogger(__name__)

POINT_NAMESPACE = uuid.UUID("7c9d8f9e-3b6b-4f2b-9f31-2c5d0a7e7b10")
PAYLOAD_INDEXES = ("document_id", "scenario", "language", "version", "status")
APPROVED_STATUSES = (
    DocumentStatus.APPROVED_DEMO,
    DocumentStatus.APPROVED_REFERENCE,
)

_TOKEN_RE = re.compile(r"[a-z0-9\u0600-\u06FF]+")
_STOPWORDS = frozenset(
    {
        "a",
        "ai",
        "au",
        "aux",
        "avec",
        "ce",
        "cet",
        "cette",
        "dans",
        "de",
        "des",
        "du",
        "elle",
        "en",
        "est",
        "et",
        "il",
        "je",
        "j",
        "la",
        "le",
        "les",
        "ma",
        "mais",
        "mes",
        "mon",
        "ne",
        "ou",
        "par",
        "pas",
        "personne",
        "plus",
        "pour",
        "que",
        "qui",
        "sa",
        "se",
        "ses",
        "son",
        "sur",
        "un",
        "une",
        "apres",
        "après",
        "في",
        "من",
        "على",
        "هو",
        "هي",
        "هذا",
        "هذه",
        "مع",
        "و",
        "أو",
        "لا",
        "ما",
        "أن",
        "ان",
    }
)
_BODY_REGION_TERMS: dict[str, frozenset[str]] = {
    "limb": frozenset(
        {
            "main",
            "mains",
            "paume",
            "paumes",
            "doigt",
            "doigts",
            "poignet",
            "poignets",
            "bras",
            "avant",
            "coude",
            "coudes",
            "jambe",
            "jambes",
            "cuisse",
            "cuisses",
            "genou",
            "genoux",
            "mollet",
            "mollets",
            "pied",
            "pieds",
            "orteil",
            "orteils",
            "cheville",
            "chevilles",
            "يد",
            "يدين",
            "كف",
            "كفين",
            "ذراع",
            "ذراعين",
            "ساق",
            "ساقين",
            "رجل",
            "رجلين",
            "قدم",
            "قدمين",
            "اصبع",
            "اصابع",
            "معصم",
            "كوع",
            "كتف",
            "كتفين",
        }
    ),
    "torso": frozenset(
        {
            "thorax",
            "poitrine",
            "pectoral",
            "pectoraux",
            "cote",
            "cotes",
            "abdomen",
            "abdominal",
            "ventre",
            "dos",
            "flanc",
            "flancs",
            "صدر",
            "بطن",
            "ظهر",
            "جذع",
        }
    ),
    "head": frozenset(
        {
            "tete",
            "crane",
            "visage",
            "face",
            "figure",
            "front",
            "oeil",
            "yeux",
            "oreille",
            "oreilles",
            "nez",
            "bouche",
            "levre",
            "levres",
            "langue",
            "cou",
            "gorge",
            "راس",
            "وجه",
            "عين",
            "عينين",
            "اذن",
            "انف",
            "فم",
            "شفاه",
            "لسان",
            "رقبة",
            "حلق",
        }
    ),
}
_EDUCATIONAL_MARKERS = frozenset(
    {
        "participants",
        "formateurs",
        "etude",
        "etudes",
        "recherche",
        "recherches",
        "cohorte",
        "cohortes",
        "essai",
        "essais",
        "preuve",
        "preuves",
        "apprenants",
        "resultats",
        "donnees",
        "revue",
        "simulation",
        "simulations",
        "evaluation",
        "evaluations",
        "statistique",
        "pourcentage",
        "المتعلمين",
        "المتعلمون",
        "المعلمين",
        "المشاركين",
        "المشاركون",
        "الدراسة",
        "البحث",
        "السيناريوهات",
        "الادوار",
    }
)
_ACTION_TERMS = frozenset(
    {
        "appliquer",
        "appliquez",
        "appelez",
        "appeler",
        "acceder",
        "accedez",
        "demandez",
        "aidez",
        "aider",
        "refroidir",
        "refroidissez",
        "couvrir",
        "couvrez",
        "allonger",
        "allongez",
        "placer",
        "placez",
        "utiliser",
        "utilisez",
        "contacter",
        "contactez",
        "surveiller",
        "surveillez",
        "pratiquer",
        "pratiquez",
        "stoppez",
        "appuyer",
        "alerter",
        "retirez",
        "retirer",
        "envisager",
        "envisagez",
        "continuer",
        "continuez",
        "commencer",
        "commencez",
        "maintenir",
        "maintenez",
    }
)
_STEP_SECTION_PHRASES = (
    "etapes premiers secours",
    "خطوات الاسعافات الاولية",
)
_RECOVERY_MARKERS = frozenset({"recuperation"})
_ADULT_QUERY_TERMS = frozenset(
    {
        "homme",
        "femme",
        "adulte",
        "adultes",
        "adolescent",
        "adolescents",
        "monsieur",
        "madame",
        "رجل",
        "امراة",
        "بالغ",
        "بالغين",
    }
)
_PEDIATRIC_DOC_TERMS = frozenset(
    {
        "bebe",
        "bebes",
        "enfant",
        "enfants",
        "nourrisson",
        "nourrissons",
        "طفل",
        "طفلة",
        "اطفال",
        "رضيع",
        "رضيعة",
    }
)
_ADULT_DOC_TERMS = frozenset(
    {
        "adulte",
        "adultes",
        "adolescent",
        "adolescents",
        "homme",
        "femme",
        "monsieur",
        "madame",
        "بالغ",
        "بالغين",
        "رجل",
        "امراة",
    }
)
_PRIMARY_ACTION_PHRASES: dict[EmergencyCategory, tuple[str, ...]] = {
    EmergencyCategory.EXTERNAL_BLEEDING: ("pression directe", "الضغط المباشر"),
    EmergencyCategory.BURN: ("refroidissez la brulure",),
    EmergencyCategory.CHOKING: ("claques dans le dos", "compressions abdominales"),
    EmergencyCategory.CARDIAC_ARREST: (
        "compressions thoraciques",
        "reanimation cardio-pulmonaire",
    ),
    EmergencyCategory.UNCONSCIOUSNESS: ("position laterale de securite",),
    EmergencyCategory.STROKE: (
        "accedez immediatement aux smu",
        "الاتصال بالخدمات الطبية الطارئة على الفور",
    ),
}
_CATEGORY_ANCHORS: dict[EmergencyCategory, tuple[str, ...]] = {
    EmergencyCategory.EXTERNAL_BLEEDING: (
        "pression directe",
        "compression",
        "hemorragie",
        "saignement",
        "garrot",
        "plaie",
        "secours",
        "الضغط المباشر",
        "الضغط على الجرح",
        "النزف",
        "الاسعافات",
    ),
    EmergencyCategory.BURN: (
        "brulure",
        "refroidir",
        "refroidissez la brulure",
        "eau courante",
        "pansement",
        "secours",
    ),
    EmergencyCategory.CHOKING: (
        "etouffement",
        "toux",
        "claques",
        "compressions",
        "secours",
    ),
    EmergencyCategory.CARDIAC_ARREST: (
        "rcp",
        "reanimation",
        "compressions",
        "respiration",
        "secours",
    ),
    EmergencyCategory.UNCONSCIOUSNESS: (
        "inconscient",
        "voies aeriennes",
        "position laterale",
        "respiration",
        "secours",
    ),
    EmergencyCategory.STROKE: (
        "avc",
        "visage",
        "bras",
        "parole",
        "secours",
    ),
}


class QdrantUnavailableError(RuntimeError):
    """Qdrant could not be reached or answered unexpectedly."""


def _normalize_for_matching(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text.casefold())
    without_marks = "".join(
        character
        for character in normalized
        if not unicodedata.combining(character)
    )
    return re.sub(r"\s+", " ", without_marks).strip()


def _tokens(text: str) -> set[str]:
    return set(_TOKEN_RE.findall(_normalize_for_matching(text)))


def _body_terms(tokens: set[str]) -> set[str]:
    return {
        term
        for region_terms in _BODY_REGION_TERMS.values()
        for term in region_terms
        if term in tokens
    }


def _body_regions(tokens: set[str]) -> set[str]:
    return {
        region
        for region, region_terms in _BODY_REGION_TERMS.items()
        if tokens & region_terms
    }


def _has_step_section(text: str) -> bool:
    for phrase in _STEP_SECTION_PHRASES:
        index = text.find(phrase)
        if index < 0:
            continue
        tail = text[index + len(phrase) :].strip()
        if len(tail) >= 40 and re.search(r"\d", tail):
            return True
    return False


def _rerank_results(
    results: list[RetrievalResult], query_text: str | None
) -> list[RetrievalResult]:
    if not query_text or not results:
        return results

    query_tokens = _tokens(query_text)
    query_body_terms = _body_terms(query_tokens)
    query_body_regions = _body_regions(query_tokens)
    query_content_tokens = {
        token
        for token in query_tokens
        if token not in _STOPWORDS and len(token) > 2
    }

    ranked: list[tuple[float, int, RetrievalResult]] = []
    for index, result in enumerate(results):
        document = result.document
        document_text = _normalize_for_matching(
            f"{document.content} {document.source}"
        )
        document_tokens = _tokens(document_text)
        document_body_terms = _body_terms(document_tokens)
        document_body_regions = _body_regions(document_tokens)

        adjustment = 0.0
        if query_body_terms and document_body_terms:
            if query_body_terms & document_body_terms:
                adjustment += 0.08
            else:
                matching_regions = query_body_regions & document_body_regions
                other_regions = document_body_regions - query_body_regions
                if matching_regions and not other_regions:
                    adjustment += 0.07
                elif matching_regions:
                    adjustment -= 0.06
                else:
                    adjustment -= 0.10

        anchor_hits = sum(
            1
            for anchor in _CATEGORY_ANCHORS.get(document.scenario, ())
            if anchor in document_text
        )
        adjustment += min(0.12, 0.04 * anchor_hits)

        primary_hits = sum(
            1
            for phrase in _PRIMARY_ACTION_PHRASES.get(document.scenario, ())
            if phrase in document_text
        )
        adjustment += min(0.20, 0.15 * primary_hits)

        if _has_step_section(document_text):
            adjustment += 0.25
        elif document_tokens & _RECOVERY_MARKERS:
            adjustment -= 0.10

        if (
            query_tokens & _ADULT_QUERY_TERMS
            and document_tokens & _PEDIATRIC_DOC_TERMS
            and not document_tokens & _ADULT_DOC_TERMS
        ):
            adjustment -= 0.20

        educational_hits = len(document_tokens & _EDUCATIONAL_MARKERS)
        adjustment -= min(0.18, 0.06 * educational_hits)
        action_hits = len(document_tokens & _ACTION_TERMS)
        adjustment += min(0.15, 0.03 * action_hits)

        if query_content_tokens:
            overlap = len(query_content_tokens & document_tokens) / len(
                query_content_tokens
            )
            adjustment += 0.15 * overlap

        ranked.append((result.score + adjustment, index, result))

    ranked.sort(key=lambda item: (item[0], -item[1]), reverse=True)
    return [result for _, _, result in ranked]


class QdrantService:
    def __init__(self, settings: Settings, client: QdrantClient | None = None) -> None:
        self._settings = settings
        self._client = client or QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key,
            timeout=settings.qdrant_timeout_seconds,
        )

    @property
    def client(self) -> QdrantClient:
        return self._client

    @property
    def collection_name(self) -> str:
        return self._settings.qdrant_collection

    @staticmethod
    def point_id(document_id: str) -> str:
        return str(uuid.uuid5(POINT_NAMESPACE, document_id))

    def check_health(self) -> bool:
        try:
            self._client.get_collections()
            return True
        except Exception as exc:
            logger.debug("qdrant health check failed: %s", type(exc).__name__)
            return False

    def collection_exists(self) -> bool:
        try:
            return bool(self._client.collection_exists(self.collection_name))
        except Exception as exc:
            raise QdrantUnavailableError("Qdrant is unavailable") from exc

    def ensure_collection(self, vector_size: int, recreate: bool = False) -> str:
        if vector_size <= 0:
            raise ValueError("vector_size must be positive")
        try:
            if recreate and self.collection_exists():
                logger.warning("recreating Qdrant collection %s", self.collection_name)
                self._client.delete_collection(self.collection_name)
            if not self.collection_exists():
                logger.info(
                    "creating Qdrant collection=%s vector_size=%s",
                    self.collection_name,
                    vector_size,
                )
                self._client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config=models.VectorParams(
                        size=vector_size, distance=models.Distance.COSINE
                    ),
                )
            existing = self._client.get_collection(self.collection_name)
            actual_size = _extract_vector_size(existing)
            if actual_size is not None and actual_size != vector_size:
                raise QdrantUnavailableError(
                    f"Collection {self.collection_name!r} uses vector size "
                    f"{actual_size}, but the embedding provider produces "
                    f"{vector_size}. Recreate and re-ingest the collection."
                )
            for field_name in PAYLOAD_INDEXES:
                self._create_payload_index(field_name)
            return self.collection_name
        except QdrantUnavailableError:
            raise
        except Exception as exc:
            raise QdrantUnavailableError(f"Could not initialize Qdrant: {exc}") from exc

    def _create_payload_index(self, field_name: str) -> None:
        try:
            self._client.create_payload_index(
                collection_name=self.collection_name,
                field_name=field_name,
                field_schema=models.PayloadSchemaType.KEYWORD,
            )
        except Exception as exc:
            message = str(exc).lower()
            if "already exists" in message or "exists" in message:
                return
            logger.debug("payload index %s not created: %s", field_name, exc)

    def upsert_documents(
        self, documents: list[CorpusDocument], vectors: list[list[float]]
    ) -> int:
        if not documents:
            return 0
        if len(documents) != len(vectors):
            raise ValueError("documents and vectors must have the same length")
        points = [
            models.PointStruct(
                id=self.point_id(document.document_id),
                vector=vector,
                payload=document.model_dump(mode="json"),
            )
            for document, vector in zip(documents, vectors)
        ]
        try:
            self._client.upsert(
                collection_name=self.collection_name,
                points=points,
                wait=True,
            )
        except Exception as exc:
            raise QdrantUnavailableError(f"Qdrant upsert failed: {exc}") from exc
        return len(points)

    def find_existing_document_ids(self, document_ids: list[str]) -> set[str]:
        if not document_ids:
            return set()
        try:
            existing: set[str] = set()
            offset: Any = None
            while True:
                points, offset = self._client.scroll(
                    collection_name=self.collection_name,
                    limit=256,
                    offset=offset,
                    with_payload=["document_id"],
                    with_vectors=False,
                )
                for point in points:
                    payload = point.payload or {}
                    document_id = payload.get("document_id")
                    if document_id:
                        existing.add(str(document_id))
                if offset is None:
                    break
            return existing.intersection(document_ids)
        except Exception as exc:
            raise QdrantUnavailableError(f"Qdrant scroll failed: {exc}") from exc

    def search(
        self,
        query_vector: list[float],
        scenario: EmergencyCategory,
        language: LanguageCode,
        version: str,
        limit: int | None = None,
        score_threshold: float | None = None,
        query_text: str | None = None,
    ) -> list[RetrievalResult]:
        """Search with mandatory scenario/language/version/approval filters.

        The category selected by the deterministic layer is never expanded.
        When approved official-reference excerpts exist for the requested
        scope, they take precedence over synthetic demonstration documents;
        the demo corpus remains the fallback (for example for Darija).

        When ``query_text`` is provided, candidates are reranked with a
        deterministic lexical/body-region pass. This compensates for the
        intentionally simple hash embeddings without changing the approved
        filters or the stored vector score.
        """
        if scenario is EmergencyCategory.UNKNOWN or language is LanguageCode.UNKNOWN:
            return []

        query_filter = models.Filter(
            must=[
                models.FieldCondition(
                    key="scenario", match=models.MatchValue(value=scenario.value)
                ),
                models.FieldCondition(
                    key="language", match=models.MatchValue(value=language.value)
                ),
                models.FieldCondition(
                    key="version", match=models.MatchValue(value=version)
                ),
                models.FieldCondition(
                    key="status",
                    match=models.MatchAny(
                        any=[status.value for status in APPROVED_STATUSES]
                    ),
                ),
            ]
        )
        search_limit = limit or self._settings.retrieval_limit
        candidate_limit = max(search_limit * 20, 60)
        threshold = (
            score_threshold
            if score_threshold is not None
            else self._settings.retrieval_score_threshold
        )

        try:
            if hasattr(self._client, "query_points"):
                response = self._client.query_points(
                    collection_name=self.collection_name,
                    query=query_vector,
                    query_filter=query_filter,
                    limit=candidate_limit,
                    score_threshold=threshold if threshold > 0 else None,
                    with_payload=True,
                    with_vectors=False,
                )
                hits = list(response.points)
            else:  # pragma: no cover - compatibility with older clients
                hits = list(
                    self._client.search(
                        collection_name=self.collection_name,
                        query_vector=query_vector,
                        query_filter=query_filter,
                        limit=candidate_limit,
                        score_threshold=threshold if threshold > 0 else None,
                        with_payload=True,
                        with_vectors=False,
                    )
                )
        except Exception as exc:
            raise QdrantUnavailableError(f"Qdrant search failed: {exc}") from exc

        results: list[RetrievalResult] = []
        for hit in hits:
            payload = hit.payload or {}
            try:
                document = CorpusDocument.model_validate(payload)
            except Exception:
                logger.warning(
                    "discarding invalid Qdrant payload for point %s", hit.id
                )
                continue
            if (
                document.status not in APPROVED_STATUSES
                or document.scenario is not scenario
                or document.language is not language
                or document.version != version
            ):
                logger.warning(
                    "discarding document %s that violates retrieval filters",
                    document.document_id,
                )
                continue
            results.append(
                RetrievalResult(document=document, score=float(hit.score or 0.0))
            )

        references = [
            result
            for result in results
            if result.document.status is DocumentStatus.APPROVED_REFERENCE
        ]
        selected = (
            references
            if references
            else [
                result
                for result in results
                if result.document.status is DocumentStatus.APPROVED_DEMO
            ]
        )
        selected = _rerank_results(selected, query_text)
        return selected[:search_limit]

    def list_documents(self) -> list[CorpusDocument]:
        try:
            documents: list[CorpusDocument] = []
            offset: Any = None
            while True:
                points, offset = self._client.scroll(
                    collection_name=self.collection_name,
                    limit=256,
                    offset=offset,
                    with_payload=True,
                    with_vectors=False,
                )
                for point in points:
                    try:
                        documents.append(CorpusDocument.model_validate(point.payload or {}))
                    except Exception:
                        logger.warning("skipping invalid stored payload %s", point.id)
                if offset is None:
                    break
            return documents
        except Exception as exc:
            raise QdrantUnavailableError(f"Qdrant scroll failed: {exc}") from exc


def _extract_vector_size(collection_info: Any) -> int | None:
    try:
        vectors = collection_info.config.params.vectors
        if hasattr(vectors, "size"):
            return int(vectors.size)
        if isinstance(vectors, dict):
            first = next(iter(vectors.values()), None)
            if hasattr(first, "size"):
                return int(first.size)
    except Exception:
        return None
    return None
