from __future__ import annotations

from pathlib import Path

from PIL import Image

from src.config import settings
from src.rag.document_models import DocumentBlock, RagDocument, make_document
from src.rag.image_enrichment import enrich_image


IMAGE_MIME_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}


def _load_sidecar_text(path: Path) -> tuple[str, str | None]:
    candidates = [
        path.with_name(f"{path.stem}.caption.txt"),
        path.with_name(f"{path.stem}.ocr.txt"),
    ]
    contents = []
    used = []
    for candidate in candidates:
        if candidate.exists():
            contents.append(candidate.read_text(encoding="utf-8").strip())
            used.append(candidate.name)
    return "\n\n".join(item for item in contents if item), ", ".join(used) or None


def load_image(path: str | Path) -> RagDocument:
    source_path = Path(path)
    if source_path.stat().st_size > settings.rag_max_image_bytes:
        raise ValueError(
            f"Image exceeds RAG_MAX_IMAGE_BYTES ({settings.rag_max_image_bytes}): {source_path}"
        )
    sidecar_text, sidecar_name = _load_sidecar_text(source_path)
    with Image.open(source_path) as image:
        width, height = image.size
        image_format = image.format or source_path.suffix.lstrip(".").upper()
        image_mode = image.mode

    enrichment = enrich_image(
        source_path,
        context=f"Standalone knowledge-base image: {source_path.name}",
        sidecar_text=sidecar_text,
    )
    description = (
        f"Image file: {source_path.name}\n"
        f"Dimensions: {width} x {height}\n"
        f"Format: {image_format}\n"
        + (
            f"Extracted content:\n{enrichment['content']}"
            if enrichment["content"]
            else "Extracted content: unavailable"
        )
    )
    blocks: list[DocumentBlock] = [
        {
            "block_id": "image_0",
            "block_type": "image",
            "content": description,
            "section_title": source_path.stem,
            "section_index": 0,
            "page": None,
            "bbox": [0.0, 0.0, float(width), float(height)],
            "image_path": str(source_path.resolve()),
            "metadata": {
                "sidecar": sidecar_name,
                "extraction_methods": enrichment["extraction_methods"],
                "requires_human_review": enrichment["requires_human_review"],
            },
        }
    ]
    return make_document(
        source_path,
        mime_type=IMAGE_MIME_TYPES[source_path.suffix.lower()],
        modality="image",
        title=source_path.stem,
        content=description,
        blocks=blocks,
        metadata={
            "width": width,
            "height": height,
            "format": image_format,
            "mode": image_mode,
            "sidecar": sidecar_name,
            "extraction_methods": enrichment["extraction_methods"],
            "requires_caption": enrichment["requires_human_review"],
            "requires_human_review": enrichment["requires_human_review"],
            "enrichment_errors": enrichment["errors"],
        },
    )
