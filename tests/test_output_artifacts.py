from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from src.agents.analytics_agent import recommend_chart, run_analysis
from src.agents.charting import create_result_chart, infer_chart_spec
from src.agents.reporting import create_analysis_report


class OutputArtifactsTests(unittest.TestCase):
    @patch("src.agents.analytics_agent.simple_chat")
    def test_recommend_chart_uses_model_json(self, mock_simple_chat):
        mock_simple_chat.return_value = (
            '{"type":"line","x":"month","y":"order_count","title":"Monthly Orders","reason":"Time trend."}'
        )
        df = pd.DataFrame({"month": ["2017-01", "2017-02"], "order_count": [10, 12]})

        chart_spec = recommend_chart("2017年订单量趋势", df)

        self.assertEqual(chart_spec["type"], "line")
        self.assertEqual(chart_spec["x"], "month")
        self.assertEqual(chart_spec["y"], "order_count")
        self.assertEqual(chart_spec["title"], "Monthly Orders")

    def test_create_result_chart_writes_html(self):
        df = pd.DataFrame({"state": ["SP", "RJ"], "gmv": [1200.0, 800.0]})

        with tempfile.TemporaryDirectory() as tmpdir:
            chart = create_result_chart(
                df,
                "哪些州 GMV 最高",
                chart_spec={"type": "bar", "x": "state", "y": "gmv", "title": "GMV by State"},
                output_dir=tmpdir,
            )

            chart_path = Path(chart["path"])
            self.assertTrue(chart_path.exists())
            self.assertEqual(chart["type"], "bar")
            self.assertIn("<svg", chart_path.read_text(encoding="utf-8"))

    @patch("src.agents.analytics_agent.simple_chat")
    def test_recommend_chart_accepts_state_map(self, mock_simple_chat):
        mock_simple_chat.return_value = (
            '{"type":"state_map","x":"customer_state","y":"order_count","title":"Orders by State","reason":"State distribution is best shown as a map."}'
        )
        df = pd.DataFrame({"customer_state": ["SP", "RJ", "MG"], "order_count": [120, 80, 70]})

        chart_spec = recommend_chart("每个州的订单量有多少", df)

        self.assertEqual(chart_spec["type"], "state_map")
        self.assertEqual(chart_spec["x"], "customer_state")
        self.assertEqual(chart_spec["y"], "order_count")

    def test_infer_chart_spec_uses_state_map_for_brazil_state_codes(self):
        df = pd.DataFrame({"customer_state": ["SP", "RJ", "MG"], "order_count": [120, 80, 70]})

        chart_spec = infer_chart_spec(df, "每个州的订单量有多少")

        self.assertEqual(chart_spec["type"], "state_map")
        self.assertEqual(chart_spec["x"], "customer_state")

    def test_create_result_chart_writes_state_map_html(self):
        df = pd.DataFrame({"customer_state": ["SP", "RJ", "MG"], "order_count": [120, 80, 70]})

        with tempfile.TemporaryDirectory() as tmpdir:
            chart = create_result_chart(
                df,
                "每个州的订单量有多少",
                chart_spec={"type": "state_map", "x": "customer_state", "y": "order_count", "title": "Orders by State"},
                output_dir=tmpdir,
            )

            chart_path = Path(chart["path"])
            content = chart_path.read_text(encoding="utf-8")
            self.assertEqual(chart["type"], "state_map")
            self.assertIn("Brazil State Map", content)
            self.assertIn(">SP<", content)

    def test_create_analysis_report_writes_markdown(self):
        df = pd.DataFrame({"state": ["SP"], "order_count": [12]})

        with tempfile.TemporaryDirectory() as tmpdir:
            report = create_analysis_report(
                question="哪些州订单数最高",
                route_reason="SQL analysis route.",
                sql="select state, order_count from fact_orders",
                results_df=df,
                report_text="## 核心发现\nSP 订单数最高。",
                chart={"path": "/tmp/chart.html"},
                chart_spec={"type": "bar", "x": "state", "y": "order_count", "reason": "Compare states."},
                summary="SP has the highest order count.",
                output_dir=tmpdir,
            )

            report_path = Path(report["path"])
            self.assertTrue(report_path.exists())
            self.assertIn("SP 订单数最高", report_path.read_text(encoding="utf-8"))

    def test_sql_analysis_result_includes_chart_and_report(self):
        df = pd.DataFrame({"state": ["SP", "RJ"], "order_count": [12, 8]})

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("src.agents.analytics_agent.safe_classify_question") as mock_route, patch(
                "src.agents.analytics_agent.search_docs",
                return_value=[],
            ), patch("src.agents.analytics_agent.search_schema", return_value=[{"name": "fact_orders"}]), patch(
                "src.agents.analytics_agent.generate_sql",
                return_value="select state, order_count from fact_orders",
            ), patch(
                "src.agents.analytics_agent.lint_sql",
                return_value={"ok": True, "reason": "SQL passed sandbox checks."},
            ), patch("src.agents.analytics_agent.run_sql", return_value=df), patch(
                "src.agents.analytics_agent.summarize_results",
                return_value="SP has the highest order count.",
            ), patch(
                "src.agents.analytics_agent.recommend_chart",
                return_value={
                    "type": "bar",
                    "x": "state",
                    "y": "order_count",
                    "title": "Orders by State",
                    "reason": "Compare states.",
                },
            ), patch(
                "src.agents.analytics_agent.generate_data_report",
                return_value="## 核心发现\nSP has the highest order count.",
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

                result = run_analysis("哪些州订单数最高")

        self.assertEqual(result["mode"], "sql_analysis")
        self.assertEqual(result["chart_spec"]["type"], "bar")
        self.assertTrue(result["chart"]["path"])
        self.assertTrue(result["report"]["path"])
        self.assertIn("highest order count", result["report"]["content"])


if __name__ == "__main__":
    unittest.main()
