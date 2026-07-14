from __future__ import annotations

from typing import Any

from src.graph.constants import (
    NODE_CLARIFICATION,
    NODE_DOC_BRIDGE,
    NODE_FINALIZE,
    NODE_GENERAL,
    NODE_NORMALIZE,
    NODE_OUT_OF_SCOPE,
    NODE_QUALITY,
    NODE_ROUTE,
    NODE_SQL_BRIDGE,
    NODE_VALIDATE_ROUTE,
    ROUTE_LABELS,
)
from src.graph.legacy_bridge import LegacyBridge
from src.graph.trace import run_traced
from src.schemas import StructuredError


class AnalyticsGraphNodes:
    def __init__(self, bridge: LegacyBridge | None = None) -> None:
        self.bridge = bridge or LegacyBridge()

    def normalize_input(self, state: dict[str, Any]) -> dict[str, Any]:
        def action():
            question = str(state.get("question") or "").strip()
            errors = list(state.get("errors") or [])
            if not question:
                errors.append(StructuredError(
                    code="EMPTY_QUESTION",
                    message="Question must not be empty.",
                    stage=NODE_NORMALIZE,
                ).to_dict())
            return {
                "normalized_question": question,
                "errors": errors,
                "next_stage": NODE_ROUTE,
            }

        return run_traced(NODE_NORMALIZE, state, action)

    def route_question(self, state: dict[str, Any]) -> dict[str, Any]:
        def action():
            if not state.get("normalized_question"):
                decision = {
                    "label": "clarification_needed",
                    "confidence": 1.0,
                    "needs_clarification": True,
                    "clarification_question": "请输入需要分析或查询的问题。",
                    "decision_source": "graph_input_guard",
                }
            else:
                decision = self.bridge.route(
                    state["normalized_question"], state.get("conversation_context") or []
                )
            return {
                "route_decision": decision,
                "route": decision.get("label"),
                "route_confidence": decision.get("confidence"),
                "next_stage": NODE_VALIDATE_ROUTE,
            }

        return run_traced(NODE_ROUTE, state, action)

    def validate_route(self, state: dict[str, Any]) -> dict[str, Any]:
        def action():
            decision = state.get("route_decision") or {}
            route = decision.get("label")
            confidence = decision.get("confidence")
            valid = route in ROUTE_LABELS and isinstance(confidence, (int, float))
            errors = list(state.get("errors") or [])
            if not valid:
                errors.append(StructuredError(
                    code="INVALID_ROUTE_DECISION",
                    message="Route decision was invalid; clarification is required.",
                    stage=NODE_VALIDATE_ROUTE,
                    details={"received_label": str(route)[:80]},
                ).to_dict())
                route = "clarification_needed"
                decision = {
                    "label": route,
                    "confidence": 1.0,
                    "needs_clarification": True,
                    "clarification_question": "我还不能可靠判断你的意图，请说明是知识问答还是数据分析。",
                    "decision_source": "graph_route_guard",
                }
            return {
                "route": route,
                "route_confidence": decision.get("confidence"),
                "route_decision": decision,
                "errors": errors,
                "next_stage": route,
            }

        return run_traced(NODE_VALIDATE_ROUTE, state, action)

    def answer_general(self, state: dict[str, Any]) -> dict[str, Any]:
        return self._static_branch(NODE_GENERAL, state, "general")

    def request_clarification(self, state: dict[str, Any]) -> dict[str, Any]:
        return self._static_branch(NODE_CLARIFICATION, state, "clarification_needed")

    def reject_out_of_scope(self, state: dict[str, Any]) -> dict[str, Any]:
        return self._static_branch(NODE_OUT_OF_SCOPE, state, "out_of_scope")

    def _static_branch(self, node: str, state: dict[str, Any], route: str) -> dict[str, Any]:
        def action():
            result = self.bridge.static_result(
                route, state.get("normalized_question") or "", state.get("route_decision") or {}
            )
            return {
                "result": result,
                "summary": result.get("summary"),
                "next_stage": NODE_QUALITY,
            }

        return run_traced(node, state, action)

    def legacy_doc_qa(self, state: dict[str, Any]) -> dict[str, Any]:
        return self._legacy_branch(NODE_DOC_BRIDGE, state, "doc_qa")

    def legacy_sql_analysis(self, state: dict[str, Any]) -> dict[str, Any]:
        return self._legacy_branch(NODE_SQL_BRIDGE, state, "sql_analysis")

    def _legacy_branch(self, node: str, state: dict[str, Any], route: str) -> dict[str, Any]:
        def action():
            result = self.bridge.execute(
                route,
                state.get("normalized_question") or "",
                state.get("conversation_context") or [],
            )
            update = {
                "result": result,
                "summary": result.get("summary"),
                "doc_hits": result.get("doc_hits") or [],
                "schema_hits": result.get("schema_hits") or [],
                "sql": result.get("sql"),
                "sql_validation": result.get("lint_result"),
                "sql_result_preview": result.get("results_df"),
                "sql_repair_count": 1 if (result.get("sql_repair") or {}).get("attempted") else 0,
                "chart_spec": result.get("chart_spec"),
                "chart_ref": (result.get("chart") or {}).get("html_ref")
                if isinstance(result.get("chart"), dict) else result.get("chart"),
                "report_ref": (result.get("report") or {}).get("markdown_ref")
                if isinstance(result.get("report"), dict) else result.get("report"),
                "next_stage": NODE_QUALITY,
            }
            return update

        return run_traced(node, state, action)

    def quality_gate(self, state: dict[str, Any]) -> dict[str, Any]:
        def action():
            errors = list(state.get("errors") or [])
            result = state.get("result")
            if not isinstance(result, dict):
                errors.append(StructuredError(
                    code="MISSING_GRAPH_RESULT",
                    message="Workflow branch did not produce a result.",
                    stage=NODE_QUALITY,
                ).to_dict())
            if state.get("route") == "sql_analysis" and result and result.get("sql"):
                if not result.get("lint_result"):
                    errors.append(StructuredError(
                        code="MISSING_SQL_VALIDATION",
                        message="SQL result has no safety validation evidence.",
                        stage=NODE_QUALITY,
                    ).to_dict())
            if state.get("route") != "sql_analysis" and result and result.get("sql"):
                errors.append(StructuredError(
                    code="SQL_ON_NON_ANALYTICS_ROUTE",
                    message="SQL was returned on a non-analytics route.",
                    stage=NODE_QUALITY,
                ).to_dict())
            return {"errors": errors, "next_stage": NODE_FINALIZE}

        return run_traced(NODE_QUALITY, state, action)

    def finalize_result(self, state: dict[str, Any]) -> dict[str, Any]:
        def action():
            result = dict(state.get("result") or {})
            errors = list(state.get("errors") or [])
            if not result:
                result = {
                    "ok": False,
                    "mode": state.get("route") or "clarification_needed",
                    "route": state.get("route") or "clarification_needed",
                    "question": state.get("normalized_question") or "",
                    "summary": "请求未能完成。",
                    "error_code": "GRAPH_EXECUTION_FAILED",
                    "error_message": "请求未能完成。",
                }
            if errors:
                result["ok"] = False
                result["error_code"] = errors[0].get("code")
                result["error_message"] = errors[0].get("message")
            result.update({
                "runtime": "langgraph",
                "run_id": state.get("run_id"),
                "thread_id": state.get("thread_id"),
                "graph_route": state.get("route"),
                "graph_trace": state.get("trace") or [],
                "graph_errors": errors,
            })
            return {"result": result, "completed": True, "next_stage": None}

        return run_traced(NODE_FINALIZE, state, action)
