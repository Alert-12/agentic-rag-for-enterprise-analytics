from __future__ import annotations

import unittest

from src.agents.analytics_agent import _base_result
from src.graph.builder import build_analytics_graph
from src.graph.constants import ROUTE_LABELS
from src.graph.legacy_bridge import LegacyBridge
from src.graph.runner import LangGraphAnalyticsAgent
from tests.graph.subgraphs.fakes import FakeGeneration, make_services


def bridge_for(route, *, calls=None):
    def router(question, conversation_context=None):
        return {
            "label": route,
            "confidence": 0.9,
            "needs_clarification": route == "clarification_needed",
            "clarification_question": "请补充范围。" if route == "clarification_needed" else "",
            "decision_source": "test",
        }

    def runner(question, *, conversation_context, runtime):
        if calls is not None:
            calls.append(runtime)
        result = _base_result(question, route)
        result["route"] = route
        if route == "sql_analysis":
            result["sql"] = "SELECT 1"
            result["lint_result"] = {"ok": True}
        return result

    return LegacyBridge(router=router, legacy_runner=runner)


class GraphRouteTests(unittest.TestCase):
    def test_native_doc_and_sql_each_route_only_once(self):
        for route in ("doc_qa", "sql_analysis"):
            with self.subTest(route=route):
                route_calls = []

                def router(question, conversation_context=None):
                    route_calls.append(question)
                    return {"label": route, "confidence": 1.0}

                legacy_calls = []
                bridge = LegacyBridge(
                    router=router,
                    legacy_runner=lambda *args, **kwargs: legacy_calls.append(args),
                )
                LangGraphAnalyticsAgent(
                    bridge=bridge, services=make_services(), generation=FakeGeneration()
                ).run("问题")
                self.assertEqual(route_calls, ["问题"])
                self.assertEqual(legacy_calls, [])

    def test_all_five_routes_reach_finalize(self):
        for route in sorted(ROUTE_LABELS):
            with self.subTest(route=route):
                result = LangGraphAnalyticsAgent(
                    bridge=bridge_for(route), services=make_services(), generation=FakeGeneration()
                ).run("问题")
                self.assertEqual(result["graph_route"], route)
                self.assertEqual(result["runtime"], "langgraph")
                self.assertEqual(result["graph_trace"][-1]["node"], "finalize_result")

    def test_doc_route_uses_native_subgraph_not_bridge_runner(self):
        calls = []
        result = LangGraphAnalyticsAgent(
            bridge=bridge_for("doc_qa", calls=calls),
            services=make_services(),
            generation=FakeGeneration(),
        ).run("定义")
        self.assertEqual(calls, [])
        self.assertEqual(result["branch_status"], "full_success")
        self.assertIn("doc_retrieve_documents", [row["node"] for row in result["graph_trace"]])

    def test_sql_route_uses_native_subgraph_not_bridge_runner(self):
        calls = []
        result = LangGraphAnalyticsAgent(
            bridge=bridge_for("sql_analysis", calls=calls),
            services=make_services(),
            generation=FakeGeneration(),
        ).run("分析")
        self.assertEqual(calls, [])
        self.assertIn("SELECT count", result["sql"])
        self.assertIn("sql_execute_initial", [row["node"] for row in result["graph_trace"]])

    def test_general_route_does_not_call_legacy_runner(self):
        calls = []
        LangGraphAnalyticsAgent(
            bridge=bridge_for("general", calls=calls),
            services=make_services(), generation=FakeGeneration(),
        ).run("你是谁")
        self.assertEqual(calls, [])

    def test_invalid_route_falls_back_to_clarification(self):
        bridge = LegacyBridge(router=lambda question, conversation_context=None: {
            "label": "dangerous_unknown", "confidence": 1.0
        })
        result = LangGraphAnalyticsAgent(
            bridge=bridge, services=make_services(), generation=FakeGeneration()
        ).run("问题")
        self.assertEqual(result["graph_route"], "clarification_needed")
        self.assertFalse(result["ok"])
        self.assertEqual(result["graph_errors"][0]["code"], "INVALID_ROUTE_DECISION")

    def test_empty_question_does_not_call_router(self):
        calls = []

        def router(question, conversation_context=None):
            calls.append(question)
            raise AssertionError("router should not run")

        result = LangGraphAnalyticsAgent(
            bridge=LegacyBridge(router=router),
            services=make_services(), generation=FakeGeneration(),
        ).run("   ")
        self.assertEqual(calls, [])
        self.assertEqual(result["graph_route"], "clarification_needed")
        self.assertEqual(result["graph_errors"][0]["code"], "EMPTY_QUESTION")

    def test_graph_is_a_dag_without_checkpointer(self):
        graph = build_analytics_graph(
            bridge=bridge_for("general"), services=make_services(), generation=FakeGeneration()
        )
        self.assertIsNone(graph.checkpointer)
        mermaid = graph.get_graph().draw_mermaid()
        self.assertIn("normalize_input", mermaid)
        self.assertIn("sql_analysis_subgraph", mermaid)
        self.assertNotIn("legacy_sql_analysis", mermaid)
        self.assertNotIn("interrupt", mermaid.lower())

    def test_branch_exception_becomes_structured_failure(self):
        def fail(question, *, conversation_context, runtime):
            raise RuntimeError("private /Users/example/secret")

        bridge = LegacyBridge(router=lambda question, conversation_context=None: {
            "label": "doc_qa", "confidence": 1.0
        }, legacy_runner=fail)
        result = LangGraphAnalyticsAgent(
            bridge=bridge,
            services=make_services(),
            generation=FakeGeneration(generate_grounded_answer=RuntimeError("failed")),
        ).run("定义")
        self.assertFalse(result["ok"])
        self.assertEqual(result["error_code"], "ANSWER_GENERATION_FAILED")
        self.assertNotIn("/Users/example", str(result))


if __name__ == "__main__":
    unittest.main()
