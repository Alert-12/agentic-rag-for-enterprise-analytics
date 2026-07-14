from __future__ import annotations

import json
import unittest

from src.graph.state import assert_json_native, create_initial_state
from src.graph.subgraphs.document_qa import (
    build_document_qa_subgraph,
    verify_citations,
)
from src.schemas import KnowledgeSearchResult, StructuredError
from tests.graph.subgraphs.fakes import (
    FakeGeneration,
    FakeKnowledgeService,
    knowledge_hit,
    make_services,
)


def doc_state():
    state = create_initial_state("GMV 是什么？", run_id="doc-test")
    state.update({
        "normalized_question": "GMV 是什么？",
        "route": "doc_qa",
        "route_confidence": 1.0,
        "route_decision": {"label": "doc_qa", "confidence": 1.0},
    })
    return state


class DocumentQASubgraphTests(unittest.TestCase):
    def invoke(self, *, knowledge=None, generation=None):
        services = make_services(knowledge=knowledge or FakeKnowledgeService())
        graph = build_document_qa_subgraph(services, generation or FakeGeneration())
        return graph.invoke(doc_state())

    def test_normal_retrieval_and_grounded_answer(self):
        knowledge = FakeKnowledgeService()
        generation = FakeGeneration()
        state = self.invoke(knowledge=knowledge, generation=generation)
        self.assertTrue(state["result"]["ok"])
        self.assertEqual(state["retrieval_method"], "embedding_faiss")
        self.assertEqual(len(knowledge.calls), 1)
        self.assertEqual([call[0] for call in generation.calls], ["generate_grounded_answer"])

    def test_lexical_fallback_is_preserved_and_reported(self):
        response = KnowledgeSearchResult(
            ok=True,
            hits=[knowledge_hit()],
            retrieval_method="lexical_tfidf",
            fallback_used=True,
            error=StructuredError(
                code="PRIMARY_RETRIEVAL_FAILED", message="fallback", stage="knowledge_retrieval"
            ),
        )
        state = self.invoke(knowledge=FakeKnowledgeService(response))
        self.assertEqual(state["retrieval_method"], "lexical_tfidf")
        self.assertTrue(state["retrieval_fallback_used"])
        self.assertEqual(state["warnings"][0]["code"], "RETRIEVAL_FALLBACK_USED")

    def test_empty_hits_abstain_without_model_call(self):
        generation = FakeGeneration()
        response = KnowledgeSearchResult(ok=True, hits=[])
        state = self.invoke(knowledge=FakeKnowledgeService(response), generation=generation)
        self.assertFalse(state["result"]["ok"])
        self.assertEqual(state["result"]["error_code"], "DOC_RETRIEVAL_EMPTY")
        self.assertEqual(state["branch_status"], "blocked")
        self.assertEqual(generation.calls, [])

    def test_retriever_error_is_not_empty_success(self):
        response = KnowledgeSearchResult(
            ok=False,
            error=StructuredError(
                code="KNOWLEDGE_RETRIEVAL_FAILED", message="failed", stage="knowledge_retrieval"
            ),
        )
        state = self.invoke(knowledge=FakeKnowledgeService(response))
        self.assertEqual(state["retrieval_status"], "error")
        self.assertEqual(state["result"]["error_code"], "KNOWLEDGE_RETRIEVAL_FAILED")

    def test_retriever_exception_is_structured(self):
        state = self.invoke(knowledge=FakeKnowledgeService(raises=RuntimeError("private")))
        self.assertEqual(state["errors"][0]["code"], "KNOWLEDGE_RETRIEVAL_FAILED")
        json.dumps(state, allow_nan=False)

    def test_answer_model_exception_preserves_evidence(self):
        state = self.invoke(generation=FakeGeneration(generate_grounded_answer=RuntimeError("down")))
        self.assertFalse(state["result"]["ok"])
        self.assertEqual(state["result"]["error_code"], "ANSWER_GENERATION_FAILED")
        self.assertEqual(len(state["doc_hits"]), 1)

    def test_citations_reference_retrieved_hits_and_do_not_invent_page(self):
        state = self.invoke()
        citation = state["citations"][0]
        self.assertTrue(citation["valid"])
        self.assertEqual(citation["chunk_id"], "chunk-1")
        self.assertNotIn("page", citation)

    def test_unknown_citation_is_marked_invalid(self):
        hits = [knowledge_hit().to_dict()]
        checked = verify_citations([{
            "source_ref": "knowledge://unknown.md",
            "document_id": "unknown",
            "chunk_id": "missing",
        }], hits)
        self.assertFalse(checked[0]["valid"])

    def test_subgraph_state_is_json_native_and_bounded(self):
        state = self.invoke()
        assert_json_native(state)
        encoded = json.dumps(state, ensure_ascii=False, allow_nan=False)
        self.assertNotIn("DataFrame", encoded)
        self.assertLessEqual(len(state["doc_hits"][0]["text"]), 1_200)

    def test_subgraph_has_explicit_entry_exit_and_no_loop(self):
        graph = build_document_qa_subgraph(make_services(), FakeGeneration())
        mermaid = graph.get_graph().draw_mermaid()
        self.assertIn("doc_prepare_query", mermaid)
        self.assertIn("doc_finalize", mermaid)
        self.assertNotIn("legacy_doc_qa", mermaid)


if __name__ == "__main__":
    unittest.main()
