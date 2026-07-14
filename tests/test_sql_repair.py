import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from src.agents.analytics_agent import run_analysis
from src.agents.charting import create_result_chart
from src.agents.reporting import create_analysis_report


class SqlRepairTests(unittest.TestCase):
    def test_run_analysis_repairs_sql_after_execution_failure(self):
        df = pd.DataFrame({"purchase_month": ["2017-01"], "monthly_revenue": [100.0]})

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("src.agents.analytics_agent.safe_classify_question") as mock_route, patch(
                "src.agents.analytics_agent.search_docs",
                return_value=[],
            ), patch("src.agents.analytics_agent.search_schema", return_value=[{"name": "fact_orders"}]), patch(
                "src.agents.analytics_agent.generate_sql",
                return_value="select purchase_month, sum(revenue) as monthly_revenue from fact_orders group by 1",
            ), patch(
                "src.agents.analytics_agent.lint_sql",
                return_value={"ok": True, "reason": "SQL passed sandbox checks.", "referenced_tables": ["fact_orders"]},
            ), patch(
                "src.agents.analytics_agent.run_sql",
                side_effect=[
                    Exception("Binder Error: Referenced column revenue not found"),
                    df,
                ],
            ), patch(
                "src.agents.analytics_agent.repair_sql",
                return_value="select purchase_month, sum(gmv) as monthly_revenue from fact_orders group by 1",
            ), patch(
                "src.agents.analytics_agent.summarize_results",
                return_value="2017年收益按月统计完成。",
            ), patch(
                "src.agents.analytics_agent.recommend_chart",
                return_value={
                    "type": "line",
                    "x": "purchase_month",
                    "y": "monthly_revenue",
                    "title": "Monthly Revenue",
                    "reason": "Time trend.",
                },
            ), patch(
                "src.agents.analytics_agent.generate_data_report",
                return_value="## 核心发现\n2017年收益按月统计完成。",
            ), patch(
                "src.agents.analytics_agent.create_result_chart",
                side_effect=lambda results_df, question, chart_spec: create_result_chart(
                    results_df,
                    question,
                    chart_spec=chart_spec,
                    output_dir=tmpdir,
                ),
            ), patch(
                "src.agents.analytics_agent.create_analysis_report",
                side_effect=lambda **kwargs: create_analysis_report(
                    **kwargs,
                    output_dir=tmpdir,
                ),
            ):
                mock_route.return_value = {
                    "label": "sql_analysis",
                    "confidence": 0.95,
                    "needs_clarification": False,
                    "clarification_question": "",
                }

                result = run_analysis("2017年月度收益增长趋势")
                chart_path_exists = Path(result["chart"]["path"]).exists()

        self.assertTrue(result["ok"])
        self.assertEqual(result["sql"], "select purchase_month, sum(gmv) as monthly_revenue from fact_orders group by 1")
        self.assertTrue(result["sql_repair"]["attempted"])
        self.assertTrue(result["sql_repair"]["repaired"])
        self.assertIn("revenue not found", result["sql_repair"]["error"])
        self.assertTrue(chart_path_exists)


if __name__ == "__main__":
    unittest.main()
