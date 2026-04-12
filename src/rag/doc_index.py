from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

from src.config import settings


def _tokenize(text: str) -> list[str]:
    normalized = text.lower()
    ascii_tokens = re.findall(r"[a-z0-9_]+", normalized)
    cjk_tokens = re.findall(r"[\u4e00-\u9fff]{1,4}", normalized)
    return ascii_tokens + cjk_tokens


def load_documents(docs_dir: str) -> list[dict]:
    base = Path(docs_dir)
    if not base.exists():
        return []

    documents = []
    for path in sorted(base.rglob("*.md")):
        documents.append({"path": str(path), "content": path.read_text(encoding="utf-8")})
    return documents


def chunk_documents(documents: list[dict], max_chars: int = 800) -> list[dict]:
    chunks = []
    chunk_id = 0
    for doc in documents:
        path = doc["path"]
        content = doc["content"]
        filename = Path(path).name
        title_match = re.search(r"^#\s+(.+)$", content, flags=re.MULTILINE)
        doc_title = title_match.group(1).strip() if title_match else filename
        sections = re.split(r"\n(?=#)", content)
        for section in sections:
            section = section.strip()
            if not section:
                continue
            heading_match = re.search(r"^#+\s+(.+)$", section, flags=re.MULTILINE)
            section_title = heading_match.group(1).strip() if heading_match else doc_title
            start = 0
            while start < len(section):
                piece = section[start : start + max_chars].strip()
                if piece:
                    chunks.append(
                        {
                            "chunk_id": f"chunk_{chunk_id}",
                            "path": path,
                            "filename": filename,
                            "doc_title": doc_title,
                            "section_title": section_title,
                            "content": piece,
                        }
                    )
                    chunk_id += 1
                start += max_chars
    return chunks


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


def build_doc_index(docs_dir: str | None = None, index_dir: str | None = None) -> dict:
    documents = load_documents(docs_dir or settings.docs_dir)
    chunks = chunk_documents(documents)
    idf_map = _compute_idf(chunks)
    index = {
        "chunks": [
            {
                **chunk,
                "vector": _vectorize_text(chunk["content"], idf_map),
            }
            for chunk in chunks
        ],
        "idf_map": idf_map,
    }

    output_dir = Path(index_dir or settings.rag_index_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "doc_index.json").write_text(
        json.dumps(index, ensure_ascii=False),
        encoding="utf-8",
    )
    return index


def load_doc_index(index_dir: str | None = None) -> dict:
    path = Path(index_dir or settings.rag_index_dir) / "doc_index.json"
    if not path.exists():
        return build_doc_index()
    return json.loads(path.read_text(encoding="utf-8"))


def _cosine_similarity(query_vector: dict[str, float], doc_vector: dict[str, float]) -> float:
    if not query_vector or not doc_vector:
        return 0.0
    return sum(query_vector.get(token, 0.0) * doc_vector.get(token, 0.0) for token in query_vector)


def _metadata_boost(query: str, chunk: dict) -> float:
    query_terms = set(_tokenize(query))
    filename_terms = set(_tokenize(chunk.get("filename", "")))
    doc_title_terms = set(_tokenize(chunk.get("doc_title", "")))
    section_title_terms = set(_tokenize(chunk.get("section_title", "")))

    boost = 0.0
    if query_terms & filename_terms:
        boost += 0.20 * len(query_terms & filename_terms)
    if query_terms & doc_title_terms:
        boost += 0.25 * len(query_terms & doc_title_terms)
    if query_terms & section_title_terms:
        boost += 0.15 * len(query_terms & section_title_terms)

    query_text = query.lower()
    title_text = chunk.get("doc_title", "").lower()
    section_text = chunk.get("section_title", "").lower()
    if "公司" in query_text and ("企业概况" in title_text or "公司定位" in section_text):
        boost += 0.5
    if "规则" in query_text and ("规则" in title_text or "规则" in section_text):
        boost += 0.4
    if "envios" in query_text and "envios" in title_text:
        boost += 0.5

    return boost


def vector_retrieve(query: str, top_k: int = 3) -> list[dict]:
    index = load_doc_index()
    query_vector = _vectorize_text(query, index["idf_map"])
    scored = []
    for chunk in index["chunks"]:
        score = _cosine_similarity(query_vector, chunk["vector"]) + _metadata_boost(query, chunk)
        if score > 0:
            scored.append(
                (
                    score,
                    {
                        "chunk_id": chunk["chunk_id"],
                        "path": chunk["path"],
                        "filename": chunk.get("filename"),
                        "doc_title": chunk.get("doc_title"),
                        "section_title": chunk.get("section_title"),
                        "content": chunk["content"],
                        "score": score,
                    },
                )
            )
    scored.sort(key=lambda item: item[0], reverse=True)
    return [item for _, item in scored[:top_k]]


def naive_retrieve(documents: list[dict], query: str, top_k: int = 3) -> list[dict]:
    chunks = chunk_documents(documents)
    idf_map = _compute_idf(chunks)
    query_vector = _vectorize_text(query, idf_map)
    scored = []
    for chunk in chunks:
        doc_vector = _vectorize_text(chunk["content"], idf_map)
        score = _cosine_similarity(query_vector, doc_vector)
        if score > 0:
            scored.append((score, chunk))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [doc for score, doc in scored[:top_k] if score > 0]
