from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from src.rag.chunker import chunk_documents
from src.rag.document_loader import load_documents, source_fingerprint
from src.rag.retriever import INDEX_SCHEMA_VERSION, build_doc_index
from src.config import settings


def _write_simple_pdf(path: Path, text: str) -> None:
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 18 Tf 72 720 Td ({escaped}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    payload = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(len(payload))
        payload.extend(f"{index} 0 obj\n".encode("ascii"))
        payload.extend(obj)
        payload.extend(b"\nendobj\n")
    xref_offset = len(payload)
    payload.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    payload.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        payload.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    payload.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode(
            "ascii"
        )
    )
    path.write_bytes(payload)


class MultimodalIngestionTests(unittest.TestCase):
    def test_registry_loads_markdown_pdf_and_captioned_image(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            (base / "guide.md").write_text("# Guide\n\n## Returns\n\nReturn policy text.", encoding="utf-8")
            _write_simple_pdf(base / "report.pdf", "Quarterly GMV Report")
            Image.new("RGB", (32, 20), color="white").save(base / "sales.png")
            (base / "sales.caption.txt").write_text(
                "Bar chart showing SP as the highest-GMV state.",
                encoding="utf-8",
            )

            with patch.object(settings, "rag_pdf_text_threshold", 1):
                documents = load_documents(tmpdir, strict=True)

        by_modality = {document["modality"]: document for document in documents}
        self.assertEqual(set(by_modality), {"text", "pdf", "image"})
        self.assertEqual(by_modality["pdf"]["blocks"][0]["page"], 1)
        normalized_pdf_text = re.sub(r"\s+", " ", by_modality["pdf"]["content"])
        self.assertIn("Quarterly GMV Report", normalized_pdf_text)
        self.assertIn("SP as the highest-GMV state", by_modality["image"]["content"])
        self.assertFalse(by_modality["image"]["metadata"]["requires_caption"])

    def test_chunker_preserves_source_modality_page_and_image_path(self):
        document = {
            "doc_id": "abc123",
            "path": "/tmp/report.pdf",
            "filename": "report.pdf",
            "mime_type": "application/pdf",
            "modality": "pdf",
            "title": "Annual Report",
            "blocks": [
                {
                    "block_id": "page_3_text",
                    "block_type": "text",
                    "content": "Revenue increased. " * 20,
                    "section_title": "Page 3",
                    "section_index": 2,
                    "page": 3,
                    "bbox": [0, 0, 100, 100],
                    "image_path": "/tmp/page-3.png",
                }
            ],
        }

        chunks = chunk_documents([document], chunk_size=120, chunk_overlap=20)

        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(chunk["page_start"] == 3 for chunk in chunks))
        self.assertTrue(all(chunk["modality"] == "pdf" for chunk in chunks))
        self.assertTrue(all(chunk["image_path"] == "/tmp/page-3.png" for chunk in chunks))
        self.assertIn("Document: Annual Report", chunks[0]["embedding_text"])
        self.assertEqual(
            [chunk["chunk_id"] for chunk in chunks],
            [chunk["chunk_id"] for chunk in chunk_documents([document], chunk_size=120, chunk_overlap=20)],
        )

    def test_source_fingerprint_changes_when_image_caption_changes(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            Image.new("RGB", (10, 10), color="white").save(base / "chart.png")
            sidecar = base / "chart.caption.txt"
            sidecar.write_text("First caption", encoding="utf-8")
            before = source_fingerprint(tmpdir)
            sidecar.write_text("Updated and longer caption", encoding="utf-8")
            after = source_fingerprint(tmpdir)

        self.assertNotEqual(before, after)

    def test_index_metadata_records_schema_and_modalities(self):
        with tempfile.TemporaryDirectory() as tmpdir, tempfile.TemporaryDirectory() as index_dir:
            base = Path(tmpdir)
            (base / "guide.md").write_text("# Guide\n\n## KPI\n\nGMV definition.", encoding="utf-8")
            Image.new("RGB", (12, 12), color="white").save(base / "chart.png")
            (base / "chart.caption.txt").write_text("GMV by state chart.", encoding="utf-8")

            def fake_embeddings(texts):
                return [[float(index + 1), 1.0, 0.5] for index, _ in enumerate(texts)]

            with patch("src.rag.retriever.embed_texts", side_effect=fake_embeddings):
                result = build_doc_index(docs_dir=tmpdir, index_dir=index_dir)

            metadata = json.loads(Path(result["chunks_path"]).read_text(encoding="utf-8"))

        self.assertEqual(metadata["schema_version"], INDEX_SCHEMA_VERSION)
        self.assertEqual(metadata["document_count"], 2)
        self.assertEqual(metadata["modality_counts"], {"image": 1, "text": 1})
        self.assertTrue(all("embedding_text" in chunk for chunk in metadata["chunks"]))


if __name__ == "__main__":
    unittest.main()
