from __future__ import annotations

from pathlib import Path
from typing import Callable


def _normalize_hit_text(hit: dict) -> str:
    return " ".join(
        str(hit.get(key, ""))
        for key in ["path", "filename", "doc_title", "section_title", "content"]
    ).lower()


def _matches_expected_any(hit: dict, expected_any: list[str]) -> bool:
    if not expected_any:
        return True
    haystack = _normalize_hit_text(hit)
    return all(token.lower() in haystack for token in expected_any)


def _matches_source(hit: dict, expected_sources: list[str]) -> bool:
    if not expected_sources:
        return True
    actual = Path(str(hit.get("path") or hit.get("filename") or "")).name.lower()
    return actual in {Path(item).name.lower() for item in expected_sources}


def _matches_page(hit: dict, expected_pages: list[int]) -> bool:
    if not expected_pages:
        return True
    page_start = hit.get("page_start")
    page_end = hit.get("page_end") or page_start
    if page_start is None:
        return False
    return any(int(page_start) <= int(page) <= int(page_end) for page in expected_pages)


def _matches_value(hit: dict, key: str, expected: list[str]) -> bool:
    if not expected:
        return True
    return str(hit.get(key, "")).lower() in {item.lower() for item in expected}


def hit_matches(row: dict, hit: dict) -> bool:
    return all(
        [
            _matches_expected_any(hit, row.get("expected_any", [])),
            _matches_source(hit, row.get("expected_sources", [])),
            _matches_page(hit, row.get("expected_pages", [])),
            _matches_value(hit, "modality", row.get("expected_modalities", [])),
            _matches_value(hit, "block_type", row.get("expected_block_types", [])),
        ]
    )


def _first_relevant_rank(row: dict, hits: list[dict]) -> int | None:
    for rank, hit in enumerate(hits, start=1):
        if hit_matches(row, hit):
            return rank
    return None


def evaluate_retrieval(
    rows: list[dict],
    retrieval_fn: Callable,
    *,
    top_k: int = 3,
    min_score: float | None = None,
) -> dict:
    details = []
    answerable = [row for row in rows if row.get("should_retrieve", True)]
    unsupported = [row for row in rows if not row.get("should_retrieve", True)]
    reciprocal_rank_sum = 0.0
    document_hits = {1: 0, top_k: 0}
    page_hits = {1: 0, top_k: 0}
    modality_hits = {1: 0, top_k: 0}
    block_type_hits = {1: 0, top_k: 0}
    page_denominator = 0
    modality_denominator = 0
    block_type_denominator = 0
    abstention_correct = 0

    for row in rows:
        hits = retrieval_fn(row["question"], top_k=top_k)
        rank = _first_relevant_rank(row, hits) if row.get("should_retrieve", True) else None
        top_score = float(hits[0].get("score", 0.0)) if hits else None

        if row.get("should_retrieve", True):
            if rank is not None:
                reciprocal_rank_sum += 1.0 / rank
            for k in {1, top_k}:
                subset = hits[:k]
                document_hits[k] += int(
                    any(
                        _matches_expected_any(hit, row.get("expected_any", []))
                        and _matches_source(hit, row.get("expected_sources", []))
                        for hit in subset
                    )
                )
                if row.get("expected_pages"):
                    page_hits[k] += int(any(_matches_page(hit, row["expected_pages"]) for hit in subset))
                if row.get("expected_modalities"):
                    modality_hits[k] += int(
                        any(_matches_value(hit, "modality", row["expected_modalities"]) for hit in subset)
                    )
                if row.get("expected_block_types"):
                    block_type_hits[k] += int(
                        any(_matches_value(hit, "block_type", row["expected_block_types"]) for hit in subset)
                    )
            page_denominator += int(bool(row.get("expected_pages")))
            modality_denominator += int(bool(row.get("expected_modalities")))
            block_type_denominator += int(bool(row.get("expected_block_types")))
        elif min_score is not None:
            abstention_correct += int(top_score is None or top_score < min_score)

        details.append(
            {
                "id": row.get("id"),
                "question": row["question"],
                "should_retrieve": row.get("should_retrieve", True),
                "first_relevant_rank": rank,
                "top_score": top_score,
                "top_hits": [
                    {
                        "filename": Path(str(hit.get("path", ""))).name,
                        "page": hit.get("page_start"),
                        "modality": hit.get("modality"),
                        "block_type": hit.get("block_type"),
                        "score": hit.get("score"),
                    }
                    for hit in hits
                ],
            }
        )

    answerable_count = len(answerable)

    def ratio(value: int | float, denominator: int) -> float | None:
        return round(value / denominator, 4) if denominator else None

    metrics = {
        "questions": len(rows),
        "answerable_questions": answerable_count,
        "unsupported_questions": len(unsupported),
        "document_hit@1": ratio(document_hits[1], answerable_count),
        f"document_hit@{top_k}": ratio(document_hits[top_k], answerable_count),
        "page_hit@1": ratio(page_hits[1], page_denominator),
        f"page_hit@{top_k}": ratio(page_hits[top_k], page_denominator),
        "modality_hit@1": ratio(modality_hits[1], modality_denominator),
        f"modality_hit@{top_k}": ratio(modality_hits[top_k], modality_denominator),
        "block_type_hit@1": ratio(block_type_hits[1], block_type_denominator),
        f"block_type_hit@{top_k}": ratio(block_type_hits[top_k], block_type_denominator),
        "mrr": ratio(reciprocal_rank_sum, answerable_count),
        "abstention_accuracy": (
            ratio(abstention_correct, len(unsupported)) if min_score is not None else None
        ),
        "min_score": min_score,
    }
    return {"metrics": metrics, "details": details}
