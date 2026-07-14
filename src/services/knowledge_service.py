from __future__ import annotations

from pathlib import Path
from typing import Callable

from src.schemas.common import StructuredError, safe_local_ref, to_json_value
from src.schemas.knowledge import KnowledgeHit, KnowledgeSearchRequest, KnowledgeSearchResult


class KnowledgeService:
    """Structured boundary around the existing vector and lexical retrievers."""

    def __init__(
        self,
        *,
        vector_retriever: Callable[..., list[dict]],
        document_loader: Callable[..., list[dict]],
        lexical_retriever: Callable[..., list[dict]],
        docs_dir: str | Path,
        max_top_k: int = 20,
    ) -> None:
        self._vector_retriever = vector_retriever
        self._document_loader = document_loader
        self._lexical_retriever = lexical_retriever
        self._docs_dir = Path(docs_dir)
        self._max_top_k = max_top_k

    def search(self, request: KnowledgeSearchRequest) -> KnowledgeSearchResult:
        validation_error = self._validate_request(request)
        if validation_error:
            return KnowledgeSearchResult(ok=False, error=validation_error)

        primary_error: BaseException | None = None
        try:
            raw_hits = self._vector_retriever(request.query, top_k=request.top_k)
            return KnowledgeSearchResult(
                ok=True,
                hits=[self._convert_hit(hit) for hit in raw_hits],
                retrieval_method="embedding_faiss",
                fallback_used=False,
            )
        except Exception as exc:
            primary_error = exc

        try:
            documents = self._document_loader(self._docs_dir)
            raw_hits = self._lexical_retriever(documents, request.query, top_k=request.top_k)
            return KnowledgeSearchResult(
                ok=True,
                hits=[self._convert_hit(hit) for hit in raw_hits],
                retrieval_method="lexical_tfidf",
                fallback_used=True,
                error=StructuredError.from_exception(
                    "PRIMARY_RETRIEVAL_FAILED",
                    primary_error,
                    stage="knowledge_retrieval",
                    retryable=True,
                    public_message="Vector retrieval failed; lexical fallback succeeded.",
                ),
            )
        except Exception as fallback_error:
            return KnowledgeSearchResult(
                ok=False,
                retrieval_method="lexical_tfidf",
                fallback_used=True,
                error=StructuredError(
                    code="KNOWLEDGE_RETRIEVAL_FAILED",
                    message="Vector retrieval and lexical fallback both failed.",
                    retryable=True,
                    stage="knowledge_retrieval",
                    details={
                        "primary_exception_type": type(primary_error).__name__,
                        "fallback_exception_type": type(fallback_error).__name__,
                    },
                ),
            )

    def _validate_request(self, request: KnowledgeSearchRequest) -> StructuredError | None:
        if not isinstance(request.query, str) or not request.query.strip():
            return StructuredError(
                code="INVALID_QUERY",
                message="Knowledge query must be a non-empty string.",
                stage="knowledge_retrieval",
            )
        if not isinstance(request.top_k, int) or not 1 <= request.top_k <= self._max_top_k:
            return StructuredError(
                code="INVALID_TOP_K",
                message=f"top_k must be between 1 and {self._max_top_k}.",
                stage="knowledge_retrieval",
            )
        return None

    @staticmethod
    def _convert_hit(hit: dict) -> KnowledgeHit:
        raw_path = hit.get("path")
        filename = str(hit.get("filename") or (Path(raw_path).name if raw_path else "unknown"))
        page = hit.get("page_start", hit.get("page"))
        try:
            page = int(page) if page is not None else None
        except (TypeError, ValueError):
            page = None

        score = hit.get("score")
        try:
            score = float(score) if score is not None else None
        except (TypeError, ValueError):
            score = None

        excluded = {
            "content",
            "path",
            "image_path",
            "filename",
            "doc_title",
            "section_title",
            "page_start",
            "page",
            "score",
            "chunk_id",
            "document_id",
            "doc_id",
            "modality",
            "block_type",
        }
        metadata = {key: value for key, value in hit.items() if key not in excluded}
        if hit.get("image_path"):
            metadata["image_ref"] = safe_local_ref(hit["image_path"], "knowledge-image")

        return KnowledgeHit(
            chunk_id=hit.get("chunk_id"),
            document_id=hit.get("document_id") or hit.get("doc_id"),
            source_name=filename,
            source_ref=f"knowledge://{filename}",
            title=hit.get("doc_title") or hit.get("title"),
            section=hit.get("section_title") or hit.get("section"),
            page=page,
            modality=hit.get("modality"),
            block_type=hit.get("block_type"),
            score=score,
            text=str(hit.get("content") or hit.get("text") or ""),
            metadata=to_json_value(metadata),
            _legacy_payload=dict(hit),
        )
