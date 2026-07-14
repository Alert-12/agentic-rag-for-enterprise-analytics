from __future__ import annotations

import json
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pandas as pd

from src.adapters import to_serializable_result
from src.agents.analytics_agent import run_analysis
from src.schemas import KnowledgeHit, KnowledgeSearchResult


class LegacyCompatibilityTests(unittest.TestCase):
    def route(self, label):
        return {
            "label": label,
            "confidence": 0.99,
            "needs_clarification": False,
            "clarification_question": "",
        }

    def test_doc_qa_uses_mock_knowledge_service_and_keeps_legacy_fields(self):
        knowledge = MagicMock()
        knowledge.search.return_value = KnowledgeSearchResult(
            ok=True,
            hits=[KnowledgeHit(
                chunk_id="c1",
                document_id=None,
                source_name="kpi.md",
                source_ref="knowledge://kpi.md",
                title="KPI",
                section="GMV",
                page=None,
                modality="text",
                block_type="paragraph",
                score=0.9,
                text="GMV is gross merchandise value.",
                _legacy_payload={"path": "/private/kpi.md", "content": "GMV is gross merchandise value."},
            )],
        )
        container = SimpleNamespace(knowledge=knowledge)
        with patch("src.agents.analytics_agent.get_services", return_value=container), patch(
            "src.agents.analytics_agent.safe_classify_question", return_value=self.route("doc_qa")
        ), patch("src.agents.analytics_agent.simple_chat", return_value="GMV answer"):
            result = run_analysis("什么是 GMV")

        self.assertEqual(result["route"], "doc_qa")
        self.assertEqual(result["summary"], "GMV answer")
        self.assertIn("doc_hits", result)
        knowledge.search.assert_called_once()
        serializable = to_serializable_result(result)
        self.assertNotIn("/private", json.dumps(serializable))

    def test_sql_result_keeps_internal_dataframe_and_is_serializable(self):
        dataframe = pd.DataFrame({"state": ["SP"], "orders": [10]})
        with patch("src.agents.analytics_agent.safe_classify_question", return_value=self.route("sql_analysis")), patch(
            "src.agents.analytics_agent.search_docs", return_value=[]
        ), patch("src.agents.analytics_agent.search_schema", return_value=[{"name": "fact_orders"}]), patch(
            "src.agents.analytics_agent.generate_sql", return_value="SELECT customer_state, COUNT(*) orders FROM fact_orders GROUP BY 1"
        ), patch("src.agents.analytics_agent.lint_sql", return_value={"ok": True, "reason": "ok"}), patch(
            "src.agents.analytics_agent.run_sql", return_value=dataframe
        ), patch("src.agents.analytics_agent.summarize_results", return_value="SP leads"), patch(
            "src.agents.analytics_agent.recommend_chart", return_value={"type": "bar"}
        ), patch("src.agents.analytics_agent.create_result_chart", return_value={"path": "/tmp/chart.html"}), patch(
            "src.agents.analytics_agent.generate_data_report", return_value="report"
        ), patch("src.agents.analytics_agent.create_analysis_report", return_value={"path": "/tmp/report.md"}):
            result = run_analysis("按州统计订单")

        self.assertIs(result["results_df"], dataframe)
        serializable = to_serializable_result(result)
        self.assertEqual(serializable["results_df"]["columns"], ["state", "orders"])
        self.assertNotIn("/tmp", json.dumps(serializable))


if __name__ == "__main__":
    unittest.main()
