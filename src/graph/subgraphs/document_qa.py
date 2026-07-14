from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph

from src.agents.analytics_agent import _contextual_search_query
from src.graph.state import AnalyticsGraphState
from src.graph.subgraphs.common import (
    compatibility_result,
    conversation_text,
    route_context,
    structured_error,
    warning,
)
from src.graph.trace import run_traced
from src.schemas import KnowledgeSearchRequest
from src.services.generation_service import GenerationError, GenerationService
from src.services.service_container import ServiceContainer


DOC_PREPARE = "doc_prepare_query"
DOC_RETRIEVE = "doc_retrieve_documents"
DOC_EVALUATE = "doc_evaluate_retrieval"
DOC_GENERATE = "doc_generate_grounded_answer"
DOC_ABSTAIN = "doc_abstain"
DOC_CITATIONS = "doc_verify_citations"
DOC_FINALIZE = "doc_finalize"


def build_retrieval_citations(hits: list[dict[str, Any]], limit: int = 5) -> list[dict[str, Any]]:
    citations = []
    for hit in hits[:limit]:
        citation = {
            "source_ref": hit.get("source_ref"),
            "source_name": hit.get("source_name"),
            "document_id": hit.get("document_id"),
            "chunk_id": hit.get("chunk_id"),
            "citation_basis": "retrieval_evidence",
        }
        if hit.get("page") is not None:
            citation["page"] = hit["page"]
        citations.append(citation)
    return citations


def verify_citations(
    citations: list[dict[str, Any]], hits: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    valid_refs = {
        (hit.get("source_ref"), hit.get("document_id"), hit.get("chunk_id")) for hit in hits
    }
    verified = []
    for citation in citations[:5]:
        item = dict(citation)
        key = (item.get("source_ref"), item.get("document_id"), item.get("chunk_id"))
        item["valid"] = key in valid_refs
        if item.get("page") is None:
            item.pop("page", None)
        verified.append(item)
    return verified


class DocumentQANodes:
    def __init__(self, services: ServiceContainer, generation: GenerationService) -> None:
        self.services = services
        self.generation = generation

    def prepare_query(self, state):
        def action():
            context = conversation_text(state)
            query = _contextual_search_query(state["normalized_question"], context)
            return {
                "document_query": query,
                "branch_status": "running",
                "_trace_details": {"context_used": bool(context)},
            }
        return run_traced(DOC_PREPARE, state, action)

    def retrieve_documents(self, state):
        def action():
            try:
                response = self.services.knowledge.search(
                    KnowledgeSearchRequest(query=state["document_query"], top_k=3)
                )
            except Exception as exc:
                response = None
                error = structured_error(
                    "KNOWLEDGE_RETRIEVAL_FAILED",
                    "Knowledge retrieval failed.",
                    "DOCUMENT_RETRIEVAL",
                    retryable=True,
                    details={"exception_type": type(exc).__name__},
                )
            else:
                error = response.error.to_dict() if response.error and not response.ok else None

            if response is None or not response.ok:
                errors = [*(state.get("errors") or []), error or structured_error(
                    "KNOWLEDGE_RETRIEVAL_FAILED", "Knowledge retrieval failed.", "DOCUMENT_RETRIEVAL"
                )]
                return {
                    "doc_hits": [],
                    "retrieval_status": "error",
                    "errors": errors,
                    "branch_status": "error",
                    "_trace_status": "error",
                    "_trace_details": {"hit_count": 0, "error_code": errors[-1]["code"]},
                }

            hits = [hit.to_dict(max_text_length=1_200) for hit in response.hits]
            warnings = list(state.get("warnings") or [])
            if response.fallback_used:
                warnings.append(warning(
                    "RETRIEVAL_FALLBACK_USED",
                    "Vector retrieval failed; lexical fallback was used.",
                    "DOCUMENT_RETRIEVAL",
                ))
            return {
                "doc_hits": hits,
                "retrieval_method": response.retrieval_method,
                "retrieval_fallback_used": response.fallback_used,
                "warnings": warnings,
                "_trace_details": {
                    "hit_count": len(hits),
                    "retrieval_method": response.retrieval_method,
                    "fallback_used": response.fallback_used,
                },
            }
        return run_traced(DOC_RETRIEVE, state, action)

    def evaluate_retrieval(self, state):
        def action():
            if state.get("retrieval_status") == "error":
                status = "error"
            elif state.get("doc_hits"):
                status = "sufficient"
            else:
                status = "insufficient"
            return {
                "retrieval_status": status,
                "branch_status": "running" if status == "sufficient" else "blocked",
                "_trace_details": {"retrieval_status": status, "hit_count": len(state.get("doc_hits") or [])},
            }
        return run_traced(DOC_EVALUATE, state, action)

    @staticmethod
    def retrieval_path(state):
        return "generate" if state.get("retrieval_status") == "sufficient" else "abstain"

    def generate_answer(self, state):
        def action():
            try:
                answer = self.generation.generate_grounded_answer(
                    question=state["normalized_question"],
                    doc_hits=state.get("doc_hits") or [],
                    conversation_context=conversation_text(state),
                    route_context=route_context(state),
                )
            except Exception as exc:
                code = exc.code if isinstance(exc, GenerationError) else "ANSWER_GENERATION_FAILED"
                errors = [*(state.get("errors") or []), structured_error(
                    code,
                    "Grounded answer generation failed.",
                    "ANSWER_GENERATION",
                    retryable=True,
                    details={"exception_type": type(exc).__name__},
                )]
                return {
                    "summary": None,
                    "errors": errors,
                    "branch_status": "error",
                    "_trace_status": "error",
                    "_trace_details": {"error_code": code, "model_called": True},
                }
            return {
                "summary": answer,
                "model_calls": [*(state.get("model_calls") or []), "grounded_answer"],
                "branch_status": "full_success",
                "_trace_details": {"model_called": True, "answer_generated": bool(answer)},
            }
        return run_traced(DOC_GENERATE, state, action)

    def abstain(self, state):
        def action():
            failed = state.get("retrieval_status") == "error"
            return {
                "summary": (
                    "知识检索暂时失败，当前无法基于可靠资料回答。"
                    if failed else "未检索到足够的知识库证据，当前无法可靠回答。"
                ),
                "branch_status": "error" if failed else "blocked",
                "_trace_status": "error" if failed else "ok",
                "_trace_details": {"reason": state.get("retrieval_status")},
            }
        return run_traced(DOC_ABSTAIN, state, action)

    def verify_citations(self, state):
        def action():
            candidates = build_retrieval_citations(state.get("doc_hits") or [])
            citations = verify_citations(candidates, state.get("doc_hits") or [])
            invalid = sum(not item["valid"] for item in citations)
            warnings = list(state.get("warnings") or [])
            if invalid:
                warnings.append(warning(
                    "INVALID_CITATION", "One or more citations do not match retrieved evidence.",
                    "CITATION_VALIDATION",
                ))
            return {
                "citations": citations,
                "warnings": warnings,
                "_trace_details": {"citation_count": len(citations), "invalid_count": invalid},
            }
        return run_traced(DOC_CITATIONS, state, action)

    def finalize(self, state):
        def action():
            result = compatibility_result(state, "doc_qa")
            status = state.get("branch_status") or "error"
            ok = status in {"full_success", "partial_success"}
            error_code = None
            if not ok:
                if state.get("errors"):
                    error_code = state["errors"][0]["code"]
                else:
                    error_code = "DOC_RETRIEVAL_EMPTY"
            result.update({
                "ok": ok,
                "doc_hits": state.get("doc_hits") or [],
                "summary": state.get("summary"),
                "citations": state.get("citations") or [],
                "retrieval_method": state.get("retrieval_method"),
                "retrieval_fallback_used": state.get("retrieval_fallback_used", False),
                "retrieval_status": state.get("retrieval_status"),
                "branch_status": status,
                "warnings": state.get("warnings") or [],
                "error_code": error_code,
                "error_message": state["errors"][0]["message"] if state.get("errors") else None,
            })
            return {"result": result, "_trace_details": {"branch_status": status, "ok": ok}}
        return run_traced(DOC_FINALIZE, state, action)


def build_document_qa_subgraph(services: ServiceContainer, generation: GenerationService):
    nodes = DocumentQANodes(services, generation)
    graph = StateGraph(AnalyticsGraphState)
    graph.add_node(DOC_PREPARE, nodes.prepare_query)
    graph.add_node(DOC_RETRIEVE, nodes.retrieve_documents)
    graph.add_node(DOC_EVALUATE, nodes.evaluate_retrieval)
    graph.add_node(DOC_GENERATE, nodes.generate_answer)
    graph.add_node(DOC_ABSTAIN, nodes.abstain)
    graph.add_node(DOC_CITATIONS, nodes.verify_citations)
    graph.add_node(DOC_FINALIZE, nodes.finalize)
    graph.add_edge(START, DOC_PREPARE)
    graph.add_edge(DOC_PREPARE, DOC_RETRIEVE)
    graph.add_edge(DOC_RETRIEVE, DOC_EVALUATE)
    graph.add_conditional_edges(
        DOC_EVALUATE,
        nodes.retrieval_path,
        {"generate": DOC_GENERATE, "abstain": DOC_ABSTAIN},
    )
    graph.add_edge(DOC_GENERATE, DOC_CITATIONS)
    graph.add_edge(DOC_CITATIONS, DOC_FINALIZE)
    graph.add_edge(DOC_ABSTAIN, DOC_FINALIZE)
    graph.add_edge(DOC_FINALIZE, END)
    return graph.compile()
