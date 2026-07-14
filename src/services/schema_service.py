from __future__ import annotations

from typing import Callable

from src.schemas.common import StructuredError, to_json_value
from src.schemas.knowledge import (
    SchemaColumn,
    SchemaLookupRequest,
    SchemaLookupResult,
    SchemaObject,
)


class SchemaService:
    def __init__(self, *, retriever: Callable[..., list[dict]], max_top_k: int = 20) -> None:
        self._retriever = retriever
        self._max_top_k = max_top_k

    def lookup(self, request: SchemaLookupRequest) -> SchemaLookupResult:
        if not isinstance(request.query, str) or not request.query.strip():
            return SchemaLookupResult(
                ok=False,
                error=StructuredError(
                    code="INVALID_QUERY",
                    message="Schema query must be a non-empty string.",
                    stage="schema_retrieval",
                ),
            )
        if not isinstance(request.top_k, int) or not 1 <= request.top_k <= self._max_top_k:
            return SchemaLookupResult(
                ok=False,
                error=StructuredError(
                    code="INVALID_TOP_K",
                    message=f"top_k must be between 1 and {self._max_top_k}.",
                    stage="schema_retrieval",
                ),
            )

        try:
            items = self._retriever(
                request.query,
                top_k=request.top_k,
                allowed_layers={"view"},
                prefer_view_layer=True,
            )
            return SchemaLookupResult(
                ok=True,
                objects=[self._convert_object(item) for item in items],
            )
        except Exception as exc:
            return SchemaLookupResult(
                ok=False,
                error=StructuredError.from_exception(
                    "SCHEMA_RETRIEVAL_FAILED",
                    exc,
                    stage="schema_retrieval",
                    retryable=True,
                ),
            )

    @staticmethod
    def _convert_object(item: dict) -> SchemaObject:
        columns = [
            SchemaColumn(
                name=str(column.get("name") or ""),
                data_type=column.get("dtype") or column.get("data_type") or column.get("type"),
                description=column.get("description"),
            )
            for column in item.get("columns", [])
            if isinstance(column, dict)
        ]
        metadata = {
            key: value
            for key, value in item.items()
            if key not in {"name", "columns", "description", "business_questions", "business_rules", "score"}
        }
        score = item.get("score")
        try:
            score = float(score) if score is not None else None
        except (TypeError, ValueError):
            score = None
        return SchemaObject(
            name=str(item.get("name") or ""),
            columns=columns,
            description=item.get("description"),
            business_rules=list(item.get("business_rules") or item.get("business_questions") or []),
            score=score,
            source=str(item.get("source") or "schema_catalog"),
            metadata=to_json_value(metadata),
            _legacy_payload=dict(item),
        )
