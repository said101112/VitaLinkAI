"""Tests for the official PDF reference corpus and its retrieval path."""

from __future__ import annotations

import asyncio
import json
from uuid import uuid4

from qdrant_client import QdrantClient

from app.agents.workflow import (
    EmergencyWorkflow,
    build_retrieval_query,
    format_reference_content,
)
from app.models.enums import (
    ClassificationSource,
    DocumentStatus,
    EmergencyCategory,
    LanguageCode,
    ObservationStatus,
    ResponseSource,
    WorkflowDecision,
)
from app.models.schemas import CorpusDocument, NLPClassification, Observation
from app.services.corpus_service import CorpusService
from app.services.embedding_service import EmbeddingService
from app.services.pdf_corpus_service import (
    MAX_CHUNK_CHARS,
    chunk_section_text,
    chunk_text,
    clean_extracted_text,
)
from app.services.qdrant_service import QdrantService, _has_step_section

from conftest import make_classification_payload


def _reference_document(**overrides) -> CorpusDocument:
    payload = {
        "document_id": "REF-001",
        "scenario": "BURN",
        "language": "FR",
        "version": "1.0",
        "status": "APPROVED_REFERENCE",
        "source": "IFRC 2020 (FR) — Brûlures, p. 228",
        "content": (
            "Refroidir la brûlure à l'eau courante pendant au moins 10 minutes, "
            "idéalement 20 minutes."
        ),
        "approved_at": None,
    }
    payload.update(overrides)
    return CorpusDocument.model_validate(payload)


def test_clean_extracted_text_repairs_arabic_ligatures_and_digits():
    raw = "اإلجراء الرئيسي لمدة ٠١ دقائق وفي وضع مثالي ٠٢ دقيقة معرضً ا"
    cleaned = clean_extracted_text(raw)
    assert cleaned.startswith("الإجراء الرئيسي")
    assert "١٠ دقائق" in cleaned
    assert "٢٠ دقيقة" in cleaned
    assert "معرضًا" in cleaned


def test_chunk_text_respects_schema_limit_and_drops_tiny_fragments():
    text = " ".join(f"Phrase numéro {index} avec du contenu utile." for index in range(80))
    chunks = chunk_text(text, max_chars=200, min_chars=60)
    assert chunks
    assert all(len(chunk) <= 200 for chunk in chunks)
    assert all(len(chunk) >= 60 for chunk in chunks)
    assert "Phrase numéro 0" in chunks[0]


def test_chunk_section_text_joins_page_fragments_and_tracks_pages():
    page_one = "La personne saigne"
    page_two = "beaucoup au bras et reste consciente. Appelez les secours."
    text = f"{page_one} {page_two}"
    page_spans = [
        (0, len(page_one), 200),
        (len(page_one) + 1, len(text), 201),
    ]
    chunks = chunk_section_text(text, page_spans, max_chars=120, min_chars=40)
    assert len(chunks) == 1
    assert chunks[0].content.startswith("La personne saigne beaucoup")
    assert chunks[0].start_page == 200
    assert chunks[0].end_page == 201


def test_build_retrieval_query_includes_explicit_observations():
    observation = Observation(
        field="bleeding_location",
        value="main",
        status=ObservationStatus.KNOWN,
    )
    unknown = Observation(
        field="bleeding_location",
        value="inconnue",
        status=ObservationStatus.UNKNOWN,
    )
    query = build_retrieval_query("ça saigne", [observation, unknown])
    assert "main" in query
    assert "inconnue" not in query


def test_reference_document_is_accepted_and_filtered_as_approved(tmp_path, make_settings):
    settings = make_settings()
    reference = _reference_document().model_dump(mode="json")
    draft = _reference_document(
        document_id="REF-002", status="DRAFT"
    ).model_dump(mode="json")
    (tmp_path / "reference.jsonl").write_text(
        json.dumps(reference, ensure_ascii=False)
        + "\n"
        + json.dumps(draft, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )

    load_result = CorpusService(settings).load_documents(tmp_path)
    assert [doc.document_id for doc in load_result.documents] == ["REF-001"]
    assert load_result.documents[0].status is DocumentStatus.APPROVED_REFERENCE
    assert len(load_result.issues) == 1

    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings, client=QdrantClient(":memory:"))
    report = CorpusService(settings).ingest(load_result.documents, embeddings, qdrant)
    assert report.indexed == 1

    hits = qdrant.search(
        embeddings.embed_query("brûlure eau courante 10 minutes"),
        EmergencyCategory.BURN,
        LanguageCode.FR,
        settings.corpus_version,
    )
    assert [hit.document.document_id for hit in hits] == ["REF-001"]


def test_reference_excerpts_take_precedence_over_demo_documents(make_settings):
    settings = make_settings()
    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings, client=QdrantClient(":memory:"))
    qdrant.ensure_collection(embeddings.dimension)

    demo = CorpusDocument.model_validate(
        {
            "document_id": "DEMO-970",
            "scenario": "BURN",
            "language": "FR",
            "version": "1.0",
            "status": "APPROVED_DEMO",
            "source": "demo",
            "content": "Brûlure eau courante 20 minutes refroidir la peau.",
        }
    )
    reference = _reference_document(document_id="REF-900")
    qdrant.upsert_documents(
        [demo, reference],
        embeddings.embed_texts([demo.content, reference.content]),
    )

    hits = qdrant.search(
        embeddings.embed_query(demo.content),
        EmergencyCategory.BURN,
        LanguageCode.FR,
        "1.0",
        limit=3,
    )
    assert [hit.document.document_id for hit in hits] == ["REF-900"]
    assert hits[0].document.status is DocumentStatus.APPROVED_REFERENCE


def test_generated_reference_corpus_is_valid(make_settings):
    settings = make_settings()
    load_result = CorpusService(settings).load_documents(
        settings.reference_corpus_path
    )
    assert not load_result.issues
    assert load_result.documents
    assert all(
        doc.status is DocumentStatus.APPROVED_REFERENCE
        for doc in load_result.documents
    )
    assert {doc.language for doc in load_result.documents} == {
        LanguageCode.FR,
        LanguageCode.AR,
    }
    assert {doc.scenario for doc in load_result.documents} == {
        EmergencyCategory.CARDIAC_ARREST,
        EmergencyCategory.CHOKING,
        EmergencyCategory.EXTERNAL_BLEEDING,
        EmergencyCategory.BURN,
        EmergencyCategory.UNCONSCIOUSNESS,
        EmergencyCategory.STROKE,
    }
    assert max(len(doc.content) for doc in load_result.documents) <= MAX_CHUNK_CHARS


def test_body_region_reranking_rejects_torso_excerpt_for_hand_bleeding(make_settings):
    settings = make_settings()
    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings, client=QdrantClient(":memory:"))
    qdrant.ensure_collection(embeddings.dimension)

    wrong = _reference_document(
        document_id="REF-901",
        scenario="EXTERNAL_BLEEDING",
        source="IFRC 2020 (FR) — Hémorragies et traumatismes, p. 209",
        content=(
            "En cas de blessure par couteau ou balle au thorax ou à l'abdomen, "
            "appliquer une pression directe sur le saignement."
        ),
    )
    right = _reference_document(
        document_id="REF-902",
        scenario="EXTERNAL_BLEEDING",
        source="IFRC 2020 (FR) — Hémorragies et traumatismes, p. 201",
        content=(
            "Appliquer une pression directe sur la plaie de la main qui saigne "
            "et appeler les services médicaux d'urgence."
        ),
    )
    qdrant.upsert_documents(
        [wrong, right],
        embeddings.embed_texts([wrong.content, right.content]),
    )

    query = "Mon collègue saigne beaucoup à la main après une coupure avec un couteau."
    hits = qdrant.search(
        embeddings.embed_query(query),
        EmergencyCategory.EXTERNAL_BLEEDING,
        LanguageCode.FR,
        settings.corpus_version,
        limit=2,
        query_text=query,
    )
    assert [hit.document.document_id for hit in hits] == ["REF-902", "REF-901"]


def test_generated_reference_corpus_hand_bleeding_returns_limb_excerpt(make_settings):
    settings = make_settings()
    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings, client=QdrantClient(":memory:"))
    qdrant.ensure_collection(embeddings.dimension)
    corpus = CorpusService(settings)
    load_result = corpus.load_documents(settings.reference_corpus_path)
    assert not load_result.issues
    corpus.ingest(load_result.documents, embeddings, qdrant)

    query = "Mon collègue saigne beaucoup à la main après une coupure avec un couteau."
    hits = qdrant.search(
        embeddings.embed_query(query),
        EmergencyCategory.EXTERNAL_BLEEDING,
        LanguageCode.FR,
        settings.corpus_version,
        limit=3,
        query_text=query,
    )
    assert hits
    top = hits[0].document
    assert top.status is DocumentStatus.APPROVED_REFERENCE
    assert "pression directe" in top.content.lower()
    assert "gilet pare-balles" not in top.content.lower()
    assert "p. 209" not in top.source
    assert top.source.endswith(("p. 200", "p. 201", "p. 200–201", "p. 201–202"))


def test_generated_reference_corpus_burn_returns_cooling_steps(make_settings):
    settings = make_settings()
    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings, client=QdrantClient(":memory:"))
    qdrant.ensure_collection(embeddings.dimension)
    corpus = CorpusService(settings)
    load_result = corpus.load_documents(settings.reference_corpus_path)
    assert not load_result.issues
    corpus.ingest(load_result.documents, embeddings, qdrant)

    query = "Ma fille s'est brûlée avec de l'eau bouillante sur l'avant-bras."
    hits = qdrant.search(
        embeddings.embed_query(query),
        EmergencyCategory.BURN,
        LanguageCode.FR,
        settings.corpus_version,
        limit=3,
        query_text=query,
    )
    assert hits
    top = hits[0].document
    assert top.status is DocumentStatus.APPROVED_REFERENCE
    assert "refroidissez la brûlure" in top.content.lower()
    assert "10 minutes" in top.content
    assert "p. 229" in top.source


def test_generated_reference_corpus_burn_prefers_cooling_steps_for_enriched_queries(
    make_settings,
):
    settings = make_settings()
    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings, client=QdrantClient(":memory:"))
    qdrant.ensure_collection(embeddings.dimension)
    corpus = CorpusService(settings)
    load_result = corpus.load_documents(settings.reference_corpus_path)
    assert not load_result.issues
    corpus.ingest(load_result.documents, embeddings, qdrant)

    base = "Ma fille s'est brûlée avec de l'eau bouillante sur l'avant-bras."
    variants = (
        base,
        f"{base} eau bouillante",
        f"{base} brûlure thermique",
        f"{base} brûlure par eau bouillante",
        f"{base} brûlure de l'avant-bras",
        f"{base} enfant",
    )
    for query in variants:
        hits = qdrant.search(
            embeddings.embed_query(query),
            EmergencyCategory.BURN,
            LanguageCode.FR,
            settings.corpus_version,
            limit=3,
            query_text=query,
        )
        assert hits
        top = hits[0].document
        assert top.status is DocumentStatus.APPROVED_REFERENCE
        assert "refroidissez la brûlure" in top.content.lower(), query
        assert "p. 229" in top.source, query


def test_generated_reference_corpus_stroke_returns_action_steps(make_settings):
    settings = make_settings()
    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings, client=QdrantClient(":memory:"))
    qdrant.ensure_collection(embeddings.dimension)
    corpus = CorpusService(settings)
    load_result = corpus.load_documents(settings.reference_corpus_path)
    assert not load_result.issues
    corpus.ingest(load_result.documents, embeddings, qdrant)

    variants = (
        "Mon voisin a soudainement le visage affaissé et n'arrive plus à parler.",
        "Ma mère a le visage affaissé et ne peut plus parler.",
        "Un homme présente soudainement une faiblesse d'un bras et des troubles de la parole.",
    )
    for query in variants:
        hits = qdrant.search(
            embeddings.embed_query(query),
            EmergencyCategory.STROKE,
            LanguageCode.FR,
            settings.corpus_version,
            limit=3,
            query_text=query,
        )
        assert hits
        top = hits[0].document
        assert top.status is DocumentStatus.APPROVED_REFERENCE
        assert top.content.startswith("Étapes premiers secours"), query
        assert "1. Utilisez un système d’évaluation" in top.content, query
        assert "2. Si vous soupçonnez" in top.content, query
        assert "accédez immédiatement aux SMU" in top.content, query
        assert "4. Surveillez la respiration" in top.content, query
        assert "p. 293–294" in top.source, query


def test_generated_reference_corpus_arabic_bleeding_returns_action_steps(make_settings):
    settings = make_settings()
    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings, client=QdrantClient(":memory:"))
    qdrant.ensure_collection(embeddings.dimension)
    corpus = CorpusService(settings)
    load_result = corpus.load_documents(settings.reference_corpus_path)
    assert not load_result.issues
    corpus.ingest(load_result.documents, embeddings, qdrant)

    query = "شخص يسيل الدم بغزارة من ذراعه بعد جرح."
    hits = qdrant.search(
        embeddings.embed_query(query),
        EmergencyCategory.EXTERNAL_BLEEDING,
        LanguageCode.AR,
        settings.corpus_version,
        limit=3,
        query_text=query,
    )
    assert hits
    top = hits[0].document
    assert top.status is DocumentStatus.APPROVED_REFERENCE
    assert "الضغط المباشر" in top.content
    assert "المتعلمين" not in top.content


def test_generated_reference_corpus_cardiac_arrest_returns_action_steps(make_settings):
    settings = make_settings()
    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings, client=QdrantClient(":memory:"))
    qdrant.ensure_collection(embeddings.dimension)
    corpus = CorpusService(settings)
    load_result = corpus.load_documents(settings.reference_corpus_path)
    assert not load_result.issues
    corpus.ingest(load_result.documents, embeddings, qdrant)

    query = "Un homme s'est effondré, il ne répond pas et ne respire pas normalement."
    hits = qdrant.search(
        embeddings.embed_query(query),
        EmergencyCategory.CARDIAC_ARREST,
        LanguageCode.FR,
        settings.corpus_version,
        limit=3,
        query_text=query,
    )
    assert hits
    top = hits[0].document
    assert top.status is DocumentStatus.APPROVED_REFERENCE
    assert "Étapes premiers secours" in top.content
    assert "100 à 120" in top.content
    assert "haut-parleur" in top.content
    assert "p. 145" in top.source
    assert "bébé" not in top.content.lower()


def test_step_section_bonus_requires_actionable_content():
    assert _has_step_section(
        "intro etapes premiers secours si la respiration est anormale : "
        "1. demandez immediatement aux temoins d'appeler les secours."
    )
    assert not _has_step_section(
        "reconnaissance precoce des brulures etapes premiers secours 1."
    )
    assert not _has_step_section("texte sans section d'etapes")


def test_reference_content_formats_steps_as_readable_list():
    content = (
        "Intro. Étapes premiers secours Si la respiration est anormale : "
        "1. Premier geste. 2. Deuxième geste. 3. Continuez. 4."
    )
    formatted = format_reference_content(content)
    assert "**Étapes premiers secours**" in formatted
    assert "**1.** Premier geste." in formatted
    assert "**2.** Deuxième geste." in formatted
    assert formatted.endswith("**3.** Continuez.")
    assert "4." not in formatted
    assert "\n1. " not in formatted
    assert format_reference_content("Texte simple.") == "Texte simple."


def test_reference_content_formats_continuation_steps_without_heading():
    content = (
        "Refroidissez la brûlure pendant 10 minutes. "
        "2. Contactez les services médicaux d'urgence. "
        "3. Retirez les vêtements et bijoux."
    )
    formatted = format_reference_content(content)
    assert formatted.startswith("**1.** Refroidissez la brûlure")
    assert "**2.** Contactez les services médicaux d'urgence." in formatted
    assert formatted.endswith("**3.** Retirez les vêtements et bijoux.")


def test_workflow_builds_reference_response_without_demo_wording():
    classification = NLPClassification.model_validate(
        make_classification_payload(category="BURN", language="FR")
    )
    workflow = object.__new__(EmergencyWorkflow)
    result = asyncio.run(
        workflow._respond_node(
            {
                "session_id": uuid4(),
                "message": "Elle s'est brûlée avec de l'eau bouillante.",
                "classification": classification,
                "classification_source": ClassificationSource.LLM,
                "decision": WorkflowDecision.RETRIEVE,
                "document": _reference_document(),
                "retrieval_score": 0.9,
                "states_visited": [],
            }
        )
    )
    assert result["source_type"] is ResponseSource.RETRIEVED_REFERENCE
    assert "recommandations officielles" in result["assistant_message"].lower()
    assert "Source : IFRC 2020 (FR) — Brûlures, p. 228" in result["assistant_message"]
    assert "document de démonstration" not in result["assistant_message"].lower()
    assert _reference_document().content in result["assistant_message"]
