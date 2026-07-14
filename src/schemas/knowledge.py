from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from src.schemas.common import SerializableModel, StructuredError, to_json_value


@dataclass(slots=True)
class KnowledgeSearchRequest(SerializableModel):
    query: str
    top_k: int = 3
    conversation_context: str | None = None
    modality: str | None = None


@dataclass(slots=True)
class KnowledgeHit(SerializableModel):
    chunk_id: str | None
    document_id: str | None
    source_name: str
    source_ref: str | None
    title: str | None
    section: str | None
    page: int | None
    modality: str | None
    block_type: str | None
    score: float | None
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    _legacy_payload: dict[str, Any] = field(
        default_factory=dict,
        repr=False,
        metadata={"serialize": False},
    )

    def to_legacy_dict(self) -> dict[str, Any]:
        if self._legacy_payload:
            return dict(self._legacy_payload)
        return {
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "filename": self.source_name,
            "doc_title": self.title,
            "section_title": self.section,
            "page_start": self.page,
            "modality": self.modality,
            "block_type": self.block_type,
            "score": self.score,
            "content": self.text,
            **to_json_value(self.metadata),
        }


@dataclass(slots=True)
class KnowledgeSearchResult(SerializableModel):
    ok: bool
    hits: list[KnowledgeHit] = field(default_factory=list)
    retrieval_method: str = "embedding_faiss"
    fallback_used: bool = False
    error: StructuredError | None = None


@dataclass(slots=True)
class SchemaLookupRequest(SerializableModel):
    query: str
    top_k: int = 5


@dataclass(slots=True)
class SchemaColumn(SerializableModel):
    name: str
    data_type: str | None = None
    description: str | None = None


@dataclass(slots=True)
class SchemaObject(SerializableModel):
    name: str
    columns: list[SchemaColumn] = field(default_factory=list)
    description: str | None = None
    business_rules: list[str] = field(default_factory=list)
    score: float | None = None
    source: str = "schema_catalog"
    metadata: dict[str, Any] = field(default_factory=dict)
    _legacy_payload: dict[str, Any] = field(
        default_factory=dict,
        repr=False,
        metadata={"serialize": False},
    )

    def to_legacy_dict(self) -> dict[str, Any]:
        return dict(self._legacy_payload) if self._legacy_payload else self.to_dict()


@dataclass(slots=True)
class SchemaLookupResult(SerializableModel):
    ok: bool
    objects: list[SchemaObject] = field(default_factory=list)
    error: StructuredError | None = None
