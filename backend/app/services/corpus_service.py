"""Demonstration corpus loading, validation and indexing."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from app.config import Settings
from app.models.enums import DocumentStatus
from app.models.schemas import CorpusDocument
from app.services.embedding_service import EmbeddingService
from app.services.qdrant_service import QdrantService

logger = logging.getLogger(__name__)

APPROVED_STATUSES = frozenset(
    {DocumentStatus.APPROVED_DEMO, DocumentStatus.APPROVED_REFERENCE}
)


@dataclass(frozen=True)
class CorpusIssue:
    file: str
    error: str


@dataclass
class CorpusLoadResult:
    documents: list[CorpusDocument] = field(default_factory=list)
    issues: list[CorpusIssue] = field(default_factory=list)


@dataclass
class IngestReport:
    loaded: int
    indexed: int
    skipped_duplicates: int
    rejected: int
    issues: list[CorpusIssue]

    def as_dict(self) -> dict:
        return {
            "loaded": self.loaded,
            "indexed": self.indexed,
            "skipped_duplicates": self.skipped_duplicates,
            "rejected": self.rejected,
            "issues": [{"file": issue.file, "error": issue.error} for issue in self.issues],
        }


class CorpusService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def load_documents(self, path: Path | None = None) -> CorpusLoadResult:
        corpus_dir = path or self._settings.corpus_path
        result = CorpusLoadResult()
        if not corpus_dir.exists():
            result.issues.append(
                CorpusIssue(file=str(corpus_dir), error="Corpus directory not found")
            )
            return result

        seen_ids: dict[str, str] = {}
        files = sorted(
            [p for p in corpus_dir.iterdir() if p.suffix.lower() in {".json", ".jsonl"}]
        )
        for file_path in files:
            try:
                raw_documents = self._read_file(file_path)
            except Exception as exc:
                result.issues.append(CorpusIssue(file=file_path.name, error=str(exc)))
                continue
            for index, raw in enumerate(raw_documents):
                label = file_path.name if len(raw_documents) == 1 else f"{file_path.name}#{index + 1}"
                try:
                    document = CorpusDocument.model_validate(raw)
                except Exception as exc:
                    result.issues.append(
                        CorpusIssue(file=label, error=f"Invalid document schema: {exc}")
                    )
                    continue
                if document.status not in APPROVED_STATUSES:
                    result.issues.append(
                        CorpusIssue(
                            file=label,
                            error=(
                                f"Document {document.document_id} rejected: status "
                                f"{document.status.value} is not APPROVED_DEMO or "
                                "APPROVED_REFERENCE"
                            ),
                        )
                    )
                    continue
                if document.document_id in seen_ids:
                    result.issues.append(
                        CorpusIssue(
                            file=label,
                            error=(
                                f"Duplicate document_id {document.document_id} "
                                f"(already loaded from {seen_ids[document.document_id]})"
                            ),
                        )
                    )
                    continue
                seen_ids[document.document_id] = label
                result.documents.append(document)
        return result

    @staticmethod
    def _read_file(file_path: Path) -> list[dict]:
        text = file_path.read_text(encoding="utf-8")
        if file_path.suffix.lower() == ".jsonl":
            documents = []
            for line_number, line in enumerate(text.splitlines(), start=1):
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    payload = json.loads(stripped)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"line {line_number}: invalid JSON ({exc.msg})") from exc
                if not isinstance(payload, dict):
                    raise ValueError(f"line {line_number}: expected a JSON object")
                documents.append(payload)
            return documents

        payload = json.loads(text)
        if isinstance(payload, dict):
            return [payload]
        if isinstance(payload, list):
            if not all(isinstance(item, dict) for item in payload):
                raise ValueError("JSON array must contain only objects")
            return payload
        raise ValueError("JSON file must contain an object or an array of objects")

    def ingest(
        self,
        documents: list[CorpusDocument],
        embeddings: EmbeddingService,
        qdrant: QdrantService,
        *,
        force: bool = False,
        rejected: int = 0,
        issues: list[CorpusIssue] | None = None,
    ) -> IngestReport:
        issues = list(issues or [])
        if not documents:
            return IngestReport(
                loaded=0,
                indexed=0,
                skipped_duplicates=0,
                rejected=rejected,
                issues=issues,
            )

        for document in documents:
            if document.status not in APPROVED_STATUSES:
                issues.append(
                    CorpusIssue(
                        file=document.document_id,
                        error=f"Document rejected: status {document.status.value}",
                    )
                )
        approved = [d for d in documents if d.status in APPROVED_STATUSES]
        rejected += len(documents) - len(approved)
        if not approved:
            return IngestReport(
                loaded=len(documents),
                indexed=0,
                skipped_duplicates=0,
                rejected=rejected,
                issues=issues,
            )

        dimension = embeddings.dimension
        qdrant.ensure_collection(vector_size=dimension)

        existing_ids = qdrant.find_existing_document_ids(
            [document.document_id for document in approved]
        )
        to_index = approved if force else [d for d in approved if d.document_id not in existing_ids]
        skipped = 0 if force else len(approved) - len(to_index)

        indexed = 0
        batch_size = max(1, self._settings.embedding_batch_size)
        for start in range(0, len(to_index), batch_size):
            batch = to_index[start : start + batch_size]
            vectors = embeddings.embed_texts([document.content for document in batch])
            indexed += qdrant.upsert_documents(batch, vectors)

        return IngestReport(
            loaded=len(documents),
            indexed=indexed,
            skipped_duplicates=skipped,
            rejected=rejected,
            issues=issues,
        )
