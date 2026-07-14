from __future__ import annotations

import math
import re
from collections import Counter

from src.rag.chunker import chunk_documents


def _tokenize(text: str) -> list[str]:
    normalized = text.lower()
    ascii_tokens = re.findall(r"[a-z0-9_]+", normalized)
    cjk_tokens = re.findall(r"[\u4e00-\u9fff]{1,4}", normalized)
    return ascii_tokens + cjk_tokens


def _compute_idf(chunks: list[dict]) -> dict[str, float]:
    total_docs = len(chunks) or 1
    doc_freq: Counter[str] = Counter()
    for chunk in chunks:
        doc_freq.update(set(_tokenize(chunk["content"])))
    return {
        token: math.log((1 + total_docs) / (1 + freq)) + 1.0
        for token, freq in doc_freq.items()
    }


def _vectorize_text(text: str, idf_map: dict[str, float]) -> dict[str, float]:
    tf = Counter(_tokenize(text))
    if not tf:
        return {}
    vector = {token: count * idf_map.get(token, 0.0) for token, count in tf.items()}
    norm = math.sqrt(sum(value * value for value in vector.values()))
    if norm == 0:
        return {}
    return {token: value / norm for token, value in vector.items()}


def _cosine_similarity(query_vector: dict[str, float], doc_vector: dict[str, float]) -> float:
    if not query_vector or not doc_vector:
        return 0.0
    return sum(query_vector.get(token, 0.0) * doc_vector.get(token, 0.0) for token in query_vector)


def naive_retrieve(documents: list[dict], query: str, top_k: int = 3) -> list[dict]:
    chunks = chunk_documents(documents)
    idf_map = _compute_idf(chunks)
    query_vector = _vectorize_text(query, idf_map)
    scored = []
    for chunk in chunks:
        doc_vector = _vectorize_text(chunk["content"], idf_map)
        score = _cosine_similarity(query_vector, doc_vector)
        if score > 0:
            scored.append(
                (
                    score,
                    {
                        **chunk,
                        "score": score,
                    },
                )
            )
    scored.sort(key=lambda item: item[0], reverse=True)
    return [doc for _, doc in scored[:top_k]]
