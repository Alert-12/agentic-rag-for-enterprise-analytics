from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from src.graph.constants import (
    NODE_CLARIFICATION,
    NODE_DOC_BRIDGE,
    NODE_DOC_SUBGRAPH,
    NODE_FINALIZE,
    NODE_GENERAL,
    NODE_NORMALIZE,
    NODE_OUT_OF_SCOPE,
    NODE_QUALITY,
    NODE_ROUTE,
    NODE_SQL_BRIDGE,
    NODE_SQL_SUBGRAPH,
    NODE_VALIDATE_ROUTE,
)
from src.graph.legacy_bridge import LegacyBridge
from src.graph.nodes import AnalyticsGraphNodes
from src.graph.state import AnalyticsGraphState
from src.graph.subgraphs import build_document_qa_subgraph, build_sql_analysis_subgraph
from src.services.generation_service import GenerationService
from src.services.service_container import ServiceContainer, build_services


def build_analytics_graph(
    *,
    bridge: LegacyBridge | None = None,
    services: ServiceContainer | None = None,
    generation: GenerationService | None = None,
):
    """Build the finite main graph with native document and SQL subgraphs."""
    services = services or build_services()
    generation = generation or GenerationService()
    nodes = AnalyticsGraphNodes(bridge)
    graph = StateGraph(AnalyticsGraphState)
    graph.add_node(NODE_NORMALIZE, nodes.normalize_input)
    graph.add_node(NODE_ROUTE, nodes.route_question)
    graph.add_node(NODE_VALIDATE_ROUTE, nodes.validate_route)
    graph.add_node(NODE_GENERAL, nodes.answer_general)
    graph.add_node(NODE_DOC_SUBGRAPH, build_document_qa_subgraph(services, generation))
    graph.add_node(NODE_SQL_SUBGRAPH, build_sql_analysis_subgraph(services, generation))
    graph.add_node(NODE_CLARIFICATION, nodes.request_clarification)
    graph.add_node(NODE_OUT_OF_SCOPE, nodes.reject_out_of_scope)
    graph.add_node(NODE_QUALITY, nodes.quality_gate)
    graph.add_node(NODE_FINALIZE, nodes.finalize_result)

    graph.add_edge(START, NODE_NORMALIZE)
    graph.add_edge(NODE_NORMALIZE, NODE_ROUTE)
    graph.add_edge(NODE_ROUTE, NODE_VALIDATE_ROUTE)
    graph.add_conditional_edges(
        NODE_VALIDATE_ROUTE,
        lambda state: state.get("route") or "clarification_needed",
        {
            "general": NODE_GENERAL,
            "doc_qa": NODE_DOC_SUBGRAPH,
            "sql_analysis": NODE_SQL_SUBGRAPH,
            "clarification_needed": NODE_CLARIFICATION,
            "out_of_scope": NODE_OUT_OF_SCOPE,
        },
    )
    for branch in (
        NODE_GENERAL,
        NODE_DOC_SUBGRAPH,
        NODE_SQL_SUBGRAPH,
        NODE_CLARIFICATION,
        NODE_OUT_OF_SCOPE,
    ):
        graph.add_edge(branch, NODE_QUALITY)
    graph.add_edge(NODE_QUALITY, NODE_FINALIZE)
    graph.add_edge(NODE_FINALIZE, END)
    return graph.compile()


def build_legacy_compat_graph(*, bridge: LegacyBridge):
    """Retain the Task 04 skeleton only for its frozen baseline/debug target."""
    nodes = AnalyticsGraphNodes(bridge)
    graph = StateGraph(AnalyticsGraphState)
    graph.add_node(NODE_NORMALIZE, nodes.normalize_input)
    graph.add_node(NODE_ROUTE, nodes.route_question)
    graph.add_node(NODE_VALIDATE_ROUTE, nodes.validate_route)
    graph.add_node(NODE_GENERAL, nodes.answer_general)
    graph.add_node(NODE_DOC_BRIDGE, nodes.legacy_doc_qa)
    graph.add_node(NODE_SQL_BRIDGE, nodes.legacy_sql_analysis)
    graph.add_node(NODE_CLARIFICATION, nodes.request_clarification)
    graph.add_node(NODE_OUT_OF_SCOPE, nodes.reject_out_of_scope)
    graph.add_node(NODE_QUALITY, nodes.quality_gate)
    graph.add_node(NODE_FINALIZE, nodes.finalize_result)
    graph.add_edge(START, NODE_NORMALIZE)
    graph.add_edge(NODE_NORMALIZE, NODE_ROUTE)
    graph.add_edge(NODE_ROUTE, NODE_VALIDATE_ROUTE)
    graph.add_conditional_edges(
        NODE_VALIDATE_ROUTE,
        lambda state: state.get("route") or "clarification_needed",
        {
            "general": NODE_GENERAL,
            "doc_qa": NODE_DOC_BRIDGE,
            "sql_analysis": NODE_SQL_BRIDGE,
            "clarification_needed": NODE_CLARIFICATION,
            "out_of_scope": NODE_OUT_OF_SCOPE,
        },
    )
    for branch in (
        NODE_GENERAL, NODE_DOC_BRIDGE, NODE_SQL_BRIDGE, NODE_CLARIFICATION, NODE_OUT_OF_SCOPE,
    ):
        graph.add_edge(branch, NODE_QUALITY)
    graph.add_edge(NODE_QUALITY, NODE_FINALIZE)
    graph.add_edge(NODE_FINALIZE, END)
    return graph.compile()
