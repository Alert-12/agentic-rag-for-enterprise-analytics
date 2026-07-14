from __future__ import annotations

import logging
from pathlib import Path

from src.config import settings
from src.rag.ocr_client import extract_text_with_tesseract
from src.rag.vision_client import describe_image

logger = logging.getLogger(__name__)


def enrich_image(
    image_path: str | Path,
    *,
    context: str = "",
    sidecar_text: str = "",
) -> dict:
    parts = []
    methods = []
    errors = []

    if sidecar_text.strip():
        parts.append(f"SIDECAR_TEXT:\n{sidecar_text.strip()}")
        methods.append("sidecar")
    else:
        ocr_text = extract_text_with_tesseract(image_path)
        if ocr_text:
            parts.append(f"LOCAL_OCR_TEXT:\n{ocr_text}")
            methods.append("tesseract")

        if settings.rag_enable_vision:
            try:
                vision = describe_image(image_path, context=context)
                if vision.get("content"):
                    parts.append(vision["content"])
                    methods.append("vision")
            except Exception as exc:
                logger.exception("Vision enrichment failed for image: %s", image_path)
                errors.append(str(exc))

    return {
        "content": "\n\n".join(parts).strip(),
        "extraction_methods": methods,
        "requires_human_review": not bool(parts),
        "errors": errors,
    }
