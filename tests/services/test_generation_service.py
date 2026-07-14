from __future__ import annotations

import unittest
from unittest.mock import patch

import pandas as pd

from src.services.generation_service import GenerationService


DOC_HITS = [{
    "source_ref": "knowledge://kpi.md",
    "source_name": "kpi.md",
    "chunk_id": "c1",
    "text": "GMV definition",
}]
SCHEMA_HITS = [{
    "name": "fact_orders",
    "description": "orders",
    "columns": [{"name": "gmv"}],
    "business_rules": [],
    "metadata": {"layer": "view"},
}]


class GenerationServiceTests(unittest.TestCase):
    def setUp(self):
        self.calls = []

        def chat(prompt, *, system_message):
            self.calls.append((prompt, system_message))
            if "只返回 SQL" in prompt or "修复后的 SELECT" in prompt:
                return "```sql\nSELECT sum(gmv) FROM fact_orders\n```"
            return "生成文本"

        self.service = GenerationService(chat_client=chat)

    @patch("src.agents.analytics_agent.search_docs", side_effect=AssertionError("must not retrieve"))
    def test_grounded_answer_uses_supplied_hits_and_injected_client(self, _):
        answer = self.service.generate_grounded_answer(
            question="GMV?", doc_hits=DOC_HITS, conversation_context="", route_context="{}"
        )
        self.assertEqual(answer, "生成文本")
        self.assertIn("GMV definition", self.calls[0][0])

    @patch("src.agents.analytics_agent.render_schema_context", side_effect=AssertionError("must not retrieve"))
    @patch("src.agents.analytics_agent.search_docs", side_effect=AssertionError("must not retrieve"))
    def test_sql_draft_uses_supplied_context_without_second_retrieval(self, *_):
        sql = self.service.generate_sql_draft(
            question="GMV",
            doc_hits=DOC_HITS,
            schema_hits=SCHEMA_HITS,
            conversation_context="",
            route_context="{}",
        )
        self.assertEqual(sql, "SELECT sum(gmv) FROM fact_orders")
        self.assertIn("Table: fact_orders", self.calls[0][0])

    @patch("src.agents.analytics_agent.render_schema_context", side_effect=AssertionError("must not retrieve"))
    def test_repair_uses_supplied_schema_and_cleans_code_fence(self, _):
        sql = self.service.repair_sql_draft(
            question="GMV",
            failed_sql="SELECT revenue FROM fact_orders",
            sql_error="missing revenue",
            schema_hits=SCHEMA_HITS,
            conversation_context="",
        )
        self.assertEqual(sql, "SELECT sum(gmv) FROM fact_orders")

    def test_summary_uses_bounded_dataframe(self):
        summary = self.service.summarize_sql_result(
            question="GMV",
            sql="SELECT 1",
            results_df=pd.DataFrame({"gmv": [10]}),
            conversation_context="",
        )
        self.assertEqual(summary, "生成文本")
        self.assertIn("gmv", self.calls[0][0])

    def test_empty_dataframe_does_not_call_model(self):
        summary = self.service.summarize_sql_result(
            question="GMV",
            sql="SELECT 1",
            results_df=pd.DataFrame(),
            conversation_context="",
        )
        self.assertIn("没有返回数据", summary)
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
