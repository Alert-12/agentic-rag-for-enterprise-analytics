from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, TypedDict


class DocumentBlock(TypedDict, total=False):
    block_id: str
    block_type: str
    content: str
    section_title: str
    section_index: int
    page: int | None
    bbox: list[float] | None
    image_path: str | None
    metadata: dict[str, Any]


class RagDocument(TypedDict, total=False):
    doc_id: str
    path: str
    filename: str
    mime_type: str
    modality: str
    title: str
    content: str
    blocks: list[DocumentBlock]
    metadata: dict[str, Any]


def file_sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for piece in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(piece)
    return digest.hexdigest()


def make_document(
    path: str | Path,
    *,
    mime_type: str,
    modality: str,
    title: str,
    content: str,
    blocks: list[DocumentBlock],
    metadata: dict[str, Any] | None = None,
) -> RagDocument:
    source_path = Path(path).resolve()
    return {
        "doc_id": file_sha256(source_path),
        "path": str(source_path),
        "filename": source_path.name,
        "mime_type": mime_type,
        "modality": modality,
        "title": title.strip() or source_path.stem,
        "content": content,
        "blocks": blocks,
        "metadata": metadata or {},
    }
