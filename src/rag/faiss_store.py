from __future__ import annotations

from pathlib import Path

import numpy as np

try:
    import faiss
except ModuleNotFoundError:  # pragma: no cover - exercised via runtime env
    faiss = None


def ensure_faiss_available() -> None:
    if faiss is None:
        raise ModuleNotFoundError(
            "FAISS is not installed. Add faiss-cpu to the environment before building or querying the RAG index."
        )


def normalize_embeddings(vectors: list[list[float]]) -> np.ndarray:
    matrix = np.asarray(vectors, dtype="float32")
    if matrix.ndim != 2:
        raise ValueError("Embeddings must be a 2D matrix.")
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return matrix / norms


def build_faiss_index(vectors: list[list[float]]):
    ensure_faiss_available()
    normalized = normalize_embeddings(vectors)
    index = faiss.IndexFlatIP(normalized.shape[1])
    index.add(normalized)
    return index


def save_faiss_index(index, path: str) -> None:
    ensure_faiss_available()
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(output_path))


def load_faiss_index(path: str):
    ensure_faiss_available()
    return faiss.read_index(path)


def search_faiss(index, query_vector: list[float], top_k: int) -> tuple[list[float], list[int]]:
    ensure_faiss_available()
    query = normalize_embeddings([query_vector])
    scores, indices = index.search(query, top_k)
    return scores[0].tolist(), indices[0].tolist()
