from __future__ import annotations

from typing import Any, Callable

from src.adapters import to_serializable_result
from src.agents.analytics_agent import (
    ERROR_MESSAGES,
    _base_result,
    _error_result,
    answer_general_question,
    format_conversation_context,
    run_analysis,
    safe_classify_question,
)


def _legacy_context(turns: list[dict[str, str]]) -> str | None:
    return format_conversation_context(turns) if turns else None


def _default_legacy_runner(
    question: str,
    *,
    conversation_context: str | None,
    runtime: str,
) -> dict[str, Any]:
    if runtime != "legacy":
        raise ValueError("LegacyBridge only permits the legacy runtime.")
    return run_analysis(question, conversation_context=conversation_context)


class LegacyBridge:
    """Explicit compatibility boundary; it never calls the runtime dispatcher."""

    def __init__(
        self,
        *,
        router: Callable[..., dict[str, Any]] = safe_classify_question,
        legacy_runner: Callable[..., dict[str, Any]] = _default_legacy_runner,
    ) -> None:
        self._router = router
        self._legacy_runner = legacy_runner

    def route(self, question: str, conversation: list[dict[str, str]]) -> dict[str, Any]:
        return self._router(question, conversation_context=_legacy_context(conversation))

    def execute(self, route: str, question: str, conversation: list[dict[str, str]]) -> dict[str, Any]:
        if route not in {"doc_qa", "sql_analysis"}:
            raise ValueError(f"LegacyBridge cannot execute route: {route}")
        raw = self._legacy_runner(
            question,
            conversation_context=_legacy_context(conversation),
            runtime="legacy",
        )
        if not isinstance(raw, dict):
            raise TypeError("Legacy Agent returned a non-dictionary result.")
        serializable = to_serializable_result(raw)
        serializable["legacy_bridge_route"] = route
        return serializable

    @staticmethod
    def static_result(route: str, question: str, route_decision: dict[str, Any]) -> dict[str, Any]:
        if route == "general":
            result = _base_result(question, route)
            result["summary"] = answer_general_question(question)["answer"]
        elif route == "clarification_needed":
            clarification = route_decision.get("clarification_question") or ERROR_MESSAGES[
                "CLARIFICATION_NEEDED"
            ]
            result = _error_result(
                question, route, "CLARIFICATION_NEEDED", summary=clarification
            )
            result["needs_clarification"] = True
            result["clarification_question"] = clarification
        elif route == "out_of_scope":
            result = _error_result(
                question,
                route,
                "OUT_OF_SCOPE",
                summary=(
                    "当前问题超出 Olist 项目和现有数据文档范围。你可以问我 KPI 定义、"
                    "业务规则，或者 Olist 电商经营分析问题。"
                ),
            )
        else:
            raise ValueError(f"Unsupported static route: {route}")
        result.update({
            "route": route,
            "route_confidence": route_decision.get("confidence"),
            "route_decision_source": route_decision.get("decision_source"),
            "route_verification": route_decision.get("verification"),
            "intent_analysis": route_decision.get("intent_analysis") or {},
            "route_reason": route_decision.get("route_reason") or "",
            "next_step": route_decision.get("next_step") or "",
        })
        return to_serializable_result(result)
