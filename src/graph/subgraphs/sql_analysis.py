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
    tabular_dataframe,
    warning,
)
from src.graph.trace import run_traced
from src.schemas import KnowledgeSearchRequest, SQLExecutionRequest, SchemaLookupRequest
from src.services.generation_service import GenerationError, GenerationService
from src.services.service_container import ServiceContainer


SQL_PREPARE = "sql_prepare_context"
SQL_RULES = "sql_retrieve_business_rules"
SQL_SCHEMA = "sql_retrieve_schema"
SQL_GENERATE = "sql_generate_draft"
SQL_VALIDATE = "sql_validate_draft"
SQL_RISK = "sql_assess_risk"
SQL_EXECUTE = "sql_execute_initial"
SQL_REPAIR = "sql_repair_once"
SQL_REVALIDATE = "sql_revalidate_repair"
SQL_REEXECUTE = "sql_execute_repaired"
SQL_SUMMARY = "sql_summarize_result"
SQL_CHART = "sql_generate_chart"
SQL_REPORT = "sql_generate_report"
SQL_FINALIZE_ERROR = "sql_finalize_error"
SQL_FINALIZE = "sql_finalize"


def _validation_legacy(validation: dict[str, Any] | None) -> dict[str, Any] | None:
    if not validation:
        return None
    result = {"ok": bool(validation.get("valid")), "reason": validation.get("reason") or ""}
    if result["ok"]:
        result["referenced_tables"] = list(validation.get("referenced_objects") or [])
    return result


class SQLAnalysisNodes:
    def __init__(self, services: ServiceContainer, generation: GenerationService) -> None:
        self.services = services
        self.generation = generation

    def prepare_context(self, state):
        def action():
            context = conversation_text(state)
            query = _contextual_search_query(state["normalized_question"], context)
            return {
                "document_query": query,
                "business_rule_hits": [],
                "schema_hits": [],
                "sql": None,
                "sql_validation": None,
                "sql_execution": None,
                "sql_result_preview": None,
                "sql_repair_count": 0,
                "sql_repair": None,
                "sql_risk": None,
                "branch_status": "running",
                "_trace_details": {"context_used": bool(context)},
            }
        return run_traced(SQL_PREPARE, state, action)

    def retrieve_business_rules(self, state):
        def action():
            warnings = list(state.get("warnings") or [])
            try:
                response = self.services.knowledge.search(
                    KnowledgeSearchRequest(query=state["document_query"], top_k=3)
                )
            except Exception as exc:
                response = None
                warnings.append(warning(
                    "BUSINESS_RULE_RETRIEVAL_FAILED",
                    "Business-rule retrieval failed; schema-based SQL generation may continue.",
                    "BUSINESS_RULE_RETRIEVAL",
                ))
                exception_type = type(exc).__name__
            else:
                exception_type = None
            if response is None or not response.ok:
                if response is not None:
                    warnings.append(warning(
                        "BUSINESS_RULE_RETRIEVAL_FAILED",
                        response.error.message if response.error else "Business-rule retrieval failed.",
                        "BUSINESS_RULE_RETRIEVAL",
                    ))
                return {
                    "business_rule_hits": [],
                    "warnings": warnings,
                    "_trace_status": "degraded",
                    "_trace_details": {
                        "hit_count": 0,
                        "fallback_used": bool(response and response.fallback_used),
                        "exception_type": exception_type,
                    },
                }
            hits = [hit.to_dict(max_text_length=800) for hit in response.hits]
            if response.fallback_used:
                warnings.append(warning(
                    "RETRIEVAL_FALLBACK_USED",
                    "Vector retrieval failed; lexical fallback supplied business rules.",
                    "BUSINESS_RULE_RETRIEVAL",
                ))
            return {
                "business_rule_hits": hits,
                "retrieval_method": response.retrieval_method,
                "retrieval_fallback_used": response.fallback_used,
                "warnings": warnings,
                "_trace_details": {
                    "hit_count": len(hits),
                    "retrieval_method": response.retrieval_method,
                    "fallback_used": response.fallback_used,
                },
            }
        return run_traced(SQL_RULES, state, action)

    def retrieve_schema(self, state):
        def action():
            try:
                response = self.services.schema.lookup(
                    SchemaLookupRequest(query=state["document_query"], top_k=3)
                )
            except Exception as exc:
                response = None
                error = structured_error(
                    "SCHEMA_RETRIEVAL_FAILED", "Schema retrieval failed.", "SCHEMA_RETRIEVAL",
                    details={"exception_type": type(exc).__name__},
                )
            else:
                error = response.error.to_dict() if response.error else None
            objects = [item.to_dict(max_text_length=1_200) for item in response.objects] if response and response.ok else []
            if not objects:
                code = error["code"] if error else "SCHEMA_RETRIEVAL_EMPTY"
                message = error["message"] if error else "No allowed semantic schema objects were found."
                errors = [*(state.get("errors") or []), error or structured_error(
                    code, message, "SCHEMA_RETRIEVAL"
                )]
                return {
                    "schema_hits": [],
                    "errors": errors,
                    "branch_status": "blocked" if response and response.ok else "error",
                    "_trace_status": "error",
                    "_trace_details": {"object_count": 0, "error_code": code},
                }
            return {
                "schema_hits": objects,
                "_trace_details": {"object_count": len(objects)},
            }
        return run_traced(SQL_SCHEMA, state, action)

    @staticmethod
    def schema_path(state):
        return "generate" if state.get("schema_hits") and not state.get("errors") else "error"

    def generate_sql(self, state):
        def action():
            try:
                sql = self.generation.generate_sql_draft(
                    question=state["normalized_question"],
                    doc_hits=state.get("business_rule_hits") or [],
                    schema_hits=state.get("schema_hits") or [],
                    conversation_context=conversation_text(state),
                    route_context=route_context(state),
                )
            except Exception as exc:
                code = exc.code if isinstance(exc, GenerationError) else "SQL_GENERATION_FAILED"
                errors = [*(state.get("errors") or []), structured_error(
                    code, "SQL generation failed.", "SQL_GENERATION", retryable=True,
                    details={"exception_type": type(exc).__name__},
                )]
                return {
                    "errors": errors,
                    "branch_status": "error",
                    "_trace_status": "error",
                    "_trace_details": {"error_code": code, "model_called": True},
                }
            return {
                "sql": sql,
                "model_calls": [*(state.get("model_calls") or []), "sql_generation"],
                "_trace_details": {"sql_generated": bool(sql), "model_called": True},
            }
        return run_traced(SQL_GENERATE, state, action)

    @staticmethod
    def generated_path(state):
        return "validate" if state.get("sql") and not state.get("errors") else "error"

    def validate_sql(self, state):
        def action():
            validation = self.services.sql.validate_sql(state.get("sql") or "")
            payload = validation.to_dict()
            errors = list(state.get("errors") or [])
            if not validation.valid:
                errors.append(structured_error(
                    "SQL_VALIDATION_FAILED",
                    validation.reason or "SQL failed safety validation.",
                    "SQL_VALIDATION",
                    details={"violation_count": len(validation.violations)},
                ))
            return {
                "sql_validation": payload,
                "errors": errors,
                "branch_status": "blocked" if not validation.valid else "running",
                "_trace_status": "error" if not validation.valid else "ok",
                "_trace_details": {
                    "valid": validation.valid,
                    "referenced_object_count": len(validation.referenced_objects),
                    "violation_count": len(validation.violations),
                },
            }
        return run_traced(SQL_VALIDATE, state, action)

    @staticmethod
    def validation_path(state):
        return "valid" if (state.get("sql_validation") or {}).get("valid") else "error"

    def assess_risk(self, state):
        def action():
            validation = state.get("sql_validation") or {}
            risk = {
                "risk_level": validation.get("risk_level") or "high",
                "approval_required": bool(validation.get("approval_required")),
                "warnings": list(validation.get("warnings") or []),
                "referenced_objects": list(validation.get("referenced_objects") or []),
                "hitl_enforced": False,
            }
            return {
                "sql_risk": risk,
                "approval_required": risk["approval_required"],
                "_trace_details": {
                    "risk_level": risk["risk_level"],
                    "approval_required": risk["approval_required"],
                },
            }
        return run_traced(SQL_RISK, state, action)

    def execute_initial(self, state):
        return self._execute(state, SQL_EXECUTE, repaired=False)

    def execute_repaired(self, state):
        return self._execute(state, SQL_REEXECUTE, repaired=True)

    def _execute(self, state, node, *, repaired: bool):
        def action():
            execution = self.services.sql.execute_readonly_sql(
                SQLExecutionRequest(sql=state.get("sql") or "", max_rows=20)
            )
            payload = execution.to_dict()
            if execution.ok and execution.data is not None:
                update = {
                    "sql_execution": payload,
                    "sql_result_preview": execution.data.to_dict(),
                    "branch_status": "running",
                    "_trace_details": {
                        "ok": True,
                        "row_count": execution.data.row_count,
                        "truncated": execution.data.truncated,
                        "repair_count": state.get("sql_repair_count", 0),
                    },
                }
                if repaired:
                    repair_meta = dict(state.get("sql_repair") or {})
                    repair_meta["repaired"] = True
                    update["sql_repair"] = repair_meta
                return update
            error_message = execution.error.message if execution.error else "SQL execution failed."
            if not repaired and state.get("sql_repair_count", 0) == 0:
                return {
                    "sql_execution": payload,
                    "branch_status": "repairable",
                    "_trace_status": "error",
                    "_trace_details": {"ok": False, "repair_available": True},
                }
            errors = [*(state.get("errors") or []), structured_error(
                "SQL_EXECUTION_FAILED", error_message, "SQL_EXECUTION",
                details={"repair_count": state.get("sql_repair_count", 0)},
            )]
            return {
                "sql_execution": payload,
                "errors": errors,
                "branch_status": "error",
                "_trace_status": "error",
                "_trace_details": {"ok": False, "repair_available": False},
            }
        return run_traced(node, state, action)

    @staticmethod
    def execution_path(state):
        if state.get("sql_result_preview") is not None:
            return "success"
        if state.get("branch_status") == "repairable" and state.get("sql_repair_count", 0) == 0:
            return "repair"
        return "error"

    def repair_sql(self, state):
        def action():
            count = state.get("sql_repair_count", 0) + 1
            execution = state.get("sql_execution") or {}
            error_payload = execution.get("error") or {}
            error_message = error_payload.get("message") or "SQL execution failed."
            original_sql = state.get("sql") or ""
            repair_meta = {
                "attempted": True,
                "repaired": False,
                "original_sql": original_sql,
                "error": error_message,
            }
            try:
                repaired = self.generation.repair_sql_draft(
                    question=state["normalized_question"],
                    failed_sql=original_sql,
                    sql_error=error_message,
                    schema_hits=state.get("schema_hits") or [],
                    conversation_context=conversation_text(state),
                )
            except Exception as exc:
                code = exc.code if isinstance(exc, GenerationError) else "SQL_REPAIR_FAILED"
                repair_meta["repair_error"] = "SQL repair generation failed."
                errors = [*(state.get("errors") or []), structured_error(
                    code, "SQL repair failed.", "SQL_REPAIR",
                    details={"exception_type": type(exc).__name__, "repair_count": count},
                )]
                return {
                    "sql_repair_count": count,
                    "sql_repair": repair_meta,
                    "errors": errors,
                    "branch_status": "error",
                    "_trace_status": "error",
                    "_trace_details": {"repair_count": count, "error_code": code},
                }
            repair_meta["repaired_sql"] = repaired
            return {
                "sql": repaired,
                "sql_repair_count": count,
                "sql_repair": repair_meta,
                "model_calls": [*(state.get("model_calls") or []), "sql_repair"],
                "branch_status": "running",
                "_trace_details": {"repair_count": count, "sql_changed": repaired != original_sql},
            }
        return run_traced(SQL_REPAIR, state, action)

    @staticmethod
    def repair_path(state):
        return "revalidate" if state.get("sql") and not state.get("errors") else "error"

    def revalidate_sql(self, state):
        def action():
            validation = self.services.sql.validate_sql(state.get("sql") or "")
            payload = validation.to_dict()
            repair = dict(state.get("sql_repair") or {})
            repair["validation"] = payload
            errors = list(state.get("errors") or [])
            if not validation.valid:
                errors.append(structured_error(
                    "SQL_REPAIR_VALIDATION_FAILED",
                    validation.reason or "Repaired SQL failed safety validation.",
                    "SQL_REPAIR",
                ))
            return {
                "sql_validation": payload,
                "sql_repair": repair,
                "errors": errors,
                "branch_status": "blocked" if not validation.valid else "running",
                "_trace_status": "error" if not validation.valid else "ok",
                "_trace_details": {
                    "valid": validation.valid,
                    "repair_count": state.get("sql_repair_count", 0),
                },
            }
        return run_traced(SQL_REVALIDATE, state, action)

    def summarize_result(self, state):
        def action():
            dataframe = tabular_dataframe(state.get("sql_result_preview"))
            warnings = list(state.get("warnings") or [])
            if dataframe.empty:
                return {
                    "summary": "查询执行成功，但当前条件没有返回数据。",
                    "warnings": warnings,
                    "branch_status": "running",
                    "_trace_details": {"row_count": 0, "model_called": False},
                }
            try:
                summary = self.generation.summarize_sql_result(
                    question=state["normalized_question"],
                    sql=state.get("sql") or "",
                    results_df=dataframe,
                    conversation_context=conversation_text(state),
                )
            except Exception as exc:
                summary = "查询已安全执行并返回数据，但业务总结生成失败。"
                warnings.append(warning(
                    "RESULT_SUMMARY_FAILED", "Business summary generation failed.", "RESULT_SUMMARY"
                ))
                status = "degraded"
                exception_type = type(exc).__name__
            else:
                status = "ok"
                exception_type = None
            return {
                "summary": summary,
                "warnings": warnings,
                "model_calls": [*(state.get("model_calls") or []), "result_summary"],
                "branch_status": "partial_success" if status == "degraded" else "running",
                "_trace_status": status,
                "_trace_details": {
                    "row_count": (state.get("sql_result_preview") or {}).get("row_count", 0),
                    "model_called": True,
                    "exception_type": exception_type,
                },
            }
        return run_traced(SQL_SUMMARY, state, action)

    def generate_chart(self, state):
        def action():
            dataframe = tabular_dataframe(state.get("sql_result_preview"))
            warnings = list(state.get("warnings") or [])
            if dataframe.empty:
                return {
                    "warnings": warnings,
                    "_trace_details": {"artifact_generated": False, "reason": "empty_result"},
                }
            try:
                spec = self.generation.recommend_chart(
                    question=state["normalized_question"],
                    results_df=dataframe,
                    conversation_context=conversation_text(state),
                )
                artifact = self.services.reporting.create_chart(
                    results_df=dataframe,
                    question=state["normalized_question"],
                    chart_spec=spec,
                )
                if artifact.error:
                    raise RuntimeError(artifact.error.message)
                chart_ref = artifact.chart_ref.ref if artifact.chart_ref else None
            except Exception:
                spec = None
                chart_ref = None
                warnings.append(warning(
                    "CHART_GENERATION_FAILED", "Chart generation failed; data and summary remain available.",
                    "CHART_GENERATION",
                ))
                status = "degraded"
            else:
                status = "ok"
            return {
                "chart_spec": spec,
                "chart_ref": chart_ref,
                "warnings": warnings,
                "model_calls": [*(state.get("model_calls") or []), "chart_recommendation"],
                "branch_status": "partial_success" if status == "degraded" else state.get("branch_status"),
                "_trace_status": status,
                "_trace_details": {"artifact_generated": bool(chart_ref)},
            }
        return run_traced(SQL_CHART, state, action)

    def generate_report(self, state):
        def action():
            dataframe = tabular_dataframe(state.get("sql_result_preview"))
            warnings = list(state.get("warnings") or [])
            try:
                narrative = self.generation.generate_narrative_report(
                    question=state["normalized_question"],
                    sql=state.get("sql") or "",
                    results_df=dataframe,
                    chart_spec=state.get("chart_spec") or {},
                    summary=state.get("summary") or "",
                    conversation_context=conversation_text(state),
                )
                artifact = self.services.reporting.create_report(
                    question=state["normalized_question"],
                    route_reason=(state.get("route_decision") or {}).get("route_reason") or "",
                    sql=state.get("sql") or "",
                    results_df=dataframe,
                    report_text=narrative,
                    chart=None,
                    chart_spec=state.get("chart_spec") or {},
                    summary=state.get("summary"),
                )
                if artifact.error:
                    raise RuntimeError(artifact.error.message)
                report_ref = artifact.report_ref.ref if artifact.report_ref else None
            except Exception:
                report_ref = None
                warnings.append(warning(
                    "REPORT_GENERATION_FAILED", "Report generation failed; data and summary remain available.",
                    "REPORT_GENERATION",
                ))
                status = "degraded"
            else:
                status = "ok"
            return {
                "report_ref": report_ref,
                "warnings": warnings,
                "model_calls": [*(state.get("model_calls") or []), "narrative_report"],
                "branch_status": "partial_success" if status == "degraded" else state.get("branch_status"),
                "_trace_status": status,
                "_trace_details": {"artifact_generated": bool(report_ref)},
            }
        return run_traced(SQL_REPORT, state, action)

    def finalize_error(self, state):
        def action():
            return {
                "branch_status": state.get("branch_status") if state.get("branch_status") in {"blocked", "error"} else "error",
                "_trace_status": "error",
                "_trace_details": {
                    "error_code": (state.get("errors") or [{}])[0].get("code"),
                    "repair_count": state.get("sql_repair_count", 0),
                },
            }
        return run_traced(SQL_FINALIZE_ERROR, state, action)

    def finalize(self, state):
        def action():
            result = compatibility_result(state, "sql_analysis")
            status = state.get("branch_status") or "error"
            if state.get("sql_result_preview") is not None and status == "running":
                status = "partial_success" if state.get("warnings") else "full_success"
            ok = status in {"full_success", "partial_success"}
            first_error = (state.get("errors") or [None])[0]
            preview = state.get("sql_result_preview")
            result.update({
                "ok": ok,
                "doc_hits": state.get("business_rule_hits") or [],
                "schema_hits": state.get("schema_hits") or [],
                "sql": state.get("sql"),
                "lint_result": _validation_legacy(state.get("sql_validation")),
                "sql_validation": state.get("sql_validation"),
                "sql_execution": state.get("sql_execution"),
                "results_df": preview,
                "results": preview,
                "row_count": preview.get("row_count") if preview else None,
                "sql_repair": state.get("sql_repair"),
                "sql_repair_count": state.get("sql_repair_count", 0),
                "sql_risk": state.get("sql_risk"),
                "summary": state.get("summary"),
                "chart_spec": state.get("chart_spec"),
                "chart_ref": state.get("chart_ref"),
                "report_ref": state.get("report_ref"),
                "branch_status": status,
                "warnings": state.get("warnings") or [],
                "error_code": first_error.get("code") if first_error else None,
                "error_message": first_error.get("message") if first_error else None,
            })
            return {"result": result, "branch_status": status, "_trace_details": {
                "branch_status": status,
                "ok": ok,
                "row_count": preview.get("row_count") if preview else 0,
                "repair_count": state.get("sql_repair_count", 0),
            }}
        return run_traced(SQL_FINALIZE, state, action)


def build_sql_analysis_subgraph(services: ServiceContainer, generation: GenerationService):
    nodes = SQLAnalysisNodes(services, generation)
    graph = StateGraph(AnalyticsGraphState)
    for name, node in (
        (SQL_PREPARE, nodes.prepare_context),
        (SQL_RULES, nodes.retrieve_business_rules),
        (SQL_SCHEMA, nodes.retrieve_schema),
        (SQL_GENERATE, nodes.generate_sql),
        (SQL_VALIDATE, nodes.validate_sql),
        (SQL_RISK, nodes.assess_risk),
        (SQL_EXECUTE, nodes.execute_initial),
        (SQL_REPAIR, nodes.repair_sql),
        (SQL_REVALIDATE, nodes.revalidate_sql),
        (SQL_REEXECUTE, nodes.execute_repaired),
        (SQL_SUMMARY, nodes.summarize_result),
        (SQL_CHART, nodes.generate_chart),
        (SQL_REPORT, nodes.generate_report),
        (SQL_FINALIZE_ERROR, nodes.finalize_error),
        (SQL_FINALIZE, nodes.finalize),
    ):
        graph.add_node(name, node)
    graph.add_edge(START, SQL_PREPARE)
    graph.add_edge(SQL_PREPARE, SQL_RULES)
    graph.add_edge(SQL_RULES, SQL_SCHEMA)
    graph.add_conditional_edges(SQL_SCHEMA, nodes.schema_path, {
        "generate": SQL_GENERATE, "error": SQL_FINALIZE_ERROR,
    })
    graph.add_conditional_edges(SQL_GENERATE, nodes.generated_path, {
        "validate": SQL_VALIDATE, "error": SQL_FINALIZE_ERROR,
    })
    graph.add_conditional_edges(SQL_VALIDATE, nodes.validation_path, {
        "valid": SQL_RISK, "error": SQL_FINALIZE_ERROR,
    })
    graph.add_edge(SQL_RISK, SQL_EXECUTE)
    graph.add_conditional_edges(SQL_EXECUTE, nodes.execution_path, {
        "success": SQL_SUMMARY, "repair": SQL_REPAIR, "error": SQL_FINALIZE_ERROR,
    })
    graph.add_conditional_edges(SQL_REPAIR, nodes.repair_path, {
        "revalidate": SQL_REVALIDATE, "error": SQL_FINALIZE_ERROR,
    })
    graph.add_conditional_edges(SQL_REVALIDATE, nodes.validation_path, {
        "valid": SQL_REEXECUTE, "error": SQL_FINALIZE_ERROR,
    })
    graph.add_conditional_edges(SQL_REEXECUTE, nodes.execution_path, {
        "success": SQL_SUMMARY, "repair": SQL_FINALIZE_ERROR, "error": SQL_FINALIZE_ERROR,
    })
    graph.add_edge(SQL_SUMMARY, SQL_CHART)
    graph.add_edge(SQL_CHART, SQL_REPORT)
    graph.add_edge(SQL_REPORT, SQL_FINALIZE)
    graph.add_edge(SQL_FINALIZE_ERROR, SQL_FINALIZE)
    graph.add_edge(SQL_FINALIZE, END)
    return graph.compile()
