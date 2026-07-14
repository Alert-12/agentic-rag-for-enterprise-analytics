from __future__ import annotations

import os
from typing import Any, Callable

from src.agents.analytics_agent import format_conversation_context, run_analysis
from src.graph.builder import build_analytics_graph
from src.graph.legacy_bridge import LegacyBridge
from src.graph.state import assert_json_native, create_initial_state
from src.services.generation_service import GenerationService
from src.services.service_container import ServiceContainer


class LangGraphAnalyticsAgent:
    def __init__(
        self,
        *,
        bridge: LegacyBridge | None = None,
        services: ServiceContainer | None = None,
        generation: GenerationService | None = None,
        graph=None,
    ) -> None:
        self.graph = graph or build_analytics_graph(
            bridge=bridge,
            services=services,
            generation=generation,
        )

    def run(
        self,
        question: str,
        *,
        conversation_context: list[dict[str, Any]] | None = None,
        thread_id: str | None = None,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        initial = create_initial_state(
            question,
            conversation_context=conversation_context,
            thread_id=thread_id,
            run_id=run_id,
        )
        final_state = self.graph.invoke(initial)
        assert_json_native(final_state)
        result = final_state.get("result")
        if not isinstance(result, dict):
            raise RuntimeError("LangGraph completed without a structured result.")
        result = dict(result)
        result["graph_trace"] = final_state.get("trace") or []
        result["graph_errors"] = final_state.get("errors") or []
        assert_json_native(result)
        return result


def run_with_runtime(
    question: str,
    *,
    runtime: str | None = None,
    conversation_context: list[dict[str, Any]] | None = None,
    thread_id: str | None = None,
    graph_agent: LangGraphAnalyticsAgent | None = None,
    legacy_runner: Callable[..., dict[str, Any]] = run_analysis,
) -> dict[str, Any]:
    selected = (runtime or os.getenv("AGENT_RUNTIME", "legacy")).strip().lower()
    if selected == "legacy":
        legacy_context = (
            format_conversation_context(conversation_context) if conversation_context else None
        )
        return legacy_runner(question, conversation_context=legacy_context)
    if selected == "langgraph":
        agent = graph_agent or LangGraphAnalyticsAgent()
        return agent.run(
            question,
            conversation_context=conversation_context,
            thread_id=thread_id,
        )
    raise ValueError("runtime must be 'legacy' or 'langgraph'")
