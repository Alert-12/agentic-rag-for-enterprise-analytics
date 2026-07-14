from __future__ import annotations

import re
from pathlib import Path

from src.rag.document_models import DocumentBlock, RagDocument, make_document


def load_markdown(path: str | Path) -> RagDocument:
    source_path = Path(path)
    content = source_path.read_text(encoding="utf-8")
    title_match = re.search(r"^#\s+(.+)$", content, flags=re.MULTILINE)
    title = title_match.group(1).strip() if title_match else source_path.stem
    sections = re.split(r"\n(?=#)", content)
    blocks: list[DocumentBlock] = []

    for section_index, section in enumerate(sections):
        section = section.strip()
        if not section:
            continue
        heading_match = re.match(r"^(#+)\s+(.+)$", section, flags=re.MULTILINE)
        section_title = heading_match.group(2).strip() if heading_match else title
        body = section[heading_match.end() :].strip() if heading_match else section
        if not body:
            continue
        block_content = f"{heading_match.group(0)}\n\n{body}" if heading_match else body
        blocks.append(
            {
                "block_id": f"section_{section_index}",
                "block_type": "text",
                "content": block_content,
                "section_title": section_title,
                "section_index": section_index,
                "page": None,
                "bbox": None,
                "image_path": None,
            }
        )

    return make_document(
        source_path,
        mime_type="text/markdown",
        modality="text",
        title=title,
        content=content,
        blocks=blocks,
    )
