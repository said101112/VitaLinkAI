"""Tests 9-12: corpus validation, indexing, filtering and retrieval safety."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError
from qdrant_client import QdrantClient

from app.models.enums import DocumentStatus, EmergencyCategory, LanguageCode
from app.models.schemas import CorpusDocument
from app.services.corpus_service import CorpusService
from app.services.embedding_service import EmbeddingService
from app.services.qdrant_service import QdrantService, QdrantUnavailableError


@pytest.fixture
def services(make_settings):
    settings = make_settings()
    embeddings = EmbeddingService(settings)
    qdrant = QdrantService(settings, client=QdrantClient(":memory:"))
    corpus = CorpusService(settings)
    return settings, embeddings, qdrant, corpus


def _document(**overrides) -> CorpusDocument:
    payload = {
        "document_id": "DEMO-900",
        "scenario": "BURN",
        "language": "FR",
        "version": "2.0",
        "status": "APPROVED_DEMO",
        "source": "Academic demonstration material",
        "content": "Synthetic demonstration content. No medical instruction.",
        "approved_at": None,
    }
    payload.update(overrides)
    return CorpusDocument.model_validate(payload)


def _seed(embeddings, qdrant, corpus):
    load_result = corpus.load_documents()
    assert not load_result.issues
    corpus.ingest(load_result.documents, embeddings, qdrant)
    return load_result.documents


def test_demo_corpus_loads_only_approved_documents(services):
    _, _, _, corpus = services
    load_result = corpus.load_documents()
    assert len(load_result.documents) == 40
    assert not load_result.issues
    assert all(
        doc.status is DocumentStatus.APPROVED_DEMO for doc in load_result.documents
    )
    languages = {doc.language for doc in load_result.documents}
    assert languages == {LanguageCode.FR, LanguageCode.AR, LanguageCode.DARIJA, LanguageCode.EN}
    assert all(doc.source.startswith("https://www.redcross.org.uk/") for doc in load_result.documents)
    assert all(doc.version == "2.0" and doc.approved_at is None for doc in load_result.documents)


def test_unapproved_document_is_rejected_by_loader(services, tmp_path):
    settings, _, _, _ = services
    good = _document(document_id="DEMO-901").model_dump(mode="json")
    bad = _document(document_id="DEMO-902", status="DRAFT").model_dump(mode="json")
    (tmp_path / "mixed.jsonl").write_text(
        json.dumps(good) + "\n" + json.dumps(bad) + "\n", encoding="utf-8"
    )
    load_result = CorpusService(settings).load_documents(tmp_path)
    assert [doc.document_id for doc in load_result.documents] == ["DEMO-901"]
    assert len(load_result.issues) == 1
    assert "not APPROVED_DEMO" in load_result.issues[0].error


def test_unapproved_document_is_rejected_by_ingestion(services):
    _, embeddings, qdrant, corpus = services
    draft = _document(status="DRAFT")
    report = corpus.ingest([draft], embeddings, qdrant)
    assert report.indexed == 0
    assert report.rejected == 1


def test_document_missing_mandatory_metadata_is_rejected(services, tmp_path):
    settings, _, _, _ = services
    payload = _document().model_dump(mode="json")
    del payload["source"]
    (tmp_path / "missing.json").write_text(json.dumps(payload), encoding="utf-8")
    load_result = CorpusService(settings).load_documents(tmp_path)
    assert not load_result.documents
    assert "Invalid document schema" in load_result.issues[0].error


def test_invalid_document_status_is_rejected():
    with pytest.raises(ValidationError):
        _document(status="APPROVED")


def test_duplicate_document_ids_in_corpus_are_rejected(services, tmp_path):
    settings, _, _, _ = services
    document = _document().model_dump(mode="json")
    (tmp_path / "duplicate.jsonl").write_text(
        json.dumps(document) + "\n" + json.dumps(document) + "\n", encoding="utf-8"
    )
    load_result = CorpusService(settings).load_documents(tmp_path)
    assert len(load_result.documents) == 1
    assert any("Duplicate document_id" in issue.error for issue in load_result.issues)


def test_indexing_and_duplicate_prevention(services):
    _, embeddings, qdrant, corpus = services
    load_result = corpus.load_documents()
    first = corpus.ingest(load_result.documents, embeddings, qdrant)
    assert first.indexed == 40
    assert first.skipped_duplicates == 0
    assert len(qdrant.list_documents()) == 40

    second = corpus.ingest(load_result.documents, embeddings, qdrant)
    assert second.indexed == 0
    assert second.skipped_duplicates == 40
    assert len(qdrant.list_documents()) == 40

    forced = corpus.ingest(load_result.documents, embeddings, qdrant, force=True)
    assert forced.indexed == 40
    assert len(qdrant.list_documents()) == 40


def test_language_filter_prevents_cross_language_retrieval(services):
    _, embeddings, qdrant, corpus = services
    _seed(embeddings, qdrant, corpus)
    vector = embeddings.embed_query("Une personne saigne beaucoup au niveau du bras.")
    fr_hits = qdrant.search(
        vector,
        EmergencyCategory.EXTERNAL_BLEEDING,
        LanguageCode.FR,
        "2.0",
    )
    assert fr_hits
    assert all(hit.document.language is LanguageCode.FR for hit in fr_hits)
    assert all(
        hit.document.scenario is EmergencyCategory.EXTERNAL_BLEEDING
        for hit in fr_hits
    )

    ar_hits = qdrant.search(
        vector,
        EmergencyCategory.EXTERNAL_BLEEDING,
        LanguageCode.AR,
        "2.0",
    )
    assert ar_hits
    assert all(hit.document.language is LanguageCode.AR for hit in ar_hits)


def test_scenario_filter_prevents_cross_scenario_retrieval(services):
    _, embeddings, qdrant, corpus = services
    _seed(embeddings, qdrant, corpus)
    vector = embeddings.embed_query("saignement important au bras")
    burn_hits = qdrant.search(
        vector,
        EmergencyCategory.BURN,
        LanguageCode.FR,
        "2.0",
    )
    assert burn_hits
    assert all(hit.document.scenario is EmergencyCategory.BURN for hit in burn_hits)
    assert all("EXTERNAL_BLEEDING" not in hit.document.content for hit in burn_hits)


def test_version_filter_is_strict(services):
    _, embeddings, qdrant, corpus = services
    _seed(embeddings, qdrant, corpus)
    vector = embeddings.embed_query("demonstration")
    assert (
        qdrant.search(
            vector,
            EmergencyCategory.BURN,
            LanguageCode.FR,
            "1.0",
        )
        == []
    )


def test_no_approved_document_returns_nothing(services):
    _, embeddings, qdrant, _ = services
    qdrant.ensure_collection(embeddings.dimension)
    vector = embeddings.embed_query("saignement")
    assert (
        qdrant.search(vector, EmergencyCategory.EXTERNAL_BLEEDING, LanguageCode.FR, "2.0")
        == []
    )


def test_unapproved_document_cannot_be_retrieved(services):
    _, embeddings, qdrant, _ = services
    draft = _document(status="DRAFT", document_id="DEMO-950")
    vector = embeddings.embed_query(draft.content)
    qdrant.ensure_collection(embeddings.dimension)
    qdrant.upsert_documents([draft], [vector])
    assert (
        qdrant.search(
            vector,
            EmergencyCategory.BURN,
            LanguageCode.FR,
            "2.0",
        )
        == []
    )
    stored = qdrant.list_documents()
    assert [doc.status for doc in stored] == [DocumentStatus.DRAFT]


def test_unknown_scenario_never_queries_corpus(services):
    _, embeddings, qdrant, _ = services
    vector = embeddings.embed_query("whatever")
    assert (
        qdrant.search(vector, EmergencyCategory.UNKNOWN, LanguageCode.FR, "2.0") == []
    )


def test_dimension_mismatch_is_detected(services):
    _, embeddings, qdrant, _ = services
    qdrant.ensure_collection(embeddings.dimension)
    with pytest.raises(QdrantUnavailableError):
        qdrant.ensure_collection(embeddings.dimension + 8)


def test_custom_version_document_is_retrievable_with_matching_version(services):
    _, embeddings, qdrant, _ = services
    document = _document(version="2.0", document_id="DEMO-960")
    qdrant.ensure_collection(embeddings.dimension)
    qdrant.upsert_documents([document], [embeddings.embed_query(document.content)])
    hits = qdrant.search(
        embeddings.embed_query(document.content),
        EmergencyCategory.BURN,
        LanguageCode.FR,
        "2.0",
    )
    assert [hit.document.document_id for hit in hits] == ["DEMO-960"]


def test_hybrid_filters_both_branches(make_settings):
    settings = make_settings().model_copy(update={"hybrid_search": True})
    store = QdrantService(settings, client=QdrantClient(":memory:"))
    store.ensure_collection(2)
    store.upsert_documents([_document(), _document(document_id="DEMO-901", language="EN")],
                           [[0.1, 0.9], [1.0, 0.0]])
    hits = store.search([1.0, 0.0], EmergencyCategory.BURN, LanguageCode.FR,
                        "2.0", query_text="Synthetic demonstration")
    assert [hit.document.document_id for hit in hits] == ["DEMO-900"]
