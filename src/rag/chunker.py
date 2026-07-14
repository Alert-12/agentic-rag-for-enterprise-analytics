from __future__ import annotations

import hashlib
import re
from pathlib import Path


def _legacy_blocks(document: dict) -> list[dict]:
    content = document.get("content", "")
    title = document.get("title") or document.get("doc_title") or Path(document.get("path", "document")).stem
    blocks = []
    for section_index, section in enumerate(re.split(r"\n(?=#)", content)):
        section = section.strip()
        if not section:
            continue
        heading_match = re.match(r"^#+\s+(.+)$", section, flags=re.MULTILINE)
        section_title = heading_match.group(1).strip() if heading_match else title
        body = section[heading_match.end() :].strip() if heading_match else section
        if not body:
            continue
        blocks.append(
            {
                "block_id": f"section_{section_index}",
                "block_type": "text",
                "content": section,
                "section_title": section_title,
                "section_index": section_index,
                "page": None,
                "bbox": None,
                "image_path": None,
            }
        )
    return blocks


def _find_semantic_end(text: str, start: int, hard_end: int) -> int:
    if hard_end >= len(text):
        return len(text)
    minimum_end = start + max(1, (hard_end - start) // 2)
    window = text[minimum_end:hard_end]
    candidates = []
    for separator in ["\n\n", "\n", "。", "！", "？", ". ", "! ", "? ", "; "]:
        position = window.rfind(separator)
        if position >= 0:
            candidates.append(minimum_end + position + len(separator))
    return max(candidates) if candidates else hard_end


def _split_text(text: str, chunk_size: int, chunk_overlap: int) -> list[tuple[int, int, str]]:
    pieces = []
    start = 0
    while start < len(text):
        hard_end = min(start + chunk_size, len(text))
        end = _find_semantic_end(text, start, hard_end)
        piece = text[start:end].strip()
        if piece:
            pieces.append((start, end, piece))
        if end >= len(text):
            break
        start = max(start + 1, end - chunk_overlap)
    return pieces


def _document_id(document: dict) -> str:
    if document.get("doc_id"):
        return str(document["doc_id"])
    identity = f"{document.get('path', '')}\n{document.get('content', '')}"
    return hashlib.sha256(identity.encode("utf-8")).hexdigest()


def _embedding_text(
    *,
    title: str,
    section_title: str,
    page: int | None,
    block_type: str,
    content: str,
) -> str:
    metadata = [f"Document: {title}", f"Section: {section_title}", f"Content type: {block_type}"]
    if page is not None:
        metadata.append(f"Page: {page}")
    return "\n".join(metadata) + "\n\n" + content


def chunk_documents(
    documents: list[dict],
    *,
    chunk_size: int = 800,
    chunk_overlap: int = 120,
) -> list[dict]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive.")
    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError("chunk_overlap must be between 0 and chunk_size - 1.")

    chunks = []
    for document in documents:
        path = str(document.get("path", ""))
        filename = document.get("filename") or Path(path).name
        doc_id = _document_id(document)
        doc_title = document.get("title") or document.get("doc_title") or filename
        modality = document.get("modality", "text")
        mime_type = document.get("mime_type", "text/plain")
        blocks = document.get("blocks") or _legacy_blocks(document)

        for block_index, block in enumerate(blocks):
            content = str(block.get("content", "")).strip()
            if not content:
                continue
            block_type = str(block.get("block_type", "text"))
            section_title = str(block.get("section_title") or doc_title)
            section_index = int(block.get("section_index", block_index))
            page = block.get("page")
            pieces = _split_text(content, chunk_size, chunk_overlap)

            for piece_index, (start, end, piece) in enumerate(pieces):
                identity = f"{doc_id}:{block.get('block_id', block_index)}:{start}:{end}"
                chunk_id = "chunk_" + hashlib.sha1(identity.encode("utf-8")).hexdigest()[:20]
                chunks.append(
                    {
                        "chunk_id": chunk_id,
                        "doc_id": doc_id,
                        "path": path,
                        "filename": filename,
                        "mime_type": mime_type,
                        "modality": modality,
                        "doc_title": doc_title,
                        "section_title": section_title,
                        "section_index": section_index,
                        "block_id": block.get("block_id", f"block_{block_index}"),
                        "block_type": block_type,
                        "block_index": block_index,
                        "piece_index": piece_index,
                        "page_start": page,
                        "page_end": page,
                        "bbox": block.get("bbox"),
                        "image_path": block.get("image_path"),
                        "start_char": start,
                        "end_char": end,
                        "content": piece,
                        "embedding_text": _embedding_text(
                            title=doc_title,
                            section_title=section_title,
                            page=page,
                            block_type=block_type,
                            content=piece,
                        ),
                    }
                )

    return chunks
