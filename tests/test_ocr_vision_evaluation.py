from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from src.config import settings
from src.rag.evaluation import evaluate_retrieval
from src.rag.image_enrichment import enrich_image
from src.rag.loaders.pdf_loader import load_pdf
from src.rag.ocr_client import extract_text_with_tesseract
from src.rag.pdf_renderer import render_pdf_page
from src.rag.vision_client import describe_image
from tests.test_multimodal_ingestion import _write_simple_pdf


class OcrVisionEvaluationTests(unittest.TestCase):
    def test_tesseract_ocr_returns_text_when_command_is_available(self):
        completed = SimpleNamespace(stdout="订单 GMV\n")
        with patch("src.rag.ocr_client.shutil.which", return_value="/usr/bin/tesseract"), patch(
            "src.rag.ocr_client.subprocess.run",
            return_value=completed,
        ) as mock_run:
            result = extract_text_with_tesseract("/tmp/page.png", languages="chi_sim+eng")

        self.assertEqual(result, "订单 GMV")
        self.assertIn("chi_sim+eng", mock_run.call_args.args[0])

    def test_vision_description_uses_base64_and_cache(self):
        response = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="OCR_TEXT: GMV\nVISUAL_DESCRIPTION: bar chart"))]
        )
        client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **kwargs: response)
            )
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            image_path = Path(tmpdir) / "chart.png"
            Image.new("RGB", (16, 16), color="white").save(image_path)
            with patch.object(settings, "rag_assets_dir", str(Path(tmpdir) / "assets")), patch.object(
                settings,
                "rag_enable_vision",
                True,
            ), patch("src.rag.vision_client._vision_client", return_value=client):
                first = describe_image(image_path)
                second = describe_image(image_path)

            cache_files = list((Path(tmpdir) / "assets" / "vision_cache").glob("*.json"))

        self.assertIn("bar chart", first["content"])
        self.assertEqual(first, second)
        self.assertEqual(len(cache_files), 1)

    def test_image_enrichment_falls_back_from_local_ocr_to_vision(self):
        with patch("src.rag.image_enrichment.extract_text_with_tesseract", return_value=None), patch.object(
            settings,
            "rag_enable_vision",
            True,
        ), patch(
            "src.rag.image_enrichment.describe_image",
            return_value={"content": "OCR_TEXT: SP\nVISUAL_DESCRIPTION: state chart"},
        ):
            result = enrich_image("/tmp/chart.png")

        self.assertEqual(result["extraction_methods"], ["vision"])
        self.assertFalse(result["requires_human_review"])

    def test_pdf_loader_adds_visual_block_for_low_text_page(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "scan.pdf"
            page_image = Path(tmpdir) / "page.png"
            _write_simple_pdf(pdf_path, "tiny")
            Image.new("RGB", (20, 20), color="white").save(page_image)
            with patch.object(settings, "rag_pdf_text_threshold", 100), patch(
                "src.rag.loaders.pdf_loader.render_pdf_page",
                return_value=page_image,
            ), patch(
                "src.rag.loaders.pdf_loader.enrich_image",
                return_value={
                    "content": "LOCAL_OCR_TEXT:\nScanned invoice",
                    "extraction_methods": ["tesseract"],
                    "requires_human_review": False,
                    "errors": [],
                },
            ):
                document = load_pdf(pdf_path)

        visual_blocks = [block for block in document["blocks"] if block["block_type"] == "image"]
        self.assertEqual(len(visual_blocks), 1)
        self.assertEqual(visual_blocks[0]["page"], 1)
        self.assertIn("Scanned invoice", visual_blocks[0]["content"])
        self.assertFalse(document["metadata"]["requires_ocr"])

    def test_pdftoppm_renderer_creates_page_png(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = Path(tmpdir) / "page.pdf"
            output_dir = Path(tmpdir) / "assets"
            _write_simple_pdf(pdf_path, "Rendered PDF page")

            image_path = render_pdf_page(pdf_path, 1, output_dir=output_dir, dpi=72)
            with Image.open(image_path) as image:
                size = image.size

        self.assertTrue(image_path.name.endswith("page_0001.png"))
        self.assertGreater(size[0], 0)
        self.assertGreater(size[1], 0)

    def test_multimodal_evaluation_reports_source_page_and_abstention(self):
        rows = [
            {
                "id": "pdf",
                "question": "Which state leads?",
                "expected_sources": ["report.pdf"],
                "expected_pages": [12],
                "expected_modalities": ["pdf"],
                "expected_block_types": ["table"],
            },
            {
                "id": "unsupported",
                "question": "Unknown private data",
                "should_retrieve": False,
            },
        ]

        def retrieve(question: str, top_k: int):
            if "Unknown" in question:
                return [{"path": "/kb/other.md", "score": 0.2}]
            return [
                {
                    "path": "/kb/report.pdf",
                    "page_start": 12,
                    "page_end": 12,
                    "modality": "pdf",
                    "block_type": "table",
                    "score": 0.91,
                }
            ]

        result = evaluate_retrieval(rows, retrieve, top_k=3, min_score=0.5)
        metrics = result["metrics"]

        self.assertEqual(metrics["document_hit@1"], 1.0)
        self.assertEqual(metrics["page_hit@1"], 1.0)
        self.assertEqual(metrics["modality_hit@1"], 1.0)
        self.assertEqual(metrics["block_type_hit@1"], 1.0)
        self.assertEqual(metrics["mrr"], 1.0)
        self.assertEqual(metrics["abstention_accuracy"], 1.0)


if __name__ == "__main__":
    unittest.main()
