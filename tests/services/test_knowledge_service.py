from __future__ import annotations

import json
import unittest
from pathlib import Path

from src.schemas import KnowledgeSearchRequest
from src.services import KnowledgeService


class KnowledgeServiceTests(unittest.TestCase):
    def build_service(self, *, vector=None, loader=None, lexical=None):
        return KnowledgeService(
            vector_retriever=vector or (lambda query, top_k: []),
            document_loader=loader or (lambda path: []),
            lexical_retriever=lexical or (lambda documents, query, top_k: []),
            docs_dir="/private/knowledge",
        )

    def test_vector_result_is_structured_and_keeps_legacy_payload(self):
        raw_hit = {
            "chunk_id": "c1",
            "path": "/private/knowledge/kpi.md",
            "filename": "kpi.md",
            "doc_title": "KPI",
            "section_title": "GMV",
            "page_start": 2,
            "content": "GMV definition",
            "score": 0.91,
            "modality": "text",
        }
        service = self.build_service(vector=lambda query, top_k: [raw_hit])

        result = service.search(KnowledgeSearchRequest("GMV", top_k=1))

        self.assertTrue(result.ok)
        self.assertFalse(result.fallback_used)
        self.assertEqual(result.hits[0].source_ref, "knowledge://kpi.md")
        self.assertEqual(result.hits[0].to_legacy_dict()["path"], raw_hit["path"])
        serialized = result.to_json()
        self.assertNotIn("/private/knowledge", serialized)
        json.loads(serialized)

    def test_vector_error_uses_lexical_fallback_and_reports_primary_error(self):
        def fail_vector(query, top_k):
            raise RuntimeError("embedding unavailable")

        service = self.build_service(
            vector=fail_vector,
            loader=lambda path: [{"path": "kpi.md", "content": "GMV"}],
            lexical=lambda documents, query, top_k: [
                {"path": "/private/kpi.md", "filename": "kpi.md", "content": "GMV", "score": 0.4}
            ],
        )

        result = service.search(KnowledgeSearchRequest("GMV"))

        self.assertTrue(result.ok)
        self.assertTrue(result.fallback_used)
        self.assertEqual(result.retrieval_method, "lexical_tfidf")
        self.assertEqual(result.error.code, "PRIMARY_RETRIEVAL_FAILED")

    def test_both_retrievers_failing_is_not_empty_success(self):
        def fail(*args, **kwargs):
            raise RuntimeError("failed")

        result = self.build_service(vector=fail, loader=fail, lexical=fail).search(
            KnowledgeSearchRequest("GMV")
        )

        self.assertFalse(result.ok)
        self.assertEqual(result.error.code, "KNOWLEDGE_RETRIEVAL_FAILED")

    def test_empty_vector_result_is_success(self):
        result = self.build_service().search(KnowledgeSearchRequest("unknown"))
        self.assertTrue(result.ok)
        self.assertEqual(result.hits, [])

    def test_invalid_top_k_does_not_call_retriever(self):
        called = []
        service = self.build_service(vector=lambda *args, **kwargs: called.append(True))
        result = service.search(KnowledgeSearchRequest("GMV", top_k=0))
        self.assertFalse(result.ok)
        self.assertEqual(result.error.code, "INVALID_TOP_K")
        self.assertEqual(called, [])

    def test_image_metadata_uses_safe_reference(self):
        service = self.build_service(
            vector=lambda query, top_k: [{
                "path": "/private/doc.pdf",
                "filename": "doc.pdf",
                "image_path": "/private/pages/page-1.png",
                "content": "chart",
            }]
        )
        payload = service.search(KnowledgeSearchRequest("chart")).to_dict()
        self.assertEqual(payload["hits"][0]["metadata"]["image_ref"], "knowledge-image://page-1.png")
        self.assertNotIn("/private", json.dumps(payload))


if __name__ == "__main__":
    unittest.main()
