from __future__ import annotations

import json
import unittest

import pandas as pd

from src.graph.state import assert_json_native, create_initial_state
from src.graph.subgraphs.sql_analysis import build_sql_analysis_subgraph
from src.schemas import SchemaLookupResult
from src.services import ReportingService, SQLService
from src.sql.sandbox import lint_sql
from tests.graph.subgraphs.fakes import (
    FakeGeneration,
    FakeSchemaService,
    make_services,
    make_sql_service,
)


def sql_state():
    state = create_initial_state("按州统计 GMV", run_id="sql-test")
    state.update({
        "normalized_question": "按州统计 GMV",
        "route": "sql_analysis",
        "route_confidence": 1.0,
        "route_decision": {"label": "sql_analysis", "confidence": 1.0},
    })
    return state


class SQLAnalysisSubgraphTests(unittest.TestCase):
    def invoke(self, *, services=None, generation=None):
        graph = build_sql_analysis_subgraph(
            services or make_services(), generation or FakeGeneration()
        )
        return graph.invoke(sql_state())

    def test_normal_sql_analysis(self):
        state = self.invoke()
        self.assertTrue(state["result"]["ok"])
        self.assertEqual(state["result"]["row_count"], 1)
        self.assertEqual(state["sql_repair_count"], 0)
        self.assertEqual(state["branch_status"], "full_success")

    def test_schema_empty_blocks_sql_generation(self):
        generation = FakeGeneration()
        services = make_services(schema=FakeSchemaService(SchemaLookupResult(ok=True, objects=[])))
        state = self.invoke(services=services, generation=generation)
        self.assertEqual(state["result"]["error_code"], "SCHEMA_RETRIEVAL_EMPTY")
        self.assertNotIn("generate_sql_draft", [call[0] for call in generation.calls])

    def test_sql_generation_exception_is_structured(self):
        state = self.invoke(generation=FakeGeneration(generate_sql_draft=RuntimeError("down")))
        self.assertEqual(state["result"]["error_code"], "SQL_GENERATION_FAILED")
        self.assertIsNone(state["sql_result_preview"])

    def test_safety_rejections_never_execute(self):
        unsafe = [
            "INSERT INTO fact_orders VALUES (1)",
            "UPDATE fact_orders SET gmv=0",
            "DELETE FROM fact_orders",
            "CREATE TABLE x AS SELECT 1",
            "SELECT 1; SELECT 2",
            "SELECT * FROM read_csv_auto('/tmp/x.csv')",
            "SELECT * FROM raw_orders",
        ]
        for sql in unsafe:
            with self.subTest(sql=sql):
                executions = []
                service = SQLService(
                    validator=lint_sql,
                    executor=lambda value: executions.append(value) or pd.DataFrame(),
                )
                state = self.invoke(
                    services=make_services(sql=service),
                    generation=FakeGeneration(generate_sql_draft=sql),
                )
                self.assertFalse(state["result"]["ok"])
                self.assertEqual(state["result"]["error_code"], "SQL_VALIDATION_FAILED")
                self.assertEqual(executions, [])

    def test_legal_cte_executes(self):
        sql = "WITH x AS (SELECT order_id FROM fact_orders) SELECT count(*) AS c FROM x"
        state = self.invoke(generation=FakeGeneration(generate_sql_draft=sql))
        self.assertTrue(state["result"]["ok"])

    def test_execute_service_revalidates_after_graph_validation(self):
        validations = []

        def validator(sql):
            validations.append(sql)
            return {"ok": True, "reason": "", "referenced_tables": ["fact_orders"]}

        state = self.invoke(services=make_services(sql=make_sql_service(validator=validator)))
        self.assertTrue(state["result"]["ok"])
        self.assertEqual(len(validations), 2)

    def test_execution_failure_repairs_once_and_revalidates(self):
        executions = []
        validations = []

        def executor(sql):
            executions.append(sql)
            if len(executions) == 1:
                raise RuntimeError("binder error")
            return pd.DataFrame({"repaired": [1]})

        def validator(sql):
            validations.append(sql)
            return {"ok": True, "reason": "", "referenced_tables": ["fact_orders"]}

        state = self.invoke(
            services=make_services(sql=make_sql_service(executor=executor, validator=validator)),
            generation=FakeGeneration(),
        )
        self.assertTrue(state["result"]["ok"])
        self.assertEqual(state["sql_repair_count"], 1)
        self.assertTrue(state["sql_repair"]["repaired"])
        self.assertEqual(len(executions), 2)
        self.assertGreaterEqual(len(validations), 4)

    def test_unsafe_repair_is_blocked_before_second_execution(self):
        executions = []

        def executor(sql):
            executions.append(sql)
            raise RuntimeError("binder error")

        state = self.invoke(
            services=make_services(sql=SQLService(validator=lint_sql, executor=executor)),
            generation=FakeGeneration(repair_sql_draft="DELETE FROM fact_orders"),
        )
        self.assertEqual(state["sql_repair_count"], 1)
        self.assertEqual(state["result"]["error_code"], "SQL_REPAIR_VALIDATION_FAILED")
        self.assertEqual(len(executions), 1)

    def test_repaired_execution_failure_stops_without_second_repair(self):
        executions = []
        generation = FakeGeneration()

        def executor(sql):
            executions.append(sql)
            raise RuntimeError("still broken")

        state = self.invoke(
            services=make_services(sql=make_sql_service(executor=executor)),
            generation=generation,
        )
        self.assertFalse(state["result"]["ok"])
        self.assertEqual(state["sql_repair_count"], 1)
        self.assertEqual(len(executions), 2)
        self.assertEqual([call[0] for call in generation.calls].count("repair_sql_draft"), 1)

    def test_empty_result_has_dedicated_summary_and_no_chart(self):
        services = make_services(sql=make_sql_service(executor=lambda sql: pd.DataFrame(columns=["x"])))
        generation = FakeGeneration()
        state = self.invoke(services=services, generation=generation)
        self.assertEqual(state["result"]["row_count"], 0)
        self.assertIn("没有返回数据", state["summary"])
        self.assertNotIn("recommend_chart", [call[0] for call in generation.calls])

    def test_summary_failure_keeps_successful_data(self):
        state = self.invoke(generation=FakeGeneration(summarize_sql_result=RuntimeError("down")))
        self.assertTrue(state["result"]["ok"])
        self.assertEqual(state["branch_status"], "partial_success")
        self.assertEqual(state["warnings"][0]["code"], "RESULT_SUMMARY_FAILED")
        self.assertIsNotNone(state["sql_result_preview"])

    def test_chart_failure_keeps_summary(self):
        reporting = ReportingService(
            chart_creator=lambda **kwargs: (_ for _ in ()).throw(RuntimeError("chart")),
            report_creator=lambda **kwargs: {"path": "/tmp/report.md", "content": "ok"},
        )
        state = self.invoke(services=make_services(reporting=reporting))
        self.assertTrue(state["result"]["ok"])
        self.assertEqual(state["branch_status"], "partial_success")
        self.assertEqual(state["summary"], "查询结果摘要。")

    def test_report_failure_keeps_summary(self):
        reporting = ReportingService(
            chart_creator=lambda **kwargs: {"path": "/tmp/chart.html"},
            report_creator=lambda **kwargs: (_ for _ in ()).throw(RuntimeError("report")),
        )
        state = self.invoke(services=make_services(reporting=reporting))
        self.assertTrue(state["result"]["ok"])
        self.assertEqual(state["branch_status"], "partial_success")
        self.assertEqual(state["summary"], "查询结果摘要。")

    def test_dataframe_never_enters_state(self):
        state = self.invoke()
        assert_json_native(state)
        self.assertFalse(any(isinstance(value, pd.DataFrame) for value in state.values()))
        self.assertIsInstance(state["sql_result_preview"], dict)
        json.dumps(state, allow_nan=False)

    def test_subgraph_has_single_bounded_repair_node(self):
        graph = build_sql_analysis_subgraph(make_services(), FakeGeneration())
        mermaid = graph.get_graph().draw_mermaid()
        self.assertEqual(mermaid.count("sql_repair_once(sql_repair_once)"), 1)
        self.assertIn("sql_revalidate_repair", mermaid)
        self.assertNotIn("legacy_sql_analysis", mermaid)


if __name__ == "__main__":
    unittest.main()
