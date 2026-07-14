from __future__ import annotations

import logging
import hashlib
import json
from pathlib import Path
from typing import Callable

from src.rag.document_models import RagDocument
from src.rag.loaders.image_loader import IMAGE_MIME_TYPES, load_image
from src.rag.loaders.markdown_loader import load_markdown
from src.rag.loaders.pdf_loader import load_pdf

logger = logging.getLogger(__name__)

Loader = Callable[[str | Path], RagDocument]

LOADERS: dict[str, Loader] = {
    ".md": load_markdown,
    ".pdf": load_pdf,
    **{suffix: load_image for suffix in IMAGE_MIME_TYPES},
}


def supported_extensions() -> set[str]:
    return set(LOADERS)


def _is_image_sidecar(path: Path) -> bool:
    return path.name.endswith((".caption.txt", ".ocr.txt"))


def source_fingerprint(docs_dir: str) -> str:
    base = Path(docs_dir)
    if not base.exists():
        return hashlib.sha256(b"[]").hexdigest()
    entries = []
    for path in sorted(item for item in base.rglob("*") if item.is_file()):
        if path.suffix.lower() not in LOADERS and not _is_image_sidecar(path):
            continue
        stat = path.stat()
        entries.append(
            {
                "path": str(path.relative_to(base)),
                "size": stat.st_size,
                "mtime_ns": stat.st_mtime_ns,
            }
        )
    payload = json.dumps(entries, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def load_documents(docs_dir: str, *, strict: bool = False) -> list[dict]:
    base = Path(docs_dir)
    if not base.exists():
        return []

    documents = []
    for path in sorted(item for item in base.rglob("*") if item.is_file()):
        if _is_image_sidecar(path):
            continue
        loader = LOADERS.get(path.suffix.lower())
        if loader is None:
            continue
        try:
            documents.append(loader(path))
        except Exception:
            if strict:
                raise
            logger.exception("Failed to load RAG document: %s", path)
    return documents
