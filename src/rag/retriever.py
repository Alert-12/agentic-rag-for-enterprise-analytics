from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from src.config import settings
from src.rag.chunker import chunk_documents
from src.rag.document_loader import load_documents, source_fingerprint
from src.rag.embedding_client import embed_query, embed_texts
from src.rag.faiss_store import build_faiss_index, load_faiss_index, save_faiss_index, search_faiss

INDEX_SCHEMA_VERSION = 3


def _ingestion_config() -> dict:
    return {
        "vision_enabled": settings.rag_enable_vision,
        "vision_model": settings.qwen_vision_model if settings.rag_enable_vision else None,
        "pdf_render_dpi": settings.rag_pdf_render_dpi,
        "pdf_text_threshold": settings.rag_pdf_text_threshold,
        "max_pdf_pages": settings.rag_max_pdf_pages,
        "ocr_languages": settings.rag_ocr_languages,
    }


def _tokenize(text: str) -> list[str]:
    normalized = text.lower()
    ascii_tokens = re.findall(r"[a-z0-9_]+", normalized)
    cjk_tokens = re.findall(r"[\u4e00-\u9fff]{1,4}", normalized)
    return ascii_tokens + cjk_tokens


def _metadata_boost(query: str, chunk: dict) -> float:
    query_terms = set(_tokenize(query))
    filename_terms = set(_tokenize(chunk.get("filename", "")))
    doc_title_terms = set(_tokenize(chunk.get("doc_title", "")))
    section_title_terms = set(_tokenize(chunk.get("section_title", "")))

    boost = 0.0
    if query_terms & filename_terms:
        boost += 0.10 * len(query_terms & filename_terms)
    if query_terms & doc_title_terms:
        boost += 0.14 * len(query_terms & doc_title_terms)
    if query_terms & section_title_terms:
        boost += 0.10 * len(query_terms & section_title_terms)

    query_text = query.lower()
    title_text = chunk.get("doc_title", "").lower()
    section_text = chunk.get("section_title", "").lower()
    content_text = chunk.get("content", "").lower()

    if "公司" in query_text and ("企业概况" in title_text or "公司定位" in section_text):
        boost += 0.35
    if "规则" in query_text and ("规则" in title_text or "规则" in section_text):
        boost += 0.28
    if "envios" in query_text and "envios" in title_text:
        boost += 0.40
    if "定义" in query_text and ("定义" in section_text or "what is" in section_text):
        boost += 0.22
    if "gmv" in query_text and "gmv" in content_text:
        boost += 0.18

    return boost


def _lexical_overlap_bonus(query: str, chunk: dict) -> float:
    query_tokens = Counter(_tokenize(query))
    chunk_tokens = Counter(_tokenize(chunk.get("content", "")))
    if not query_tokens or not chunk_tokens:
        return 0.0

    overlap = sum(min(query_tokens[token], chunk_tokens[token]) for token in query_tokens)
    return min(0.25, overlap * 0.03)


def build_doc_index(docs_dir: str | None = None, index_dir: str | None = None) -> dict:
    effective_docs_dir = docs_dir or settings.docs_dir
    documents = load_documents(effective_docs_dir)
    chunks = chunk_documents(
        documents,
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
    )
    if not chunks:
        raise ValueError(f"No indexable RAG content found under: {effective_docs_dir}")
    embeddings = embed_texts([chunk["embedding_text"] for chunk in chunks])
    index = build_faiss_index(embeddings)

    output_dir = Path(index_dir or settings.rag_index_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    metadata = {
        "schema_version": INDEX_SCHEMA_VERSION,
        "embedding_model": settings.qwen_embedding_model,
        "chunk_size": settings.rag_chunk_size,
        "chunk_overlap": settings.rag_chunk_overlap,
        "embedding_dimension": len(embeddings[0]) if embeddings else 0,
        "source_fingerprint": source_fingerprint(effective_docs_dir),
        "ingestion_config": _ingestion_config(),
        "document_count": len(documents),
        "modality_counts": dict(Counter(chunk.get("modality", "text") for chunk in chunks)),
        "chunks": chunks,
    }

    (output_dir / "chunks.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    save_faiss_index(index, str(output_dir / "doc_chunks.faiss"))

    return {
        "chunks": chunks,
        "embedding_dimension": metadata["embedding_dimension"],
        "faiss_index_path": str(output_dir / "doc_chunks.faiss"),
        "chunks_path": str(output_dir / "chunks.json"),
    }


def _metadata_is_current(metadata: dict, docs_dir: str) -> bool:
    return (
        metadata.get("schema_version") == INDEX_SCHEMA_VERSION
        and metadata.get("embedding_model") == settings.qwen_embedding_model
        and metadata.get("chunk_size") == settings.rag_chunk_size
        and metadata.get("chunk_overlap") == settings.rag_chunk_overlap
        and metadata.get("source_fingerprint") == source_fingerprint(docs_dir)
        and metadata.get("ingestion_config") == _ingestion_config()
    )


def load_chunks_metadata(index_dir: str | None = None, docs_dir: str | None = None) -> dict:
    return load_doc_index(index_dir=index_dir, docs_dir=docs_dir)["metadata"]


def load_doc_index(index_dir: str | None = None, docs_dir: str | None = None) -> dict:
    base_dir = Path(index_dir or settings.rag_index_dir)
    effective_docs_dir = docs_dir or settings.docs_dir
    metadata_path = base_dir / "chunks.json"
    faiss_path = base_dir / "doc_chunks.faiss"
    if not metadata_path.exists() or not faiss_path.exists():
        build_doc_index(docs_dir=effective_docs_dir, index_dir=index_dir)

    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if not _metadata_is_current(metadata, effective_docs_dir):
        build_doc_index(docs_dir=effective_docs_dir, index_dir=index_dir)
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    index = load_faiss_index(str(faiss_path))
    return {"metadata": metadata, "index": index}


def vector_retrieve(query: str, top_k: int = 3, candidate_multiplier: int = 4) -> list[dict]:
    loaded = load_doc_index()
    metadata = loaded["metadata"]
    index = loaded["index"]
    chunks = metadata["chunks"]

    candidate_k = min(len(chunks), max(top_k, top_k * candidate_multiplier))
    query_vector = embed_query(query)
    scores, indices = search_faiss(index, query_vector, candidate_k)

    reranked = []
    for semantic_score, idx in zip(scores, indices):
        if idx < 0 or idx >= len(chunks):
            continue
        chunk = chunks[idx]
        final_score = float(semantic_score) + _metadata_boost(query, chunk) + _lexical_overlap_bonus(query, chunk)
        reranked.append(
            {
                "chunk_id": chunk["chunk_id"],
                "path": chunk["path"],
                "filename": chunk.get("filename"),
                "doc_title": chunk.get("doc_title"),
                "section_title": chunk.get("section_title"),
                "mime_type": chunk.get("mime_type"),
                "modality": chunk.get("modality", "text"),
                "block_type": chunk.get("block_type", "text"),
                "page_start": chunk.get("page_start"),
                "page_end": chunk.get("page_end"),
                "bbox": chunk.get("bbox"),
                "image_path": chunk.get("image_path"),
                "content": chunk["content"],
                "semantic_score": float(semantic_score),
                "score": final_score,
            }
        )

    reranked.sort(key=lambda item: item["score"], reverse=True)
    return reranked[:top_k]
