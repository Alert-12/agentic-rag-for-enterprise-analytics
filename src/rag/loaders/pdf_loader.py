from __future__ import annotations

from pathlib import Path
from typing import Any
import logging
import re

from src.config import settings
from src.rag.document_models import DocumentBlock, RagDocument, make_document
from src.rag.image_enrichment import enrich_image
from src.rag.pdf_renderer import render_pdf_page

logger = logging.getLogger(__name__)


def _require_pdfplumber():
    try:
        import pdfplumber
    except ModuleNotFoundError as exc:
        raise ModuleNotFoundError(
            "PDF ingestion requires pdfplumber. Install project requirements before rebuilding the RAG index."
        ) from exc
    return pdfplumber


def _markdown_table(rows: list[list[Any] | None]) -> str:
    normalized = [
        [str(cell).replace("\n", " ").strip() if cell is not None else "" for cell in row]
        for row in rows
        if row
    ]
    if not normalized:
        return ""
    width = max(len(row) for row in normalized)
    normalized = [row + [""] * (width - len(row)) for row in normalized]
    header = normalized[0]
    body = normalized[1:]
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join("---" for _ in header) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in body)
    return "\n".join(lines)


def load_pdf(path: str | Path) -> RagDocument:
    pdfplumber = _require_pdfplumber()
    source_path = Path(path)
    blocks: list[DocumentBlock] = []
    page_texts = []
    pages_without_text = []
    unresolved_ocr_pages = []
    rendered_pages = []
    extraction_methods = set()

    with pdfplumber.open(source_path) as pdf:
        metadata = pdf.metadata or {}
        title = str(metadata.get("Title") or source_path.stem).strip()
        if len(pdf.pages) > settings.rag_max_pdf_pages:
            raise ValueError(
                f"PDF has {len(pdf.pages)} pages, exceeding RAG_MAX_PDF_PAGES ({settings.rag_max_pdf_pages})."
            )
        for page_number, page in enumerate(pdf.pages, start=1):
            text = (page.extract_text(layout=True) or "").strip()
            visible_text_length = len(re.sub(r"\s+", "", text))
            needs_ocr = visible_text_length < settings.rag_pdf_text_threshold
            has_embedded_images = bool(getattr(page, "images", []))
            page_image_path = None
            if needs_ocr or (settings.rag_enable_vision and has_embedded_images):
                try:
                    page_image_path = render_pdf_page(source_path, page_number)
                    rendered_pages.append(page_number)
                except Exception:
                    logger.exception("Failed to render PDF page %s from %s", page_number, source_path)

            if text:
                extraction_methods.add("native_text")
                page_texts.append(text)
                blocks.append(
                    {
                        "block_id": f"page_{page_number}_text",
                        "block_type": "text",
                        "content": text,
                        "section_title": f"Page {page_number}",
                        "section_index": page_number - 1,
                        "page": page_number,
                        "bbox": [0.0, 0.0, float(page.width), float(page.height)],
                        "image_path": str(page_image_path) if page_image_path else None,
                        "metadata": {"extraction_methods": ["native_text"]},
                    }
                )
            if needs_ocr:
                pages_without_text.append(page_number)

            if page_image_path is not None:
                enrichment = enrich_image(
                    page_image_path,
                    context=f"PDF {title}, page {page_number}. Native text: {text[:600]}",
                )
                extraction_methods.update(enrichment["extraction_methods"])
                if enrichment["content"]:
                    enriched_content = enrichment["content"]
                    page_texts.append(enriched_content)
                    blocks.append(
                        {
                            "block_id": f"page_{page_number}_visual",
                            "block_type": "image",
                            "content": enriched_content,
                            "section_title": f"Page {page_number} Visual Content",
                            "section_index": page_number - 1,
                            "page": page_number,
                            "bbox": [0.0, 0.0, float(page.width), float(page.height)],
                            "image_path": str(page_image_path),
                            "metadata": {
                                "extraction_methods": enrichment["extraction_methods"],
                                "requires_human_review": enrichment["requires_human_review"],
                                "enrichment_errors": enrichment["errors"],
                            },
                        }
                    )
                else:
                    placeholder = (
                        f"Rendered PDF page {page_number}. OCR or visual description is unavailable; "
                        "manual review is required."
                    )
                    page_texts.append(placeholder)
                    blocks.append(
                        {
                            "block_id": f"page_{page_number}_visual_pending",
                            "block_type": "image",
                            "content": placeholder,
                            "section_title": f"Page {page_number} Visual Content",
                            "section_index": page_number - 1,
                            "page": page_number,
                            "bbox": [0.0, 0.0, float(page.width), float(page.height)],
                            "image_path": str(page_image_path),
                            "metadata": {
                                "extraction_methods": [],
                                "requires_human_review": True,
                                "enrichment_errors": enrichment["errors"],
                            },
                        }
                    )
                    if needs_ocr:
                        unresolved_ocr_pages.append(page_number)
            elif needs_ocr:
                unresolved_ocr_pages.append(page_number)

            for table_index, table in enumerate(page.extract_tables() or [], start=1):
                table_text = _markdown_table(table)
                if not table_text:
                    continue
                blocks.append(
                    {
                        "block_id": f"page_{page_number}_table_{table_index}",
                        "block_type": "table",
                        "content": table_text,
                        "section_title": f"Page {page_number} Table {table_index}",
                        "section_index": page_number - 1,
                        "page": page_number,
                        "bbox": None,
                        "image_path": None,
                        "metadata": {"table_index": table_index},
                    }
                )

        document_metadata = {
            "page_count": len(pdf.pages),
            "pages_without_text": pages_without_text,
            "unresolved_ocr_pages": sorted(set(unresolved_ocr_pages)),
            "rendered_pages": rendered_pages,
            "extraction_methods": sorted(extraction_methods),
            "requires_ocr": bool(unresolved_ocr_pages),
            "pdf_metadata": {str(key): str(value) for key, value in metadata.items() if value is not None},
        }

    return make_document(
        source_path,
        mime_type="application/pdf",
        modality="pdf",
        title=title,
        content="\n\n".join(page_texts),
        blocks=blocks,
        metadata=document_metadata,
    )
