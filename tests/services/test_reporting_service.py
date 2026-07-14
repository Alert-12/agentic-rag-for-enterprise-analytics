from __future__ import annotations

import unittest

import pandas as pd

from src.services import ReportingService


class ReportingServiceTests(unittest.TestCase):
    def setUp(self):
        self.dataframe = pd.DataFrame({"state": ["SP"], "gmv": [10.0]})

    def test_normal_chart_returns_safe_and_internal_references(self):
        service = ReportingService(
            chart_creator=lambda **kwargs: {"path": "/private/chart.html", "type": "bar"},
            report_creator=lambda **kwargs: {},
        )
        result = service.create_chart(results_df=self.dataframe, question="GMV")
        self.assertEqual(result.chart_ref.ref, "local-chart://chart.html")
        self.assertEqual(result.internal_chart["path"], "/private/chart.html")
        self.assertNotIn("/private", result.to_json())

    def test_normal_report_preserves_markdown_in_bounded_contract(self):
        service = ReportingService(
            chart_creator=lambda **kwargs: {},
            report_creator=lambda **kwargs: {"path": "/private/report.md", "content": "summary"},
        )
        result = service.create_report(results_df=self.dataframe, summary="summary")
        self.assertEqual(result.report_ref.ref, "local-report://report.md")
        self.assertEqual(result.report_markdown, "summary")

    def test_chart_failure_keeps_data(self):
        def fail(**kwargs):
            raise RuntimeError("chart failed")

        result = ReportingService(chart_creator=fail, report_creator=lambda **kwargs: {}).create_chart(
            results_df=self.dataframe,
            question="GMV",
        )
        self.assertIsNotNone(result.data)
        self.assertEqual(result.error.code, "CHART_GENERATION_FAILED")
        self.assertTrue(result.warnings)

    def test_report_failure_keeps_summary_and_data(self):
        def fail(**kwargs):
            raise RuntimeError("report failed")

        result = ReportingService(chart_creator=lambda **kwargs: {}, report_creator=fail).create_report(
            results_df=self.dataframe,
            summary="keep me",
        )
        self.assertEqual(result.summary, "keep me")
        self.assertIsNotNone(result.data)
        self.assertEqual(result.error.code, "REPORT_GENERATION_FAILED")

    def test_empty_data_delegates_to_existing_chart_behavior(self):
        service = ReportingService(
            chart_creator=lambda **kwargs: {"path": None, "reason": "empty"},
            report_creator=lambda **kwargs: {},
        )
        result = service.create_chart(results_df=pd.DataFrame(), question="empty")
        self.assertEqual(result.data.row_count, 0)
        self.assertEqual(result.internal_chart["reason"], "empty")
        self.assertTrue(result.warnings)


if __name__ == "__main__":
    unittest.main()
