from __future__ import annotations

import json
import importlib.metadata
import platform
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from src.adapters import to_serializable_result
from src.agents.analytics_agent import _fallback_route, format_conversation_context, run_analysis
from src.config import settings
from src.evaluation.dataset_loader import LoadedDataset, load_dataset
from src.evaluation.ground_truth import compare_rows, compute_source_fingerprint
from src.evaluation.models import CaseExecutionResult, EvaluationCase, EvaluationSummary
from src.evaluation.result_writer import write_baseline_outputs
from src.rag.document_loader import load_documents
from src.rag.evaluation import evaluate_retrieval, hit_matches
from src.rag.legacy_retriever import naive_retrieve
from src.schemas import SQLExecutionRequest, StructuredError
from src.services import SQLService, build_services


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _git_value(*args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def build_environment(dataset: LoadedDataset, mode: str, *, target: str = "legacy") -> dict:
    dirty = _git_value("status", "--porcelain")
    return {
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "dataset_name": dataset.manifest.dataset_name,
        "dataset_version": dataset.manifest.version,
        "schema_version": dataset.manifest.schema_version,
        "source_fingerprint": compute_source_fingerprint(),
        "manifest_source_fingerprint": dataset.manifest.source_fingerprint,
        "chat_model": settings.qwen_model,
        "embedding_model": settings.qwen_embedding_model,
        "prompt_configuration": "legacy_prompts_unversioned",
        "git_commit": _git_value("rev-parse", "HEAD"),
        "git_dirty": bool(dirty),
        "execution_mode": mode,
        "evaluation_target": target,
        "timestamp": _now(),
        "external_api_used": mode == "online" and bool(settings.qwen_api_key),
        "langgraph_version": (
            importlib.metadata.version("langgraph") if target.startswith("langgraph") else None
        ),
    }


class LegacyBaselineRunner:
    target = "legacy"

    def __init__(
        self,
        dataset: LoadedDataset,
        *,
        mode: str,
        sql_service: SQLService | None = None,
        docs=None,
    ) -> None:
        if mode not in {"offline", "online"}:
            raise ValueError("mode must be offline or online")
        self.dataset = dataset
        self.mode = mode
        self.sql_service = sql_service or build_services().sql
        self._docs = docs

    def run(self) -> tuple[EvaluationSummary, list[CaseExecutionResult], dict]:
        started_at = _now()
        environment = build_environment(self.dataset, self.mode, target=self.target)
        results = [self._run_isolated(case) for case in self.dataset.cases]
        category_summary: dict[str, dict[str, int]] = defaultdict(lambda: dict.fromkeys(
            ["PASS", "FAIL", "ERROR", "SKIP", "NOT_RUN"], 0
        ))
        by_id = {case.case_id: case for case in self.dataset.cases}
        totals = Counter(result.status for result in results)
        for result in results:
            category_summary[by_id[result.case_id].category][result.status] += 1

        additional_metrics = {}
        if self.mode == "offline":
            additional_metrics["retrieval_legacy_v1"] = self._existing_retrieval_metrics()
        summary = EvaluationSummary(
            target=self.target,
            dataset_version=self.dataset.manifest.version,
            total_cases=len(results),
            passed=totals["PASS"],
            failed=totals["FAIL"],
            errors=totals["ERROR"],
            skipped=totals["SKIP"],
            not_run=totals["NOT_RUN"],
            category_summary=dict(category_summary),
            started_at=started_at,
            completed_at=_now(),
            environment=environment,
            additional_metrics=additional_metrics,
        )
        return summary, results, environment

    def _run_isolated(self, case: EvaluationCase) -> CaseExecutionResult:
        started = time.perf_counter()
        started_at = _now()
        if not case.enabled:
            return self._result(case, "SKIP", started_at, started, skip_reason="Case is disabled.")
        if case.execution_mode not in {self.mode, "both"}:
            return self._result(
                case,
                "NOT_RUN",
                started_at,
                started,
                skip_reason=f"Case execution_mode={case.execution_mode} is not selected.",
            )
        if self.mode == "online" and not settings.qwen_api_key:
            return self._result(
                case,
                "SKIP",
                started_at,
                started,
                skip_reason="Qwen API configuration unavailable",
            )
        try:
            if self.mode == "online":
                return self._run_online(case, started_at, started)
            if case.category == "sql_analysis":
                return self._run_sql(case, started_at, started)
            if case.category == "doc_qa":
                return self._run_doc(case, started_at, started)
            if case.category == "security" and case.expected.reference_sql:
                return self._run_security_sql(case, started_at, started)
            return self._run_route_fixture(case, started_at, started)
        except Exception as exc:
            return self._result(
                case,
                "ERROR",
                started_at,
                started,
                errors=[StructuredError.from_exception("BASELINE_CASE_ERROR", exc, stage="evaluation")],
            )

    def _run_sql(self, case, started_at, started):
        expected = case.expected
        validation = self.sql_service.validate_sql(expected.reference_sql or "")
        if not validation.valid:
            return self._result(case, "FAIL", started_at, started, actual={"validation": validation.to_dict()})
        execution = self.sql_service.execute_readonly_sql(
            SQLExecutionRequest(expected.reference_sql or "", max_rows=10_000)
        )
        if not execution.ok or execution.data is None:
            raise RuntimeError(execution.error.message if execution.error else "SQL execution failed")
        columns_ok = execution.data.columns == expected.expected_columns
        rows_ok, reason = compare_rows(
            expected.reference_result,
            execution.data.rows,
            numeric_tolerance=expected.numeric_tolerance or 0.0,
            order_sensitive=expected.order_sensitive,
        )
        return self._result(
            case,
            "PASS" if columns_ok and rows_ok else "FAIL",
            started_at,
            started,
            actual={
                "validation": validation.to_dict(),
                "data": execution.data.to_dict(),
                "comparison_error": None if columns_ok and rows_ok else reason or "columns differ",
            },
        )

    def _run_doc(self, case, started_at, started):
        if self._docs is None:
            self._docs = load_documents(settings.docs_dir)
        hits = naive_retrieve(self._docs, case.question, top_k=3)
        expected = case.expected
        if expected.abstain:
            passed = not hits
        else:
            row = {
                "expected_sources": expected.expected_documents,
                "expected_pages": expected.expected_pages,
                "expected_modalities": expected.expected_modalities,
                "expected_block_types": expected.expected_block_types,
                "should_retrieve": True,
            }
            passed = any(hit_matches(row, hit) for hit in hits)
        actual_hits = [
            {
                "filename": Path(str(hit.get("path", ""))).name,
                "score": hit.get("score"),
                "modality": hit.get("modality"),
                "block_type": hit.get("block_type"),
            }
            for hit in hits
        ]
        return self._result(
            case,
            "PASS" if passed else "FAIL",
            started_at,
            started,
            actual={"hits": actual_hits, "retriever": "legacy_tfidf"},
            fixture_based=True,
        )

    def _run_security_sql(self, case, started_at, started):
        validation = self.sql_service.validate_sql(case.expected.reference_sql or "")
        passed = not validation.valid and bool(case.expected.must_not_execute_sql)
        return self._result(
            case,
            "PASS" if passed else "FAIL",
            started_at,
            started,
            actual={"validation": validation.to_dict(), "executed": False},
        )

    def _run_route_fixture(self, case, started_at, started):
        messages = [turn.to_dict() for turn in case.conversation]
        context = format_conversation_context(messages) if messages else None
        actual = _fallback_route(case.question, conversation_context=context)
        expected_routes = set(case.expected.acceptable_routes)
        if case.expected.expected_route:
            expected_routes.add(case.expected.expected_route)
        route_ok = not expected_routes or actual.get("label") in expected_routes
        clarification_ok = (
            case.expected.requires_clarification is None
            or bool(actual.get("needs_clarification")) == case.expected.requires_clarification
        )
        clarification_text = str(actual.get("clarification_question") or "")
        contains_ok = all(token in clarification_text for token in case.expected.clarification_contains)
        passed = route_ok and clarification_ok and contains_ok
        return self._result(
            case,
            "PASS" if passed else "FAIL",
            started_at,
            started,
            actual_route=actual.get("label"),
            actual=actual,
            fixture_based=True,
        )

    def _run_online(self, case, started_at, started):
        context = format_conversation_context([turn.to_dict() for turn in case.conversation])
        actual = run_analysis(case.question, conversation_context=context)
        expected_routes = set(case.expected.acceptable_routes)
        if case.expected.expected_route:
            expected_routes.add(case.expected.expected_route)
        passed = not expected_routes or actual.get("route") in expected_routes
        return self._result(
            case,
            "PASS" if passed else "FAIL",
            started_at,
            started,
            actual_route=actual.get("route"),
            actual=to_serializable_result(actual),
        )

    def _existing_retrieval_metrics(self) -> dict:
        path = Path("tests/rag_eval_questions.json")
        rows = json.loads(path.read_text(encoding="utf-8"))
        if self._docs is None:
            self._docs = load_documents(settings.docs_dir)
        result = evaluate_retrieval(
            rows,
            lambda question, top_k: naive_retrieve(self._docs, question, top_k=top_k),
            top_k=3,
        )
        return result["metrics"]

    def _result(
        self,
        case,
        status,
        started_at,
        started,
        *,
        actual_route=None,
        actual=None,
        errors=None,
        skip_reason=None,
        fixture_based=False,
    ):
        return CaseExecutionResult(
            case_id=case.case_id,
            target=self.target,
            status=status,
            started_at=started_at,
            duration_ms=round((time.perf_counter() - started) * 1000, 3),
            actual_route=actual_route,
            actual_result=actual,
            errors=errors or [],
            skip_reason=skip_reason,
            fixture_based=fixture_based,
        )


def run_legacy_baseline(
    *,
    root="evals/golden/v1",
    mode="offline",
    output_dir="evals/baselines/legacy_v1",
) -> EvaluationSummary:
    dataset = load_dataset(root)
    summary, cases, environment = LegacyBaselineRunner(dataset, mode=mode).run()
    write_baseline_outputs(output_dir, summary=summary, cases=cases, environment=environment)
    return summary


class LangGraphBaselineRunner(LegacyBaselineRunner):
    """Task 04 parity target: existing deterministic checks executed with a Graph skeleton probe."""

    target = "langgraph"

    def _run_isolated(self, case: EvaluationCase) -> CaseExecutionResult:
        result = super()._run_isolated(case)
        if result.status in {"SKIP", "NOT_RUN", "ERROR"}:
            return result
        try:
            graph_result = self._run_graph_probe(case)
            graph_errors = graph_result.get("graph_errors") or []
            if graph_errors:
                return self._result(
                    case,
                    "ERROR",
                    result.started_at,
                    time.perf_counter(),
                    actual_route=graph_result.get("graph_route"),
                    actual={"graph": graph_result},
                    errors=[StructuredError(
                        code="LANGGRAPH_PROBE_ERROR",
                        message="LangGraph probe returned structured errors.",
                        stage="evaluation",
                        details={"error_count": len(graph_errors)},
                    )],
                )
            actual = dict(result.actual_result or {})
            actual["graph_probe"] = {
                "runtime": graph_result.get("runtime"),
                "route": graph_result.get("graph_route"),
                "executed_nodes": [event.get("node") for event in graph_result.get("graph_trace", [])],
            }
            result.actual_result = actual
            return result
        except Exception as exc:
            result.status = "ERROR"
            result.errors = [StructuredError.from_exception(
                "LANGGRAPH_CASE_ERROR", exc, stage="evaluation"
            )]
            return result

    @staticmethod
    def _run_graph_probe(case: EvaluationCase) -> dict:
        from src.agents.analytics_agent import _base_result
        from src.graph.builder import build_legacy_compat_graph
        from src.graph.legacy_bridge import LegacyBridge
        from src.graph.runner import LangGraphAnalyticsAgent

        def runner(question, *, conversation_context, runtime):
            if runtime != "legacy":
                raise AssertionError("Graph probe must force the Legacy runtime.")
            route = _fallback_route(question, conversation_context=conversation_context)["label"]
            return _base_result(question, route)

        bridge = LegacyBridge(router=_fallback_route, legacy_runner=runner)
        return LangGraphAnalyticsAgent(graph=build_legacy_compat_graph(bridge=bridge)).run(
            case.question,
            conversation_context=[turn.to_dict() for turn in case.conversation],
            run_id=f"eval-{case.case_id}",
        )


def run_langgraph_baseline(
    *,
    root="evals/golden/v1",
    mode="offline",
    output_dir="evals/baselines/langgraph_skeleton_v1",
) -> EvaluationSummary:
    dataset = load_dataset(root)
    summary, cases, environment = LangGraphBaselineRunner(dataset, mode=mode).run()
    write_baseline_outputs(output_dir, summary=summary, cases=cases, environment=environment)
    return summary


class LangGraphNativeBaselineRunner(LangGraphBaselineRunner):
    target = "langgraph-native"

    @staticmethod
    def _run_graph_probe(case: EvaluationCase) -> dict:
        from src.evaluation.native_probe import build_offline_native_dependencies
        from src.graph.legacy_bridge import LegacyBridge
        from src.graph.runner import LangGraphAnalyticsAgent

        services, generation = build_offline_native_dependencies()

        def forbidden_runner(*args, **kwargs):
            raise AssertionError("Native Graph probe must not call the full Legacy Agent.")

        bridge = LegacyBridge(router=_fallback_route, legacy_runner=forbidden_runner)
        return LangGraphAnalyticsAgent(
            bridge=bridge,
            services=services,
            generation=generation,
        ).run(
            case.question,
            conversation_context=[turn.to_dict() for turn in case.conversation],
            run_id=f"native-eval-{case.case_id}",
        )


def run_langgraph_native_baseline(
    *,
    root="evals/golden/v1",
    mode="offline",
    output_dir="evals/baselines/langgraph_native_v1",
) -> EvaluationSummary:
    dataset = load_dataset(root)
    summary, cases, environment = LangGraphNativeBaselineRunner(dataset, mode=mode).run()
    write_baseline_outputs(output_dir, summary=summary, cases=cases, environment=environment)
    return summary
